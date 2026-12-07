"""Kontoer: passord, økt-tokens, tilbakestillingslenker og planer.

Bare standardbiblioteket. Passord hashes med scrypt (memory-hard, innebygd i Python).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass

from core.config import Settings

# scrypt-parametre: ~16 MB minne og ~50 ms per hash på en vanlig server.
_N, _R, _P = 2**14, 8, 1
_DKLEN = 32
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
MIN_PASSWORD = 8
MAX_PASSWORD = 256


def normalize_email(email: str) -> str:
    return email.strip().lower()


def valid_email(email: str) -> bool:
    return len(email) <= 320 and bool(EMAIL_RE.match(email))


def password_problem(password: str) -> str | None:
    if len(password) < MIN_PASSWORD:
        return f"Use at least {MIN_PASSWORD} characters."
    if len(password) > MAX_PASSWORD:
        return "The password is too long."
    return None


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(
        password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=_DKLEN, maxmem=64 * 1024 * 1024
    )
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, expected = stored.split("$")
        if algo != "scrypt":
            return False
        dk = hashlib.scrypt(
            password.encode(),
            salt=_unb64(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(_unb64(expected)),
            maxmem=64 * 1024 * 1024,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk, _unb64(expected))


# Brukes når e-posten ikke finnes, så innlogging tar like lang tid uansett.
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# --- Tilbakestilling av passord -------------------------------------------
# Tokenet er signert med SECRET_KEY og bundet til nåværende passord-hash, så det
# slutter å virke i det øyeblikket passordet byttes (engangsbruk uten egen tabell).

RESET_TTL_SECONDS = 3600


def _reset_sig(secret: str, user_id: int, expires: int, password_hash: str) -> str:
    msg = f"reset:{user_id}:{expires}:{password_hash}".encode()
    return _b64(hmac.new(secret.encode(), msg, hashlib.sha256).digest())


def make_reset_token(
    secret: str, user_id: int, password_hash: str, *, now: float | None = None
) -> str:
    expires = int((now or time.time()) + RESET_TTL_SECONDS)
    return f"{user_id}.{expires}.{_reset_sig(secret, user_id, expires, password_hash)}"


def parse_reset_token(token: str) -> tuple[int, int, str] | None:
    try:
        uid, exp, sig = token.split(".", 2)
        return int(uid), int(exp), sig
    except ValueError:
        return None


def check_reset_token(
    secret: str, token: str, password_hash: str, *, now: float | None = None
) -> bool:
    parsed = parse_reset_token(token)
    if parsed is None:
        return False
    uid, exp, sig = parsed
    if exp < (now or time.time()):
        return False
    return hmac.compare_digest(sig, _reset_sig(secret, uid, exp, password_hash))


# --- Planer -----------------------------------------------------------------


PAID_PLANS = ("pro", "studio")


@dataclass(frozen=True)
class PlanLimits:
    name: str
    label: str
    monthly_minutes: int
    max_video_minutes: int
    visual_mode: bool
    price_label: str
    regular_price_label: str | None = None  # vises overstrøket ved tilbud
    max_active_jobs: int = 1
    priority_queue: bool = False
    # Celery-prioritet med Redis: lavere tall behandles først.
    priority: int = 6


def plan_limits(settings: Settings, plan: str) -> PlanLimits:
    if plan == "studio":
        return PlanLimits(
            "studio",
            "Studio",
            settings.plan_studio_minutes,
            settings.plan_studio_max_video_minutes,
            True,
            settings.plan_studio_price_label,
            max_active_jobs=3,
            priority_queue=True,
            priority=0,
        )
    if plan == "pro":
        return PlanLimits(
            "pro",
            "Pro",
            settings.plan_pro_minutes,
            settings.plan_pro_max_video_minutes,
            True,
            settings.plan_pro_price_label,
            regular_price_label=settings.plan_pro_regular_price_label or None,
            max_active_jobs=1,
            priority=3,
        )
    return PlanLimits(
        "free",
        "Free",
        settings.plan_free_minutes,
        settings.plan_free_max_video_minutes,
        False,
        "Free",
    )


def watermarked(settings: Settings, plan: str | None) -> bool:
    """Om klippene får «snipt»-merket: alltid med WATERMARK, ellers for gratisbrukere."""
    if settings.watermark:
        return True
    if not settings.watermark_free_plan or not settings.accounts_enabled:
        return False
    return plan not in PAID_PLANS


def visible_plans(settings: Settings) -> list[str]:
    """Planene som vises på pris-siden.

    Uten betaling vises alle planene som en forsmak («kommer snart»). Med betaling vises
    Studio bare når den har en Stripe-pris, så ingen ser en plan de ikke kan kjøpe.
    """
    show_studio = not settings.billing_enabled or bool(settings.price_ids("studio"))
    return ["free", "pro", *(["studio"] if show_studio else [])]


def allowed_seconds(
    settings: Settings, limits: PlanLimits, used_seconds: float, extra_minutes: float = 0
) -> float:
    """Lengste video brukeren kan lage nå: det minste av plangrense, minutter igjen og systemgrense.

    `extra_minutes` er kjøpte ekstraminutter denne måneden.
    """
    left = max(0.0, (limits.monthly_minutes + extra_minutes) * 60 - used_seconds)
    return min(left, limits.max_video_minutes * 60, settings.max_video_seconds)
