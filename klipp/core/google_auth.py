"""Innlogging med Google (OAuth 2.0 / OpenID Connect, authorization code + PKCE).

Flyten:
1. `/api/auth/google` lager `state` og en PKCE-verifier, lagrer dem i en kortlevd
   HttpOnly-cookie og sender brukeren til Google.
2. Google sender brukeren tilbake til `/api/auth/google/callback` med `code` og `state`.
3. Serveren sjekker `state` mot cookien, bytter `code` mot et access token og henter
   e-postadressen fra userinfo-endepunktet. Bare bekreftede e-poster godtas.

Svaret fra userinfo hentes direkte fra Google over TLS med tokenet vi nettopp fikk,
så ID-tokenet trenger ikke å verifiseres separat.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from core.config import Settings

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
CALLBACK_PATH = "/api/auth/google/callback"


class GoogleAuthError(Exception):
    """Innloggingen med Google mislyktes."""


@dataclass(frozen=True)
class GoogleUser:
    sub: str
    email: str


def redirect_uri(settings: Settings) -> str:
    return settings.public_base_url.rstrip("/") + CALLBACK_PATH


def new_state() -> str:
    return secrets.token_urlsafe(24)


def new_verifier() -> str:
    return secrets.token_urlsafe(48)


def challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def authorize_url(settings: Settings, state: str, verifier: str) -> str:
    assert settings.google_client_id
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": redirect_uri(settings),
        "response_type": "code",
        "scope": "openid email",
        "state": state,
        "code_challenge": challenge(verifier),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def fetch_user(
    settings: Settings, code: str, verifier: str, *, client: httpx.Client | None = None
) -> GoogleUser:
    """Bytter `code` mot et token og returnerer brukerens bekreftede e-post."""
    assert settings.google_client_id and settings.google_client_secret
    http = client or httpx.Client(timeout=15.0)
    try:
        try:
            r = http.post(
                TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret.get_secret_value(),
                    "redirect_uri": redirect_uri(settings),
                    "grant_type": "authorization_code",
                    "code_verifier": verifier,
                },
            )
            if r.status_code != 200:
                raise GoogleAuthError(f"token: HTTP {r.status_code}")
            token = r.json().get("access_token")
            if not token:
                raise GoogleAuthError("token: mangler access_token")
            u = http.get(USERINFO_URL, headers={"Authorization": f"Bearer {token}"})
            if u.status_code != 200:
                raise GoogleAuthError(f"userinfo: HTTP {u.status_code}")
            info = u.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise GoogleAuthError(type(exc).__name__) from None
    finally:
        if client is None:
            http.close()
    email = info.get("email")
    if not isinstance(email, str) or not email or not info.get("sub"):
        raise GoogleAuthError("userinfo: mangler e-post")
    if info.get("email_verified") is not True:
        raise GoogleAuthError("e-posten er ikke bekreftet hos Google")
    return GoogleUser(sub=str(info["sub"]), email=email)
