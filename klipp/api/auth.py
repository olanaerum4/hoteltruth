"""Kontoer, innlogging og betaling (Stripe).

Aktiveres med ACCOUNTS_ENABLED=true. Økten ligger i en HttpOnly-cookie, og bare en
hash av tokenet lagres i databasen. CSRF-vern: SameSite=Lax på cookien og sjekk av
Origin/Sec-Fetch-Site på alle endrende forespørsler (se `CsrfMiddleware`).
"""

from __future__ import annotations

import base64
import json
import logging
import secrets
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Receive, Scope, Send

from api.deps import COOKIE, DbDep, SettingsDep, UserDep, client_ip
from api.ratelimit import SlidingWindowRateLimiter
from api.routes import serialize_job
from api.schemas import JobOut
from core import accounts, billing, google_auth
from core.accounts import PAID_PLANS, plan_limits
from core.config import Settings
from core.errors import InputValidationError
from core.mail import send_mail
from core.storage import get_storage
from db import repo
from db.models import Job, Plan, User, utcnow

log = logging.getLogger("klipp.auth")
router = APIRouter(prefix="/api")
WEBHOOK_PATH = "/api/billing/webhook"
GOOGLE_COOKIE = "snipt_google"
GOOGLE_COOKIE_PATH = "/api/auth/google"
# Kontoer som bare logger inn med Google har ikke noe passord.
NO_PASSWORD = "!google"  # noqa: S105 (markør, ikke et passord)


# --- Hjelpere ---------------------------------------------------------------


def _require_accounts(settings: Settings) -> None:
    if not settings.accounts_enabled:
        raise HTTPException(status_code=404, detail="Accounts are not enabled.")


def require_user(user: UserDep) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="Please log in.")
    return user


RequiredUserDep = Annotated[User, Depends(require_user)]


def _limiter(request: Request, name: str, limit: int, window: int) -> SlidingWindowRateLimiter:
    limiters: dict[str, SlidingWindowRateLimiter] = request.app.state.__dict__.setdefault(
        "auth_limiters", {}
    )
    if name not in limiters:
        limiters[name] = SlidingWindowRateLimiter(limit, window)
    return limiters[name]


def _throttle(request: Request, name: str, limit: int, window: int, key: str = "") -> None:
    retry = _limiter(request, name, limit, window).hit(f"{client_ip(request)}:{key}")
    if retry is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Please wait a bit and try again.",
            headers={"Retry-After": str(int(retry) + 1)},
        )


def _start_session(response: Response, db: Session, user: User, settings: Settings) -> None:
    token = accounts.new_session_token()
    repo.create_session(db, user.id, accounts.token_hash(token), settings.session_days)
    user.last_login_at = utcnow()
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )


def _end_session(request: Request, response: Response, db: Session) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        repo.delete_session(db, accounts.token_hash(token))
    response.delete_cookie(COOKIE, path="/")


# --- Skjemaer ---------------------------------------------------------------


class Credentials(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=accounts.MAX_PASSWORD)


class ForgotIn(BaseModel):
    email: str = Field(max_length=320)


class ResetIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=accounts.MAX_PASSWORD)


class DeleteIn(BaseModel):
    # Passordet, eller e-postadressen for kontoer uten passord (Google-innlogging).
    password: str = Field(max_length=accounts.MAX_PASSWORD)


class PlanOut(BaseModel):
    name: str
    label: str
    monthly_minutes: int
    max_video_minutes: int
    visual_mode: bool
    price_label: str
    regular_price_label: str | None = None
    max_active_jobs: int = 1
    priority_queue: bool = False


class CheckoutIn(BaseModel):
    plan: Literal["pro", "studio"] = "pro"


class MeOut(BaseModel):
    email: str
    plan: PlanOut
    used_minutes: float
    minutes_left: float
    extra_minutes: int
    extra_minutes_left: float
    extra_expires_at: datetime | None
    total_minutes: int
    period_start: datetime
    subscription_status: str | None
    renews_at: datetime | None
    can_upgrade: bool
    upgrade_options: list[str]
    can_manage_billing: bool
    can_buy_minutes: bool
    has_password: bool = True


def _plan_out(settings: Settings, plan: str) -> PlanOut:
    p = plan_limits(settings, plan)
    return PlanOut(**p.__dict__)


