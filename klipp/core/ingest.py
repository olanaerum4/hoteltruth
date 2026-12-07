"""Inndata: opplasting (MIME-sjekk) og nedlasting fra URL med yt-dlp."""

from __future__ import annotations

import base64
import binascii
import contextlib
import ipaddress
import logging
import shutil
import socket
import tempfile
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import filetype

from core.config import Settings
from core.errors import DownloadError, InputValidationError, TransientDownloadError
from core.security import sanitize_filename
from core.storage import atomic_path

log = logging.getLogger("klipp.ingest")

ALLOWED_VIDEO_MIME = frozenset(
    {
        "video/mp4",
        "video/x-m4v",
        "video/quicktime",
        "video/x-matroska",
        "video/webm",
        "video/x-msvideo",
        "video/mpeg",
        "video/x-flv",
        "video/3gpp",
    }
)
SNIFF_BYTES = 8192


def sniff_mime(head: bytes) -> str | None:
    kind = filetype.guess(head)
    return kind.mime if kind else None


def check_video_mime(head: bytes) -> str:
    """Validerer innholdet (magiske bytes), ikke filendelsen."""
    mime = sniff_mime(head)
    if mime not in ALLOWED_VIDEO_MIME:
        raise InputValidationError(
            f"avvist MIME-type {mime!r}",
            user_message="Unsupported file type. Upload a video (MP4, MOV, MKV, WebM, AVI).",
        )
    return mime


def upload_extension(filename: str | None, mime: str) -> str:
    by_mime = {
        "video/mp4": ".mp4",
        "video/x-m4v": ".m4v",
        "video/quicktime": ".mov",
        "video/x-matroska": ".mkv",
        "video/webm": ".webm",
        "video/x-msvideo": ".avi",
        "video/mpeg": ".mpg",
        "video/x-flv": ".flv",
        "video/3gpp": ".3gp",
    }
    if mime in by_mime:
        return by_mime[mime]
    suffix = Path(sanitize_filename(filename or "")).suffix.lower()  # pragma: no cover
    return suffix if 1 < len(suffix) <= 6 else ".mp4"  # pragma: no cover


async def save_stream(chunks: AsyncIterator[bytes], dest: Path, max_bytes: int) -> int:
    """Skriver en opplasting til disk i biter, med størrelsesgrense og MIME-sjekk på starten."""
    total = 0
    head = b""
    with atomic_path(dest) as tmp, tmp.open("wb") as fh:
        async for chunk in chunks:
            if not chunk:
                continue
            total += len(chunk)
            if total > max_bytes:
                raise InputValidationError(
                    "for stor fil",
                    user_message=f"The file is too large (maximum {max_bytes // (1024 * 1024)} MB).",
                )
            if len(head) < SNIFF_BYTES:
                head += chunk[: SNIFF_BYTES - len(head)]
            fh.write(chunk)
        fh.flush()
        if total == 0:
            raise InputValidationError("tom fil", user_message="The file is empty.")
        check_video_mime(head)
    return total


# --- URL-er -------------------------------------------------------------------------------


def _is_public_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    return addr.is_global and not addr.is_multicast


def validate_url(url: str, *, resolver: Callable[[str], list[str]] | None = None) -> str:
    """Tillater bare http(s) til offentlige verter (beskyttelse mot SSRF)."""
    url = url.strip()
    if len(url) > 2048:
        raise InputValidationError("for lang URL", user_message="The link is too long.")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise InputValidationError(
            "ugyldig skjema", user_message="The link must start with http:// or https://."
        )
    if parsed.username or parsed.password:
        raise InputValidationError(
            "innlogging i URL", user_message="Links with a username or password are not supported."
        )
    host = parsed.hostname
    resolve = resolver or _resolve
    try:
        ips = resolve(host)
    except OSError as exc:
        raise InputValidationError(
            "DNS-feil", user_message="We couldn't find the website in that link."
        ) from exc
    if not ips or not all(_is_public_ip(ip) for ip in ips):
        raise InputValidationError(
            "ikke-offentlig vert", user_message="The link must point to a public website."
        )
    return url


def _resolve(host: str) -> list[str]:
    return sorted({str(info[4][0]) for info in socket.getaddrinfo(host, None)})


@dataclass
class DownloadResult:
    path: Path
    title: str | None


_TRANSIENT_MARKERS = (
    "timed out",
    "timeout",
    "temporarily",
    "http error 5",
    "http error 429",
    "connection reset",
)


def download_url(
    url: str,
    dest_dir: Path,
    settings: Settings,
    *,
    ydl_factory: Any = None,
    http_client: Any = None,
) -> DownloadResult:
    """Laster ned til `dest_dir/source.<ext>`.

    YouTube-lenker går via VidFetch og/eller Vid Kraken når nøklene er satt, i den
    rekkefølgen. Er en tjeneste utilgjengelig (nøkkel, kvote, kapasitet, nede),
    prøves neste, og til slutt yt-dlp.
    """
    from core import vidfetch, vidkraken

    if settings.vidfetch_api_key is not None and vidkraken.is_youtube(url):
        try:
            path, title = vidfetch.download(url, dest_dir, settings, client=http_client)
            return DownloadResult(path=path, title=title)
        except vidfetch.VidFetchUnavailable as exc:
            log.warning("VidFetch utilgjengelig (%s); prøver neste nedlaster", exc)
        except TransientDownloadError as exc:
            # Med Vid Kraken som reserve prøver vi den med en gang i stedet for å vente.
            if settings.vidkraken_api_key is None:
                raise
            log.warning("VidFetch feilet midlertidig (%s); prøver Vid Kraken", exc.detail)
    if settings.vidkraken_api_key is not None and vidkraken.is_youtube(url):
        try:
            path, title = vidkraken.download(url, dest_dir, settings, client=http_client)
            return DownloadResult(path=path, title=title)
        except vidkraken.VidKrakenUnavailable as exc:
            log.warning("Vid Kraken utilgjengelig (%s); prøver yt-dlp", exc)
    return _download_with_ytdlp(url, dest_dir, settings, ydl_factory=ydl_factory)


