"""Nedlasting av YouTube-videoer via VidFetch (https://www.vidfetch.dev).

VidFetch er et betalt API (1 GB gratis i måneden, deretter per GB) som henter
YouTube-videoer forbi botsjekken som ellers stopper skyservere. Flyten:

1. POST /v1/info (gratis): tittel og lengde, så for lange videoer stoppes før
   de koster noe.
2. POST /v1/downloads med `destination: "url"`: gir en jobb (202).
3. GET /v1/downloads/{id} til status er `completed`, så hentes filen fra
   `download_url` (uten API-nøkkel).
4. DELETE /v1/downloads/{id}: kopien hos VidFetch slettes med en gang.

Mislykkede jobber koster ingenting.

Feiltyper:
- `VidFetchUnavailable`: nøkkelen virker ikke, kvoten er brukt opp, kapasiteten er
  full eller tjenesten er nede. Kalleren prøver da neste nedlaster.
- `DownloadError`: videoen kan ikke hentes (privat, slettet, for lang …).
- `TransientDownloadError`: midlertidig feil; jobben prøves igjen senere.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from core.config import Settings
from core.errors import DownloadError, TransientDownloadError

log = logging.getLogger(__name__)

VIDEO_FORMATS = (2160, 1440, 1080, 720, 480, 360, 240, 144)
POLL_SECONDS = 3.0
CHUNK = 1024 * 1024

# Feilkoder på en mislykket jobb, og hva brukeren får se.
_USER_MESSAGES = {
    "video_unavailable": (
        "This video is private, deleted, age-restricted or not available. "
        "Try another link, or upload the file instead."
    ),
    "invalid_url": "That link is not a single YouTube video. Paste the video's own URL.",
    "audio_track_missing": "The audio track of this video isn't available, so it can't be used.",
    "format_unavailable": "This video isn't available in a usable quality.",
}
# Koder der en ny runde senere kan lykkes.
_RETRYABLE_CODES = frozenset({"download_failed", "no_capacity", "rate_limited", "quota_reserved"})
# Koder som betyr at VidFetch ikke kan brukes nå, så neste nedlaster bør prøves.
_UNAVAILABLE_CODES = frozenset({"quota_exceeded", "no_capacity", "quota_reserved"})


class VidFetchUnavailable(Exception):
    """VidFetch kan ikke brukes akkurat nå (nøkkel, kvote, kapasitet eller nede)."""


def pick_format(max_height: int) -> str:
    """Største videoformat VidFetch tilbyr som ikke overstiger `max_height`."""
    for height in VIDEO_FORMATS:
        if height <= max_height:
            return f"{height}p"
    return f"{VIDEO_FORMATS[-1]}p"


def download(
    url: str,
    dest_dir: Path,
    settings: Settings,
    *,
    client: httpx.Client | None = None,
    sleep: Callable[[float], None] | None = None,
    clock: Callable[[], float] | None = None,
) -> tuple[Path, str | None]:
    """Laster ned til `dest_dir/source.mp4` og returnerer (sti, tittel)."""
    sleep = sleep or time.sleep
    clock = clock or time.monotonic
    assert settings.vidfetch_api_key is not None
    base = settings.vidfetch_base_url.rstrip("/")
    auth = {"Authorization": f"Bearer {settings.vidfetch_api_key.get_secret_value()}"}
    own_client = client is None
    http = client or httpx.Client(timeout=httpx.Timeout(30.0, read=120.0))
    try:
        info = _info(http, base, auth, url)
        title = info.get("title")
        duration = info.get("duration_seconds", info.get("duration"))
        if isinstance(duration, (int, float)) and duration > settings.max_video_seconds:
            raise DownloadError(
                f"for lang video: {duration} s",
                user_message=(
                    "The video is too long "
                    f"(maximum {int(settings.max_video_seconds // 60)} minutes)."
                ),
            )
        job = _submit(http, base, auth, url, pick_format(settings.ytdlp_max_height))
        job_id = str(job["id"])
        try:
            done = _wait(http, base, auth, job_id, settings, sleep, clock)
            title = done.get("title") or title
            path = _fetch_file(http, str(done["download_url"]), dest_dir, settings.max_upload_bytes)
        finally:
            _delete(http, base, auth, job_id)
        return path, str(title)[:500] if title else None
    finally:
        if own_client:
            http.close()


def _info(http: httpx.Client, base: str, auth: dict[str, str], url: str) -> dict[str, Any]:
    """Gratis forhåndssjekk. Feil her stopper ikke nedlastingen, bortsett fra tydelige svar."""
    try:
        r = http.post(f"{base}/v1/info", json={"url": url}, headers=auth)
    except httpx.TransportError as exc:
        raise VidFetchUnavailable(f"kunne ikke nå VidFetch: {type(exc).__name__}") from None
    if r.status_code in (401, 402, 403):
        raise VidFetchUnavailable(f"HTTP {r.status_code}: {_error_code(r)}")
    if r.status_code == 400 and _error_code(r) == "invalid_url":
        raise DownloadError(
            "VidFetch: invalid_url",
            user_message=_USER_MESSAGES["invalid_url"],
        )
    if r.status_code >= 400:
        return {}
    try:
        data = r.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _submit(
    http: httpx.Client, base: str, auth: dict[str, str], url: str, fmt: str
) -> dict[str, Any]:
    body = {"url": url, "format": fmt, "destination": "url"}
    try:
        r = http.post(f"{base}/v1/downloads", json=body, headers=auth)
    except httpx.TransportError as exc:
        raise VidFetchUnavailable(f"kunne ikke nå VidFetch: {type(exc).__name__}") from None
    if r.status_code in (401, 402, 403, 429) or r.status_code >= 500:
        raise VidFetchUnavailable(f"HTTP {r.status_code}: {_error_code(r)}")
    if r.status_code >= 400:
        code = _error_code(r)
        raise DownloadError(
            f"VidFetch avviste lenken: HTTP {r.status_code}: {code}",
            user_message=_USER_MESSAGES.get(
                code, "Couldn't download the video. Check that the link is a valid YouTube video."
            ),
        )
    data = _json(r)
    if not data.get("id"):
        raise VidFetchUnavailable("svar uten id")
    return data


def _wait(
    http: httpx.Client,
    base: str,
    auth: dict[str, str],
    job_id: str,
    settings: Settings,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
) -> dict[str, Any]:
    deadline = clock() + settings.vidfetch_timeout_seconds
    while True:
        try:
            r = http.get(f"{base}/v1/downloads/{job_id}", headers=auth)
        except httpx.TransportError:
            r = None
        if r is not None and r.status_code < 400:
            data = _json(r)
            state = data.get("status")
            if state == "completed":
                if not data.get("download_url"):
                    raise TransientDownloadError("VidFetch: completed uten download_url")
                return data
            if state in ("failed", "deleted", "expired"):
                _raise_failed(data)
        elif r is not None and r.status_code in (401, 403, 404):
            raise DownloadError(f"VidFetch: HTTP {r.status_code} ved statussjekk")
        if clock() >= deadline:
            raise TransientDownloadError("VidFetch brukte for lang tid")
        sleep(POLL_SECONDS)


def _raise_failed(data: dict[str, Any]) -> None:
    detail = data.get("error") or data.get("error_detail") or {}
    if not isinstance(detail, dict):
        detail = {}
    code = str(data.get("error_code") or detail.get("code") or data.get("status") or "")
    text = data.get("error_message") or detail.get("message") or code or "ukjent feil"
    msg = f"VidFetch: {code or 'failed'}: {text}"
    if code in _UNAVAILABLE_CODES:
        raise VidFetchUnavailable(msg)
    if code in _RETRYABLE_CODES or detail.get("retryable") is True:
        raise TransientDownloadError(msg)
    user = _USER_MESSAGES.get(code)
    raise DownloadError(msg, user_message=user) if user else DownloadError(msg)


def _delete(http: httpx.Client, base: str, auth: dict[str, str], job_id: str) -> None:
    """Sletter kopien hos VidFetch. Feil her er ikke viktige (lenken utløper uansett)."""
    try:
        http.delete(f"{base}/v1/downloads/{job_id}", headers=auth)
    except httpx.HTTPError:
        log.info("VidFetch: kunne ikke slette jobb %s", job_id)


def _fetch_file(http: httpx.Client, file_url: str, dest_dir: Path, max_bytes: int) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    tmp = dest_dir / "source.mp4.part"
    final = dest_dir / "source.mp4"
    written = 0
    try:
        # Nøkkelen sendes ikke til filverten.
        with http.stream("GET", file_url, follow_redirects=True) as r:
            if r.status_code >= 400:
                raise TransientDownloadError(f"VidFetch-fil: HTTP {r.status_code}")
            with open(tmp, "wb") as fh:
                for chunk in r.iter_bytes(CHUNK):
                    written += len(chunk)
                    if written > max_bytes:
                        raise DownloadError(
                            "filen er for stor",
                            user_message="The video file is too large. Try a shorter video.",
                        )
                    fh.write(chunk)
    except httpx.TransportError as exc:
        tmp.unlink(missing_ok=True)
        raise TransientDownloadError(f"VidFetch-fil: {type(exc).__name__}") from None
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    if written == 0:
        tmp.unlink(missing_ok=True)
        raise TransientDownloadError("VidFetch-fil: tom fil")
    tmp.replace(final)
    log.info("VidFetch: lastet ned %.1f MB", written / 1e6)
    return final


def _json(r: httpx.Response) -> dict[str, Any]:
    try:
        data = r.json()
    except ValueError:
        raise VidFetchUnavailable(f"ugyldig svar (HTTP {r.status_code})") from None
    if not isinstance(data, dict):
        raise VidFetchUnavailable("ugyldig svar")
    return data


def _error_code(r: httpx.Response) -> str:
    """Feilkoden fra `{"detail": {"code": ...}}`, eller en kort tekst."""
    try:
        body = r.json()
    except ValueError:
        return (r.text or "")[:200]
    if isinstance(body, dict):
        detail = body.get("detail", body)
        if isinstance(detail, dict):
            return str(detail.get("code") or detail.get("message") or "")[:200]
        return str(detail)[:200]
    return ""
