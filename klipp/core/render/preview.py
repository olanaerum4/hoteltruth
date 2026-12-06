"""Lett forhåndsvisning (480p) av et klipp med litt luft på begge sider, for redigeringsvisningen.

Nettleseren spiller av denne filen og tegner undertekster, emojier og utsnitt oppå,
så brukeren ser endringene med en gang. Den ferdige videoen rendres på serveren.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from core import ffmpeg
from core.render.edits import TRIM_PAD
from core.storage import atomic_path, atomic_write_text

PREVIEW_HEIGHT = 480


@dataclass(frozen=True)
class Preview:
    path: Path
    start: float  # kildetid der forhåndsvisningen begynner
    end: float


def preview_window(
    clip_start: float, clip_end: float, source_duration: float
) -> tuple[float, float]:
    """Området brukeren kan trimme innenfor: klippet pluss `TRIM_PAD` sekunder på hver side."""
    return max(0.0, clip_start - TRIM_PAD), min(source_duration, clip_end + TRIM_PAD)


def build_preview_command(source: Path, output: Path, start: float, end: float) -> list[str]:
    return [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-ss",
        f"{start:.3f}",
        "-t",
        f"{end - start:.3f}",
        "-i",
        str(source),
        "-vf",
        f"scale=-2:{PREVIEW_HEIGHT}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "30",
        "-g",
        "15",  # tette nøkkelbilder, så hopping i tidslinjen går raskt
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-threads",
        "2",
        "-movflags",
        "+faststart",
        str(output),
    ]


def ensure_preview(source: Path, job_dir: Path, index: int, window: tuple[float, float]) -> Preview:
    """Lager forhåndsvisningen hvis den mangler eller gjelder et annet område."""
    path = job_dir / "preview" / f"clip_{index:02d}.mp4"
    meta = path.with_suffix(".json")
    start, end = round(window[0], 3), round(window[1], 3)
    if path.is_file() and meta.is_file():
        try:
            saved = json.loads(meta.read_text(encoding="utf-8"))
            if saved.get("window") == [start, end]:
                return Preview(path, start, end)
        except ValueError:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_path(path) as tmp:
        ffmpeg.run(build_preview_command(source, tmp, start, end), timeout=300)
    atomic_write_text(meta, json.dumps({"window": [start, end]}))
    return Preview(path, start, end)