def _download_with_ytdlp(
    url: str, dest_dir: Path, settings: Settings, *, ydl_factory: Any = None
) -> DownloadResult:
    """Laster ned med yt-dlp til `dest_dir/source.<ext>`."""
    import yt_dlp

    dest_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = dest_dir / ".download"
    tmp_dir.mkdir(exist_ok=True)
    max_seconds = settings.max_video_seconds
    h = settings.ytdlp_max_height

    def _match(info: dict[str, Any], *, incomplete: bool = False) -> str | None:
        if info.get("is_live"):
            return "Live streams are not supported."
        duration = info.get("duration")
        if duration and duration > max_seconds:
            return f"The video is too long (maximum {int(max_seconds // 60)} minutes)."
        return None

    opts: dict[str, Any] = {
        "format": f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b",
        "merge_output_format": "mp4",
        "outtmpl": str(tmp_dir / "download.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "socket_timeout": 30,
        "retries": 3,
        "max_filesize": settings.max_upload_bytes,
        "match_filter": _match,
        "restrictfilenames": True,
        "logger": log,
    }
    if settings.ytdlp_proxy is not None:
        opts["proxy"] = settings.ytdlp_proxy.get_secret_value()
    cookie_dir: str | None = None
    if settings.ytdlp_cookies is not None:
        cookie_dir = tempfile.mkdtemp(prefix="snipt-cookies-")
        cookie_file = Path(cookie_dir) / "cookies.txt"
        cookie_file.touch(mode=0o600)
        cookie_file.write_text(_cookie_text(settings.ytdlp_cookies.get_secret_value()))
        opts["cookiefile"] = str(cookie_file)
    factory = ydl_factory or yt_dlp.YoutubeDL
    try:
        with factory(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as exc:
        msg = str(exc)
        if settings.ytdlp_proxy is not None:
            msg = msg.replace(settings.ytdlp_proxy.get_secret_value(), "[proxy]")
        reason = _match_reason(msg)
        if reason:
            raise DownloadError(msg, user_message=reason) from None
        if any(m in msg.lower() for m in _TRANSIENT_MARKERS):
            raise TransientDownloadError(msg) from None
        raise DownloadError(msg) from None
    finally:
        if cookie_dir is not None:
            shutil.rmtree(cookie_dir, ignore_errors=True)
    if info is None:
        raise DownloadError("yt-dlp returnerte ingen info")
    files = sorted(
        (p for p in tmp_dir.iterdir() if p.is_file() and not p.name.endswith((".part", ".ytdl"))),
        key=lambda p: p.stat().st_size,
        reverse=True,
    )
    if not files:
        reason = _match({**info})
        raise DownloadError(
            "ingen fil lastet ned", user_message=reason or DownloadError.user_message
        )
    final = dest_dir / f"source{files[0].suffix.lower() or '.mp4'}"
    files[0].replace(final)
    for leftover in tmp_dir.iterdir():
        leftover.unlink(missing_ok=True)
    tmp_dir.rmdir()
    title = info.get("title")
    return DownloadResult(path=final, title=str(title)[:500] if title else None)


BLOCKED_MESSAGE = (
    "The video site blocked the download from our server. "
    "Download the video yourself and upload the file here instead."
)
# Tegn på at nettstedet stopper nedlastinger fra skyservere (f.eks. YouTubes
# «Sign in to confirm you're not a bot»). Å prøve igjen hjelper ikke.
_BLOCKED_MARKERS = (
    "confirm you\u2019re not a bot",
    "confirm you're not a bot",
    "sign in to confirm",
    "http error 403",
)


def _cookie_text(value: str) -> str:
    """Cookies i Netscape-format, limt inn rett eller som base64 (én linje)."""
    value = value.strip()
    if "\t" not in value:
        with contextlib.suppress(binascii.Error, UnicodeDecodeError):
            value = base64.b64decode(value, validate=True).decode("utf-8")
    if not value.startswith("# "):
        value = "# Netscape HTTP Cookie File\n" + value
    return value + "\n"


def _match_reason(msg: str) -> str | None:
    for reason in ("Live streams are not supported.", "The video is too long"):
        if reason in msg:
            return msg[msg.index(reason) :].split("\n")[0]
    if any(m in msg.lower() for m in _BLOCKED_MARKERS):
        return BLOCKED_MESSAGE
    return None


def find_source(job_dir: Path) -> Path | None:
    for p in sorted(job_dir.glob("source.*")):
        if p.is_file():
            return p
    return None
