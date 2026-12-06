"""Fargeemojier som PNG-bilder.

libass tegner fargeemojier dårlig (ofte svart-hvitt eller tomme ruter), så emojier
tegnes med Pillow og Noto Color Emoji og legges oppå videoen med ffmpeg.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from core.storage import atomic_path

log = logging.getLogger("klipp.emoji")

# Noto Color Emoji er en bitmap-font som bare finnes i størrelse 109.
_NATIVE_SIZE = 109
_lock = threading.Lock()


def emoji_filename(emoji: str) -> str:
    return "-".join(f"{ord(c):x}" for c in emoji if ord(c) != 0xFE0F) + ".png"


def render_emoji(emoji: str, out_dir: Path, font_path: Path) -> Path | None:
    """Tegner emojien til `out_dir` (cachet) og returnerer stien, eller None hvis det ikke går."""
    path = out_dir / emoji_filename(emoji)
    if path.exists():
        return path
    try:
        from PIL import Image, ImageDraw, ImageFont

        with _lock:  # FreeType er ikke trådsikker for delte fonter
            font = ImageFont.truetype(str(font_path), _NATIVE_SIZE)
            canvas = Image.new("RGBA", (_NATIVE_SIZE * 2, _NATIVE_SIZE * 2), (0, 0, 0, 0))
            ImageDraw.Draw(canvas).text((10, 10), emoji, font=font, embedded_color=True)
        box = canvas.getbbox()
        if box is None:
            log.warning("emoji rendered empty", extra={"emoji": emoji})
            return None
        with atomic_path(path) as tmp:
            canvas.crop(box).save(tmp, format="PNG")
        return path
    except (OSError, ValueError) as exc:
        log.warning("emoji render failed", extra={"emoji": emoji, "error": str(exc)})
        return None