def me_out(db: Session, user: User, settings: Settings) -> MeOut:
    limits = plan_limits(settings, user.plan)
    bal = repo.user_balance(db, user, limits.monthly_minutes)
    # Bytte mellom betalte planer skjer i Stripe-portalen, så knappene vises bare for Free.
    options: list[str] = []
    if settings.billing_enabled and user.plan == Plan.FREE:
        options = ["pro", *(["studio"] if settings.studio_enabled else [])]
    return MeOut(
        email=user.email,
        plan=_plan_out(settings, user.plan),
        used_minutes=round(bal.used_seconds / 60, 1),
        minutes_left=round(bal.seconds_left / 60, 1),
        extra_minutes=round(bal.extra_seconds / 60),
        extra_minutes_left=round(bal.extra_seconds_left / 60, 1),
        extra_expires_at=bal.extra_expires_at,
        total_minutes=round(bal.total_seconds / 60),
        period_start=bal.period_start,
        subscription_status=user.subscription_status,
        renews_at=user.current_period_end,
        can_upgrade=bool(options),
        upgrade_options=options,
        can_manage_billing=settings.billing_enabled and bool(user.stripe_customer_id),
        can_buy_minutes=settings.topup_enabled and user.plan in PAID_PLANS,
        has_password=has_password(user),
    )


# --- Innlogging ---------------------------------------------------------------


@router.post("/auth/register", response_model=MeOut, status_code=201)
def register(
    body: Credentials, request: Request, response: Response, settings: SettingsDep, db: DbDep
) -> MeOut:
    _require_accounts(settings)
    _throttle(request, "register", 10, 3600)
    email = accounts.normalize_email(body.email)
    if not accounts.valid_email(email):
        raise InputValidationError("ugyldig e-post", user_message="Enter a valid email address.")
    problem = accounts.password_problem(body.password)
    if problem:
        raise InputValidationError("svakt passord", user_message=problem)
    if repo.get_user_by_email(db, email) is not None:
        raise HTTPException(
            status_code=409, detail="An account with this email already exists. Log in instead."
        )
    user = User(email=email, password_hash=accounts.hash_password(body.password))
    db.add(user)
    db.flush()
    _start_session(response, db, user, settings)
    log.info("user registered", extra={"user_id": user.id})
    return me_out(db, user, settings)


@router.post("/auth/login", response_model=MeOut)
def login(
    body: Credentials, request: Request, response: Response, settings: SettingsDep, db: DbDep
) -> MeOut:
    _require_accounts(settings)
    email = accounts.normalize_email(body.email)
    _throttle(request, "login", 20, 900)
    _throttle(request, "login-email", 8, 900, key=email)
    user = repo.get_user_by_email(db, email)
    stored = user.password_hash if user else accounts.DUMMY_HASH
    if not accounts.verify_password(body.password, stored) or user is None:
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    _start_session(response, db, user, settings)
    return me_out(db, user, settings)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, settings: SettingsDep, db: DbDep) -> Response:
    _require_accounts(settings)
    _end_session(request, response, db)
    response.status_code = 204
    return response


def has_password(user: User) -> bool:
    return user.password_hash != NO_PASSWORD


def _safe_next(value: str | None) -> str:
    """Bare lokale stier, aldri //andre-sider eller /\\andre-sider."""
    if value and value.startswith("/") and not value.startswith(("//", "/\\")) and len(value) < 500:
        return value
    return "/account.html"


def _login_failed(reason: str) -> RedirectResponse:
    log.warning("google login failed", extra={"reason": reason})
    response = RedirectResponse("/login.html?error=google", status_code=303)
    response.delete_cookie(GOOGLE_COOKIE, path=GOOGLE_COOKIE_PATH)
    return response


@router.get("/auth/google")
def google_start(request: Request, settings: SettingsDep, next: str | None = None) -> Response:
    """Sender brukeren til Google. State og PKCE-verifier lagres i en kortlevd cookie."""
    _require_accounts(settings)
    if not settings.google_login_enabled:
        raise HTTPException(status_code=404, detail="Google login is not enabled.")
    _throttle(request, "google", 30, 900)
    state, verifier = google_auth.new_state(), google_auth.new_verifier()
    payload = json.dumps({"s": state, "v": verifier, "n": _safe_next(next)})
    response = RedirectResponse(google_auth.authorize_url(settings, state, verifier), 303)
    response.set_cookie(
        GOOGLE_COOKIE,
        base64.urlsafe_b64encode(payload.encode()).decode(),
        max_age=600,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path=GOOGLE_COOKIE_PATH,
    )
    return response


