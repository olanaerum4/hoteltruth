"""B-roll: korte stockvideoer fra Pexels eller Pixabay (gratis API-er).

AI-redaktøren foreslår søkeord. Her søkes det, beste stående (9:16) video velges,
og den lastes ned til jobbmappen. Alt er «best effort»: feiler et søk, blir det
bare ingen B-roll på det stedet.

Lisens: begge tjenestene tillater gratis bruk uten kreditering i videoen, men
API-vilkårene ber om at tjenesten nevnes der resultatene vises (se resultatsiden).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from core.config import Settings
from core.errors import KlippError
from core.llm.enrich import ClipExtras
from core.probe import probe
from core.storage import atomic_path

log = logging.getLogger("klipp.broll")

MAX_BYTES = 80 * 1024 * 1024
ALLOWED_HOSTS = ("pexels.com", "pixabay.com", "vimeo.com", "vimeocdn.com")


@dataclass(frozen=True)
class StockVideo:
    url: str
    width: int
    height: int
    duration: float
    provider: str


class StockProvider(Protocol):
    name: str

    def search(self, query: str) -> list[StockVideo]: ...


def _score(v: StockVideo, target_h: int) -> tuple[int, int, float]:
    portrait = 0 if v.height >= v.width else 1
    return (portrait, abs(v.height - target_h), -v.duration)


class PexelsProvider:
    name = "pexels"

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=20)
        self.headers = {"Authorization": api_key}

    def search(self, query: str) -> list[StockVideo]:
        r = self.client.get(
            "https://api.pexels.com/videos/search",
            params={"query": query, "orientation": "portrait", "per_page": 6, "size": "medium"},
            headers=self.headers,
        )
        r.raise_for_status()
        out: list[StockVideo] = []
        for video in r.json().get("videos", []):
            for f in video.get("video_files", []):
                if f.get("file_type") == "video/mp4" and f.get("link") and f.get("height"):
                    out.append(
                        StockVideo(
                            f["link"],
                            int(f.get("width") or 0),
                            int(f["height"]),
                            float(video.get("duration") or 0),
                            self.name,
                        )
                    )
        return out


class PixabayProvider:
    name = "pixabay"

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=20)
        self.api_key = api_key

    def search(self, query: str) -> list[StockVideo]:
        r = self.client.get(
            "https://pixabay.com/api/videos/",
            params={"key": self.api_key, "q": query, "per_page": 6, "safesearch": "true"},
        )
        r.raise_for_status()
        out: list[StockVideo] = []
        for hit in r.json().get("hits", []):
            for v in (hit.get("videos") or {}).values():
                if isinstance(v, dict) and v.get("url") and v.get("height"):
                    out.append(
                        StockVideo(
                            v["url"],
                            int(v.get("width") or 0),
                            int(v["height"]),
                            float(hit.get("duration") or 0),
                            self.name,
                        )
                    )
        return out


CREDITS = {
    "pexels": ("Pexels", "https://www.pexels.com"),
    "pixabay": ("Pixabay", "https://pixabay.com"),
}


def provider_name(settings: Settings) -> str | None:
    """Hvilken tjeneste som brukes (uten å lage en klient), for kreditering i grensesnittet."""
    if settings.broll_max_per_clip == 0:
        return None
    choice = settings.broll_provider
    if choice in ("auto", "pexels") and settings.pexels_api_key:
        return "pexels"
    if choice in ("auto", "pixabay") and settings.pixabay_api_key:
        return "pixabay"
    return None


def get_provider(settings: Settings) -> StockProvider | None:
    choice = settings.broll_provider
    pexels = settings.pexels_api_key.get_secret_value() if settings.pexels_api_key else None
    pixabay = settings.pixabay_api_key.get_secret_value() if settings.pixabay_api_key else None
    if choice in ("auto", "pexels") and pexels:
        return PexelsProvider(pexels)
    if choice in ("auto", "pixabay") and pixabay:
        return PixabayProvider(pixabay)
    if choice in ("pexels", "pixabay"):
        log.warning("broll provider has no api key", extra={"provider": choice})
    return None


def _allowed(url: str) -> bool:
    p = urlparse(url)
    host = (p.hostname or "").lower()
    return p.scheme == "https" and any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


def download(url: str, dest: Path, client: httpx.Client) -> Path:
    if not _allowed(url):
        raise ValueError(f"ikke tillatt vert for B-roll: {url}")
    with atomic_path(dest) as tmp, client.stream("GET", url, follow_redirects=True) as r:
        r.raise_for_status()
        size = 0
        with tmp.open("wb") as fh:
            for chunk in r.iter_bytes(1 << 16):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError("B-roll-filen er for stor")
                fh.write(chunk)
    return dest


def fetch_broll(
    extras: dict[int, ClipExtras],
    job_dir: Path,
    provider: StockProvider,
    *,
    target_height: int = 1920,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Søker og laster ned B-roll for alle forslag som mangler fil. Returnerer statistikk."""
    client = client or httpx.Client(timeout=60)
    found = missing = 0
    used: set[str] = set()
    for index, ex in sorted(extras.items()):
        for n, b in enumerate(ex.broll):
            if b.file and (job_dir / b.file).is_file():
                found += 1
                continue
            rel = f"broll/clip_{index:02d}_{n}.mp4"
            try:
                candidates = [
                    v
                    for v in provider.search(b.query)
                    if v.url not in used and (not v.duration or v.duration >= b.end - b.start)
                ]
                if not candidates:
                    missing += 1
                    continue
                best = min(candidates, key=lambda v: _score(v, target_height))
                download(best.url, job_dir / rel, client)
                info = probe(job_dir / rel)
                if not info.width:
                    raise ValueError("ingen videostrøm")
                used.add(best.url)
                b.file = rel
                found += 1
            except (httpx.HTTPError, ValueError, OSError, KlippError) as exc:
                log.warning("broll failed", extra={"query": b.query, "error": str(exc)})
                missing += 1
    return {"found": found, "missing": missing, "provider": provider.name}
