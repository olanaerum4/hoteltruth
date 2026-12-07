"""Stripe: Checkout, kundeportal og webhooks.

Bruker Stripe sitt REST-API direkte med httpx (ingen SDK), og verifiserer
webhook-signaturer selv etter Stripes oppskrift (HMAC-SHA256 over "t.payload").
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from core.errors import KlippError

API = "https://api.stripe.com/v1"
SIGNATURE_TOLERANCE = 300  # sekunder
ACTIVE_STATUSES = frozenset({"active", "trialing", "past_due"})


class BillingError(KlippError):
    code = "billing_error"
    user_message = "Payment is not available right now. Please try again later."


@dataclass
class StripeClient:
    secret_key: str
    http: httpx.Client | None = None

    def _client(self) -> httpx.Client:
        if self.http is None:
            self.http = httpx.Client(timeout=20)
        return self.http

    def _post(self, path: str, data: dict[str, str]) -> dict[str, Any]:
        # Idempotency-Key: et nytt forsøk etter et nettverksbrudd lager ikke en ekstra økt.
        return self._request(
            "POST", path, data=data, headers={"Idempotency-Key": str(uuid.uuid4())}
        )

    def _get(self, path: str) -> dict[str, Any]:
        return self._request("GET", path)

    def _request(
        self,
        method: str,
        path: str,
        *,
        data: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        try:
            r = self._client().request(
                method,
                f"{API}{path}",
                data=data,
                headers=headers,
                auth=(self.secret_key, ""),
            )
        except httpx.HTTPError as exc:
            raise BillingError(f"stripe utilgjengelig: {exc}") from exc
        try:
            body: dict[str, Any] = r.json() if r.content else {}
        except ValueError as exc:
            raise BillingError(f"stripe {r.status_code}: ugyldig svar") from exc
        if r.status_code >= 400:
            msg = (body.get("error") or {}).get("message", r.text[:200])
            raise BillingError(f"stripe {r.status_code}: {msg}")
        return body

    def create_checkout(
        self,
        *,
        price_id: str,
        user_id: int,
        email: str,
        customer_id: str | None,
        success_url: str,
        cancel_url: str,
        topup: bool = False,
        plan: str = "pro",
        terms_url: str = "",
        automatic_tax: bool = False,
    ) -> str:
        """Abonnement (Pro), eller engangskjøp av ekstraminutter med `topup=True`."""
        data = {
            "mode": "payment" if topup else "subscription",
            "line_items[0][price]": price_id,
            "line_items[0][quantity]": "1",
            "client_reference_id": str(user_id),
            "success_url": success_url,
            "cancel_url": cancel_url,
            "allow_promotion_codes": "true",
            "metadata[kind]": "topup" if topup else "subscription",
            # Vises over betalingsknappen: vilkår og at tjenesten starter med en gang
            # (angrerett for digitale tjenester, se vilkårene punkt 8).
            "custom_text[submit][message]": (
                f"By paying you agree to the terms at {terms_url}. "
                "Your minutes are available right away."
            )
            if terms_url
            else "",
        }
        if not data["custom_text[submit][message]"]:
            del data["custom_text[submit][message]"]
        if automatic_tax:
            data["automatic_tax[enabled]"] = "true"
            data["billing_address_collection"] = "required"
            if customer_id:
                data["customer_update[address]"] = "auto"
                data["customer_update[name]"] = "auto"
        if topup:
            data["payment_intent_data[metadata][user_id]"] = str(user_id)
            # Kvittering som faktura (PDF) også for engangskjøp, som abonnementene har.
            data["invoice_creation[enabled]"] = "true"
        else:
            data["subscription_data[metadata][user_id]"] = str(user_id)
            data["metadata[plan]"] = plan
        if customer_id:
            data["customer"] = customer_id
        else:
            data["customer_email"] = email
        return str(self._post("/checkout/sessions", data)["url"])

    def get_subscription(self, subscription_id: str) -> dict[str, Any]:
        """Nåværende tilstand. Webhooks kan komme i feil rekkefølge, så den ferskeste vinner."""
        return self._get(f"/subscriptions/{subscription_id}")

    def create_portal(self, *, customer_id: str, return_url: str) -> str:
        body = self._post(
            "/billing_portal/sessions", {"customer": customer_id, "return_url": return_url}
        )
        return str(body["url"])


def verify_webhook(
    payload: bytes, header: str, secret: str, *, now: float | None = None
) -> dict[str, Any]:
    """Returnerer hendelsen hvis signaturen er gyldig, ellers BillingError."""
    parts: dict[str, list[str]] = {}
    for item in header.split(","):
        key, _, value = item.strip().partition("=")
        parts.setdefault(key, []).append(value)
    try:
        ts = int(parts["t"][0])
    except (KeyError, ValueError) as exc:
        raise BillingError("ugyldig Stripe-Signature") from exc
    if abs((now or time.time()) - ts) > SIGNATURE_TOLERANCE:
        raise BillingError("webhook for gammel")
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, sig) for sig in parts.get("v1", [])):
        raise BillingError("feil webhook-signatur")
    event: dict[str, Any] = json.loads(payload)
    return event


def sign_webhook(payload: bytes, secret: str, *, ts: int | None = None) -> str:
    """For tester og lokal feilsøking: lager en gyldig Stripe-Signature."""
    ts = ts or int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def plan_for_subscription(
    sub: dict[str, Any], pro_prices: list[str], studio_prices: list[str] | None = None
) -> str:
    """Planen et abonnement gir: Studio eller Pro ut fra prisen, Free når det ikke er aktivt."""
    if sub.get("status") not in ACTIVE_STATUSES:
        return "free"
    items = (sub.get("items") or {}).get("data") or []
    prices = {((i.get("price") or {}).get("id")) for i in items}
    if studio_prices and prices & set(studio_prices):
        return "studio"
    if pro_prices and prices and not prices & set(pro_prices):
        return "free"
    return "pro"