@router.get("/auth/google/callback")
def google_callback(
    request: Request,
    settings: SettingsDep,
    db: DbDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> Response:
    _require_accounts(settings)
    if not settings.google_login_enabled:
        raise HTTPException(status_code=404, detail="Google login is not enabled.")
    _throttle(request, "google", 30, 900)
    if error:
        # Brukeren trykket Avbryt hos Google.
        response = RedirectResponse("/login.html", status_code=303)
        response.delete_cookie(GOOGLE_COOKIE, path=GOOGLE_COOKIE_PATH)
        return response
    try:
        raw = base64.urlsafe_b64decode(request.cookies.get(GOOGLE_COOKIE, "").encode())
        saved = json.loads(raw)
        expected, verifier, next_url = str(saved["s"]), str(saved["v"]), str(saved["n"])
    except (ValueError, KeyError, TypeError):
        return _login_failed("mangler state-cookie")
    if not code or not state or not secrets.compare_digest(state, expected):
        return _login_failed("state stemmer ikke")
    try:
        guser = google_auth.fetch_user(settings, code, verifier)
    except google_auth.GoogleAuthError as exc:
        return _login_failed(str(exc))
    email = accounts.normalize_email(guser.email)
    user = repo.get_user_by_email(db, email)
    if user is None:
        user = User(email=email, password_hash=NO_PASSWORD)
        db.add(user)
        db.flush()
        log.info("user registered", extra={"user_id": user.id, "via": "google"})
    response = RedirectResponse(_safe_next(next_url), status_code=303)
    response.delete_cookie(GOOGLE_COOKIE, path=GOOGLE_COOKIE_PATH)
    _start_session(response, db, user, settings)
    return response


@router.post("/auth/forgot", status_code=202)
def forgot(body: ForgotIn, request: Request, settings: SettingsDep, db: DbDep) -> dict[str, str]:
    """Svarer alltid likt, så man ikke kan sjekke om en e-post har konto."""
    _require_accounts(settings)
    _throttle(request, "forgot", 5, 3600)
    email = accounts.normalize_email(body.email)
    user = repo.get_user_by_email(db, email)
    if user is not None:
        token = accounts.make_reset_token(
            settings.secret_key.get_secret_value(), user.id, user.password_hash
        )
        link = f"{settings.public_base_url.rstrip('/')}/reset.html?token={token}"
        send_mail(
            settings,
            user.email,
            "Reset your Snipt password",
            "Someone asked to reset the password for your Snipt account.\n\n"
            f"Choose a new password here (the link works for 1 hour):\n{link}\n\n"
            "If it wasn't you, you can ignore this email.\n",
        )
    return {"message": "If the email has an account, we've sent a reset link."}


@router.post("/auth/reset", response_model=MeOut)
def reset_password(
    body: ResetIn, request: Request, response: Response, settings: SettingsDep, db: DbDep
) -> MeOut:
    _require_accounts(settings)
    _throttle(request, "reset", 10, 3600)
    parsed = accounts.parse_reset_token(body.token)
    user = db.get(User, parsed[0]) if parsed else None
    secret = settings.secret_key.get_secret_value()
    if user is None or not accounts.check_reset_token(secret, body.token, user.password_hash):
        raise HTTPException(
            status_code=400, detail="The link is invalid or has expired. Ask for a new one."
        )
    problem = accounts.password_problem(body.password)
    if problem:
        raise InputValidationError("svakt passord", user_message=problem)
    user.password_hash = accounts.hash_password(body.password)
    repo.delete_user_sessions(db, user.id)  # logg ut overalt
    _start_session(response, db, user, settings)
    return me_out(db, user, settings)


# --- Konto ----------------------------------------------------------------------


@router.get("/me", response_model=MeOut)
def me(user: RequiredUserDep, settings: SettingsDep, db: DbDep) -> MeOut:
    return me_out(db, user, settings)


@router.get("/me/jobs", response_model=list[JobOut])
def my_jobs(user: RequiredUserDep, settings: SettingsDep, db: DbDep) -> list[JobOut]:
    return [serialize_job(j, settings) for j in repo.jobs_for_user(db, user.id)]


@router.post("/me/delete", status_code=204)
def delete_account(
    body: DeleteIn,
    request: Request,
    response: Response,
    user: RequiredUserDep,
    settings: SettingsDep,
    db: DbDep,
) -> Response:
    """Sletter kontoen, jobbene og filene. Et aktivt abonnement må sies opp i Stripe først."""
    if has_password(user):
        if not accounts.verify_password(body.password, user.password_hash):
            raise HTTPException(status_code=401, detail="Wrong password.")
    elif accounts.normalize_email(body.password) != user.email:
        raise HTTPException(status_code=401, detail="Type your email address to confirm.")
    if user.plan in PAID_PLANS and user.subscription_status in billing.ACTIVE_STATUSES:
        raise HTTPException(
            status_code=409,
            detail="Cancel your subscription under 'Manage billing' before deleting the account.",
        )
    storage = get_storage(settings)
    for job in db.query(Job).filter(Job.user_id == user.id).all():
        storage.delete_job(job.id)
        db.delete(job)
    repo.delete_user_sessions(db, user.id)
    repo.delete_user_topups(db, user.id)
    db.delete(user)
    response.delete_cookie(COOKIE, path="/")
    response.status_code = 204
    log.info("user deleted")
    return response


# --- Betaling -------------------------------------------------------------------


def _stripe(request: Request, settings: Settings) -> billing.StripeClient:
    if not settings.billing_enabled or settings.stripe_secret_key is None:
        raise HTTPException(status_code=404, detail="Payments are not enabled.")
    factory = getattr(request.app.state, "stripe_factory", None)
    if factory is not None:
        client: billing.StripeClient = factory()
        return client
    return billing.StripeClient(settings.stripe_secret_key.get_secret_value())


@router.post("/billing/checkout")
def checkout(
    request: Request,
    user: RequiredUserDep,
    settings: SettingsDep,
    body: CheckoutIn | None = None,
) -> dict[str, str]:
    stripe = _stripe(request, settings)
    plan = (body or CheckoutIn()).plan
    if user.plan != Plan.FREE:
        raise HTTPException(
            status_code=409, detail="You already have a plan. Switch plans under 'Manage billing'."
        )
    prices = settings.price_ids(plan)
    if not prices:
        raise HTTPException(status_code=404, detail="This plan is not available.")
    base = settings.public_base_url.rstrip("/")
    client_secret = stripe.create_checkout(
        price_id=prices[0],
        user_id=user.id,
        email=user.email,
        customer_id=user.stripe_customer_id,
        return_url=f"{base}/account.html?upgraded=1&session_id={{CHECKOUT_SESSION_ID}}",
        plan=plan,
    )
    return {"client_secret": client_secret}


@router.post("/billing/topup")
def buy_minutes(request: Request, user: RequiredUserDep, settings: SettingsDep) -> dict[str, str]:
    """Engangskjøp av ekstraminutter (betalte planer; gratisbrukere oppgraderer i stedet)."""
    stripe = _stripe(request, settings)
    if not settings.topup_enabled:
        raise HTTPException(status_code=404, detail="Extra minutes are not available.")
    if user.plan not in PAID_PLANS:
        raise HTTPException(status_code=409, detail="Extra minutes are part of Pro. Upgrade first.")
    base = settings.public_base_url.rstrip("/")
    assert settings.stripe_price_topup
    client_secret = stripe.create_checkout(
        price_id=settings.stripe_price_topup,
        user_id=user.id,
        email=user.email,
        customer_id=user.stripe_customer_id,
        return_url=f"{base}/account.html?topup=1&session_id={{CHECKOUT_SESSION_ID}}",
        topup=True,
    )
    return {"client_secret": client_secret}


@router.post("/billing/portal")
def portal(request: Request, user: RequiredUserDep, settings: SettingsDep) -> dict[str, str]:
    stripe = _stripe(request, settings)
    if not user.stripe_customer_id:
        raise HTTPException(status_code=409, detail="You have no billing account yet.")
    base = settings.public_base_url.rstrip("/")
    return {
        "url": stripe.create_portal(
            customer_id=user.stripe_customer_id, return_url=f"{base}/account.html"
        )
    }


def _ts(value: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(value), UTC)
    except (TypeError, ValueError):
        return None


def apply_subscription(user: User, sub: dict[str, Any], settings: Settings) -> None:
    user.stripe_subscription_id = sub.get("id") or user.stripe_subscription_id
    user.subscription_status = sub.get("status")
    items = (sub.get("items") or {}).get("data") or []
    period_end = sub.get("current_period_end") or (
        items[0].get("current_period_end") if items else None
    )
    user.current_period_end = _ts(period_end)
    user.plan = billing.plan_for_subscription(
        sub, settings.price_ids("pro"), settings.price_ids("studio")
    )


def _apply_topup(db: Session, user: User, obj: dict[str, Any], settings: Settings) -> None:
    if obj.get("payment_status") != "paid" or (obj.get("metadata") or {}).get("kind") != "topup":
        log.warning("ignored payment checkout", extra={"user_id": user.id})
        return
    user.stripe_customer_id = obj.get("customer") or user.stripe_customer_id
    added = repo.add_topup(db, user.id, settings.topup_minutes, str(obj.get("id") or ""))
    log.info("minutes bought", extra={"user_id": user.id, "new": added})


@router.post("/billing/webhook")
async def webhook(request: Request, settings: SettingsDep, db: DbDep) -> dict[str, bool]:
    if not settings.billing_enabled or settings.stripe_webhook_secret is None:
        raise HTTPException(status_code=404, detail="Payments are not enabled.")
    payload = await request.body()
    try:
        event = billing.verify_webhook(
            payload,
            request.headers.get("stripe-signature", ""),
            settings.stripe_webhook_secret.get_secret_value(),
        )
    except billing.BillingError as exc:
        log.warning("rejected stripe webhook", extra={"detail": exc.detail})
        raise HTTPException(status_code=400, detail="Invalid signature.") from exc
    handle_event(db, event, settings, stripe=_stripe(request, settings))
    return {"received": True}


def _latest_subscription(
    obj: dict[str, Any], kind: str, stripe: billing.StripeClient | None
) -> dict[str, Any]:
    """Henter abonnementet på nytt, så en gammel hendelse som kommer sent ikke vinner."""
    if stripe is None or kind == "customer.subscription.deleted" or not obj.get("id"):
        return obj
    try:
        fresh = stripe.get_subscription(str(obj["id"]))
    except billing.BillingError as exc:
        log.warning("could not refresh subscription", extra={"detail": exc.detail})
        return obj
    return fresh if fresh.get("id") == obj.get("id") else obj


def handle_event(
    db: Session,
    event: dict[str, Any],
    settings: Settings,
    stripe: billing.StripeClient | None = None,
) -> None:
    kind = event.get("type", "")
    obj: dict[str, Any] = (event.get("data") or {}).get("object") or {}
    if kind == "checkout.session.completed":
        try:
            user = db.get(User, int(obj.get("client_reference_id") or 0))
        except ValueError:
            user = None
        if user is None:
            log.warning("checkout for unknown user", extra={"event": event.get("id")})
            return
        if obj.get("mode") == "payment":
            _apply_topup(db, user, obj, settings)
            return
        user.stripe_customer_id = obj.get("customer") or user.stripe_customer_id
        user.stripe_subscription_id = obj.get("subscription") or user.stripe_subscription_id
        if obj.get("payment_status") in ("paid", "no_payment_required"):
            chosen = (obj.get("metadata") or {}).get("plan")
            user.plan = chosen if chosen in PAID_PLANS else Plan.PRO
            user.subscription_status = user.subscription_status or "active"
        log.info("checkout completed", extra={"user_id": user.id})
    elif kind in (
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
    ):
        customer = obj.get("customer")
        user = repo.get_user_by_customer(db, customer) if customer else None
        if user is None:
            meta = obj.get("metadata") or {}
            try:
                user = db.get(User, int(meta.get("user_id") or 0))
            except ValueError:
                user = None
            if user is not None and customer:
                user.stripe_customer_id = customer
        if user is None:
            log.warning("subscription for unknown customer", extra={"event": event.get("id")})
            return
        apply_subscription(user, _latest_subscription(obj, kind, stripe), settings)
        if kind == "customer.subscription.deleted":
            user.plan = Plan.FREE
        log.info(
            "subscription changed",
            extra={"user_id": user.id, "status": user.subscription_status, "plan": user.plan},
        )


# --- CSRF -------------------------------------------------------------------------


class CsrfMiddleware:
    """Avviser endrende forespørsler fra andre nettsteder (Origin/Sec-Fetch-Site)."""

    SAFE = frozenset({"GET", "HEAD", "OPTIONS"})

    def __init__(self, app: ASGIApp, trusted_hosts: frozenset[str] = frozenset()) -> None:
        self.app = app
        self.trusted_hosts = trusted_hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope["method"] not in self.SAFE
            and scope.get("path") != WEBHOOK_PATH
            and not _same_origin(scope, self.trusted_hosts)
        ):
            body = b'{"error":{"code":"http_403","message":"Cross-site request blocked."}}'
            await send(
                {
                    "type": "http.response.start",
                    "status": 403,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


def _same_origin(scope: Scope, trusted: frozenset[str] = frozenset()) -> bool:
    headers: dict[str, str] = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
    origin = headers.get("origin")
    if origin:
        netloc = urlparse(origin).netloc
        return netloc == headers.get("host", "") or netloc in trusted
    # Uten Origin: stol på Sec-Fetch-Site når nettleseren sender den.
    return headers.get("sec-fetch-site", "same-origin") in {"same-origin", "none"}
