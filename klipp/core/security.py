"""Signerte nedlastingslenker og rensing av filnavn."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import time
import unicodedata

from core.errors import InputValidationError

# Bare nøkler i dette mønsteret kan serveres via signerte lenker.
SERVABLE_KEY = re.compile(
    r"^jobs/[0-9a-f]{32}/((clips|thumbs)/[A-Za-z0-9_.-]{1,100}|cards/[A-Za-z0-9_-]{1,60}\.(png|pdf|zip))$"
)
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_TRANSLIT = str.maketrans({"æ": "ae", "Æ": "AE", "ø": "o", "Ø": "O", "ß": "ss", "đ": "d", "ł": "l"})


def sanitize_filename(name: str, *, default: str = "video", max_len: int = 80) -> str:
    """Gjør et brukeroppgitt filnavn trygt: ASCII, ingen stier, ingen ledende punktum."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = (
        unicodedata.normalize("NFKD", name.translate(_TRANSLIT)).encode("ascii", "ignore").decode()
    )
    name = _UNSAFE.sub("_", name).strip("._-")
    if not name:
        return default
    if len(name) > max_len:
        stem, dot, ext = name.rpartition(".")
        if dot and 0 < len(ext) <= 8:
            name = stem[: max_len - len(ext) - 1] + "." + ext
        else:
            name = name[:max_len]
    return name


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _sig(secret: str, key: str, expires: int) -> str:
    mac = hmac.new(secret.encode(), f"{key}\n{expires}".encode(), hashlib.sha256)
    return _b64(mac.digest()[:24])


def sign_key(
    secret: str, key: str, ttl_seconds: int, *, now: float | None = None
) -> dict[str, str]:
    if not SERVABLE_KEY.match(key):
        raise InputValidationError(f"nøkkelen kan ikke signeres: {key!r}")
    expires = int((now if now is not None else time.time()) + ttl_seconds)
    return {"k": key, "e": str(expires), "s": _sig(secret, key, expires)}


def verify_signature(
    secret: str, key: str, expires: str, signature: str, *, now: float | None = None
) -> bool:
    if not SERVABLE_KEY.match(key) or ".." in key:
        return False
    try:
        exp = int(expires)
    except ValueError:
        return False
    if exp < (now if now is not None else time.time()):
        return False
    return hmac.compare_digest(_sig(secret, key, exp), signature)
