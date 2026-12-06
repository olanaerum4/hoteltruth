"""Nedlasting av YouTube-videoer via Vid Kraken.

Vid Kraken er et betalt API som henter YouTube-videoer forbi YouTubes botsjekk,
som ellers stopper nedlastinger fra skyservere. Flyten: POST /download gir en
jobb, GET /download/{jobId} til status er COMPLETED, så hentes filen fra
`downloadUrl` (uten API-nøkkel).

Feiltyper:
- `VidKrakenUnavailable`: nøkkelen virker ikke, kvoten er brukt opp eller
  tjenesten er nede. Kalleren prøver da yt-dlp i stedet.
- `DownloadError`: videoen kan ikke hentes (privat, slettet, for lang …).
- `TransientDownloadError`: midlertidig feil; jobben prøves igjen senere.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from core.config import Settings
from core.errors import DownloadError, TransientDownloadError

log = logging.getLogger(__name__)

YOUTUBE_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtu.be",
        "youtube-nocookie.com",
        "www.youtube-nocookie.com",
    }
)
VIDEO_FORMATS = (1080, 720, 480, 360)
POLL_SECONDS = 3.0
CHUNK = 1024 * 1024

# Feilkoder fra Vid Kraken og hva brukeren får se.
_USER_MESSAGES = {
    "AGE_RESTRICTED": "This video is age-restricted on YouTube and can't be downloaded.",
    "MEMBERS_ONLY": "This video is for channel members only.",
    "PAYMENT_REQUIRED": "This video requires a purchase or rental.",
    "PRIVATE_VIDEO": "This video is private.",
    "VIDEO_PREMIERE": "This premiere hasn't aired yet. Try again once it has started.",
    "GEO_RESTRICTED": "This video isn't available in our server's region.",
    "VIDEO_PROCESSING": "YouTube is still processing this video. Try again in a few minutes.",
    "VIDEO_UNAVAILABLE": "This video is unavailable on YouTube.",
    "DRM_PROTECTED": "This video is copy-protected (DRM) and can't be downloaded.",
    "VIDEO_NOT_FOUND": "We couldn't find this video. It may have been deleted.",
    "LIVE_STREAM_IN_PROGRESS": "This stream is still live. Try again once it has ended.",
    "COPYRIGHTED_MUSIC": "This video contains copyrighted music and can't be downloaded.",
    "NO_DOWNLOAD_OPT_OUT": "The creator has turned off downloads for this video.",
    "FILE_TOO_LARGE": "The video file is too large. Try a shorter video.",
}
_RETRYABLE_CODES = frozenset({"NETWORK_ERROR"})


class VidKrakenUnavailable(Exception):
    """Vid Kraken kan ikke brukes akkurat nå (nøkkel, kvote eller tjenesten er nede)."""


def is_youtube(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    return host in YOUTUBE_HOSTS


def pick_format(max_height: int) -> str:
    """Største videoformat Vid Kraken tilbyr som ikke overstiger `max_height`."""
    for height in VIDEO_FORMATS:
        if height <= max_height:
            return str(height)
    return str(VIDEO_FORMATS[-1])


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
    assert settings.vidkraken_api_key is not None
    base = settings.vidkraken_base_url.rstrip("/")
    auth = {"Authorization": f"Bearer {settings.vidkraken_api_key.get_secret_value()}"}
    own_client = client is None
    http = client or httpx.Client(timeout=httpx.Timeout(30.0, read=120.0))
    try:
        job = _submit(http, base, auth, url, pick_format(settings.ytdlp_max_height))
        title = job.get("title")
        duration = job.get("duration")
        if isinstance(duration, (int, float)) and duration > settings.max_video_seconds:
            raise DownloadError(
                f"for lang video: {duration} s",
                user_message=(
                    "The video is too long "
                    f"(maximum {int(settings.max_video_seconds // 60)} minutes)."
                ),
            )
        status = _wait(http, base, auth, str(job["jobId"]), settings, sleep, clock)
        title = status.get("title") or title
        path = _fetch_file(http, str(status["downloadUrl"]), dest_dir, settings.max_upload_bytes)
        return path, str(title)[:500] if title else None
    finally:
        if own_client:
            http.close()


def _submit(
    http: httpx.Client, base: str, auth: dict[str, str], url: str, fmt: str
) -> dict[str, Any]:
    try:
        r = http.post(f"{base}/download", json={"url": url, "format": fmt}, headers=auth)
    except httpx.TransportError as exc:
        raise VidKrakenUnavailable(f"kunne ikke nå Vid Kraken: {type(exc).__name__}") from None
    if r.status_code in (401, 402, 403, 429) or r.status_code >= 500:
        raise VidKrakenUnavailable(f"HTTP {r.status_code}: {_error_text(r)}")
    if r.status_code >= 400:
        raise DownloadError(
            f"Vid Kraken avviste lenken: HTTP {r.status_code}: {_error_text(r)}",
            user_message="Couldn't download the video. Check that the link is a valid YouTube video.",
        )
    data = _json(r)
    if not data.get("jobId"):
        raise VidKrakenUnavailable("svar uten jobId")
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
    deadline = clock() + settings.vidkraken_timeout_seconds
    while True:
        try:
            r = http.get(f"{base}/download/{job_id}", headers=auth)
        except httpx.TransportError:
            r = None
        if r is not None and r.status_code < 400:
            data = _json(r)
            state = data.get("status")
            if state == "COMPLETED":
                if not data.get("downloadUrl"):
                    raise TransientDownloadError("Vid Kraken: COMPLETED uten downloadUrl")
                return data
            if state == "FAILED":
                code = str(data.get("errorCode") or "")
                detail = data.get("error") or code or "ukjent feil"
                msg = f"Vid Kraken: {code or 'FAILED'}: {detail}"
                if code in _RETRYABLE_CODES:
                    raise TransientDownloadError(msg)
                user = _USER_MESSAGES.get(code)
                raise DownloadError(msg, user_message=user) if user else DownloadError(msg)
        elif r is not None and r.status_code in (401, 403, 404):
            raise DownloadError(f"Vid Kraken: HTTP {r.status_code} ved statussjekk")
        if clock() >= deadline:
            raise TransientDownloadError("Vid Kraken brukte for lang tid")
        sleep(POLL_SECONDS)


def _fetch_file(http: httpx.Client, file_url: str, dest_dir: Path, max_bytes: int) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    tmp = dest_dir / "source.mp4.part"
    final = dest_dir / "source.mp4"
    written = 0
    try:
        # Nøkkelen sendes ikke til filverten.
        with http.stream("GET", file_url, follow_redirects=True) as r:
            if r.status_code >= 400:
                raise TransientDownloadError(f"Vid Kraken-fil: HTTP {r.status_code}")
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
        raise TransientDownloadError(f"Vid Kraken-fil: {type(exc).__name__}") from None
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    if written == 0:
        tmp.unlink(missing_ok=True)
        raise TransientDownloadError("Vid Kraken-fil: tom fil")
    tmp.replace(final)
    log.info("Vid Kraken: lastet ned %.1f MB", written / 1e6)
    return final


def _json(r: httpx.Response) -> dict[str, Any]:
    try:
        data = r.json()
    except ValueError:
        raise VidKrakenUnavailable(f"ugyldig svar (HTTP {r.status_code})") from None
    if not isinstance(data, dict):
        raise VidKrakenUnavailable("ugyldig svar")
    return data


def _error_text(r: httpx.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return (r.text or "")[:200]
    if isinstance(body, dict):
        return str(body.get("error") or body.get("message") or body.get("code") or "")[:200]
    return ""
