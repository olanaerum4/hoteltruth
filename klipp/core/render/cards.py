"""Sitatkort: de beste setningene fra jobben som delbare bilder.

Ett kort per klipp (1080×1350, 4:5 – passer både LinkedIn og Instagram), pluss et
forsidekort og et sluttkort. Alt samles i en karusell: PDF for LinkedIn
(dokumentinnlegg) og ZIP med PNG-er for Instagram. Rendres med Pillow og Snipts
egne fonter, uten nettverk eller LLM-kall.

Sitatet kommer fra berikelsen (`ClipExtras.quote`, et ordrett utsnitt valgt av
LLM-en). Mangler det, brukes første hele setning i klippet.
"""

from __future__ import annotations

import json
import logging
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from core.llm.enrich import ClipExtras, clip_words, tidy_quote
from core.llm.validate import Moment
from core.storage import atomic_path, atomic_write_text
from core.transcribe.base import Word

log = logging.getLogger("klipp.render.cards")

W, H = 1080, 1350
FONTS = Path(__file__).parent / "fonts"
FALLBACK_FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")

BG = (255, 246, 234)
INK = (29, 21, 52)
INK_2 = (93, 82, 114)
WHITE = (255, 255, 255)
PINK = (255, 92, 168)
SUN = (255, 216, 74)
LIME = (198, 243, 94)
SKY = (127, 211, 255)
TINTS = [PINK, SUN, LIME, SKY]

MANIFEST = "cards.json"
MAX_SENTENCE_WORDS = 30


@dataclass
class Slide:
    kind: str  # cover | quote | end
    file: str
    clip: int | None = None
    quote: str | None = None


# ---------------------------------------------------------------- tekst og fonter


def _needs_fallback(text: str) -> bool:
    """Archivo dekker latinsk skrift; andre skriftsystemer får DejaVu."""
    return any(ord(ch) > 0x024F and not 0x2000 <= ord(ch) <= 0x206F for ch in text)


def _font(size: int, *, weight: int = 900, width: int = 100, text: str = "") -> Any:
    if text and _needs_fallback(text) and FALLBACK_FONT.is_file():
        return ImageFont.truetype(str(FALLBACK_FONT), size)
    font = ImageFont.truetype(str(FONTS / "Archivo.ttf"), size)
    font.set_variation_by_axes([weight, width])  # aksene er (wght, wdth)
    return font


def _mono(size: int) -> Any:
    return ImageFont.truetype(str(FONTS / "PlexMono-Medium.ttf"), size)


def wrap(text: str, font: Any, max_width: float) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if not line or font.getlength(candidate) <= max_width:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def fit_text(
    text: str, max_width: float, max_height: float, *, sizes: range, weight: int = 800
) -> tuple[Any, list[str], int]:
    """Største fontstørrelse der teksten får plass. Gir (font, linjer, linjehøyde)."""
    font: Any = None
    lines: list[str] = []
    lh = 0
    for size in sizes:
        font = _font(size, weight=weight, width=100, text=text)
        lines = wrap(text, font, max_width)
        lh = int(size * 1.16)
        if len(lines) * lh <= max_height and all(font.getlength(x) <= max_width for x in lines):
            break
    return font, lines, lh


def _ellipsize(text: str, font: Any, max_width: float) -> str:
    if font.getlength(text) <= max_width:
        return text
    while text and font.getlength(text + "…") > max_width:
        text = text[:-1]
    return text.rstrip() + "…"


def fallback_quote(words: list[Word]) -> str | None:
    """Første hele setning i klippet (ordrett), kuttet ved MAX_SENTENCE_WORDS."""
    picked: list[str] = []
    for w in words:
        picked.append(w.text)
        if re.search(r"[.!?…]$", w.text.strip()) and len(picked) >= 6:
            break
        if len(picked) >= MAX_SENTENCE_WORDS:
            break
    return tidy_quote(picked)


def _clock(seconds: float) -> str:
    s = int(seconds)
    return (
        f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
    )


# ---------------------------------------------------------------- tegning


def _sticker(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    fill: tuple[int, int, int],
    *,
    radius: int,
    shadow: int = 12,
    border: int = 7,
) -> None:
    x0, y0, x1, y1 = xy
    if shadow:
        draw.rounded_rectangle(
            (x0 + shadow, y0 + shadow, x1 + shadow, y1 + shadow), radius, fill=INK
        )
    draw.rounded_rectangle(xy, radius, fill=fill, outline=INK, width=border)


def _pill(
    img: Image.Image,
    text: str,
    font: Any,
    *,
    center: tuple[int, int],
    fill: tuple[int, int, int],
    color: tuple[int, int, int] = INK,
    angle: float = 0,
    pad: tuple[int, int] = (34, 16),
) -> None:
    """Et klistremerke (pille) som kan roteres."""
    tw = int(font.getlength(text))
    asc, desc = font.getmetrics()
    w, h = tw + pad[0] * 2, asc + desc + pad[1] * 2
    s = 10  # skygge
    layer = Image.new("RGBA", (w + s + 8, h + s + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((s, s, w + s - 1, h + s - 1), h // 2, fill=INK)
    d.rounded_rectangle((0, 0, w - 1, h - 1), h // 2, fill=fill, outline=INK, width=6)
    d.text((pad[0], pad[1]), text, font=font, fill=color)
    if angle:
        layer = layer.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    img.paste(layer, (center[0] - layer.width // 2, center[1] - layer.height // 2), layer)


def _counter(img: Image.Image, n: int, total: int) -> None:
    _pill(img, f"{n}/{total}", _mono(30), center=(W - 130, H - 72), fill=WHITE, pad=(22, 8))


def render_quote(
    quote: str,
    *,
    tint: tuple[int, int, int],
    source: str | None,
    at: float | None,
    n: int,
    total: int,
) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    box = (72, 110, W - 84, H - 170)
    _sticker(draw, box, WHITE, radius=46, shadow=16, border=8)
    # fargestripe øverst i kortet
    draw.rounded_rectangle((box[0] + 4, box[1] + 4, box[2] - 4, box[1] + 40), 40, fill=tint)
    draw.rectangle((box[0] + 4, box[1] + 22, box[2] - 4, box[1] + 44), fill=tint)
    draw.line((box[0] + 4, box[1] + 44, box[2] - 4, box[1] + 44), fill=INK, width=6)
    # stort anførselstegn
    qfont = _font(300, weight=900, width=110)
    draw.text(
        (box[0] + 52, box[1] + 30), "“", font=qfont, fill=tint, stroke_width=6, stroke_fill=INK
    )

    inner_w = box[2] - box[0] - 140
    top = box[1] + 300
    bottom = box[3] - 150
    font, lines, lh = fit_text(quote, inner_w, bottom - top, sizes=range(84, 39, -2))
    y = top + max(0, (bottom - top - len(lines) * lh) // 2 - 30)
    for line in lines:
        draw.text((box[0] + 70, y), line, font=font, fill=INK)
        y += lh

    meta_font = _mono(30)
    meta = " · ".join(x for x in (f"@ {_clock(at)}" if at is not None else None, source) if x)
    if meta:
        draw.line(
            (box[0] + 70, box[3] - 118, box[2] - 70, box[3] - 118), fill=(220, 214, 228), width=3
        )
        draw.text(
            (box[0] + 70, box[3] - 92),
            _ellipsize(meta, meta_font, inner_w),
            font=meta_font,
            fill=INK_2,
        )
    _counter(img, n, total)
    return img


def render_cover(title: str | None, count: int, total: int) -> Image.Image:
    img = Image.new("RGB", (W, H), PINK)
    draw = ImageDraw.Draw(img)
    # store former i bakgrunnen
    draw.ellipse((W - 330, -120, W + 150, 360), fill=SUN, outline=INK, width=8)
    draw.rounded_rectangle((-80, H - 360, 380, H + 80), 80, fill=LIME, outline=INK, width=8)
    lines = [f"{count} {'lines' if count != 1 else 'line'}", "worth", "saving"]
    size = 170
    head = _font(size, weight=900, width=112)
    while size > 90 and max(head.getlength(x) for x in lines) > W - 200:
        size -= 6
        head = _font(size, weight=900, width=112)
    y = 230
    for line in lines:
        draw.text((90, y), line, font=head, fill=INK)
        y += int(size * 1.02)
    if title:
        box_top = y + 70
        tfont, tlines, tlh = fit_text(title, W - 300, 230, sizes=range(54, 31, -2), weight=800)
        box_h = len(tlines) * tlh + 110
        _sticker(draw, (90, box_top, W - 110, box_top + box_h), WHITE, radius=34)
        draw.text((140, box_top + 30), "FROM", font=_mono(28), fill=INK_2)
        ty = box_top + 72
        for line in tlines:
            draw.text((140, ty), line, font=tfont, fill=INK)
            ty += tlh
    _pill(img, "keep swiping", _font(46, weight=900), center=(W - 280, H - 175), fill=SUN, angle=6)
    _counter(img, 1, total)
    return img


def render_end(title: str | None, total: int) -> Image.Image:
    img = Image.new("RGB", (W, H), INK)
    draw = ImageDraw.Draw(img)
    head = _font(118, weight=900, width=110)
    y = 360
    for line in ["Want the", "full story?"]:
        draw.text((90, y), line, font=head, fill=BG)
        y += 130
    sub = _font(52, weight=700)
    for i, line in enumerate(wrap("The whole episode is linked in the caption.", sub, W - 180)):
        draw.text((90, y + 40 + i * 64), line, font=sub, fill=(196, 184, 217))
    _pill(img, "save this post", _font(44, weight=900), center=(330, H - 420), fill=LIME, angle=-5)
    # liten signatur
    mark = (90, H - 150, 118, H - 108)
    draw.rounded_rectangle(mark, 8, fill=PINK, outline=BG, width=4)
    draw.rounded_rectangle((mark[0] + 6, mark[3] - 14, mark[2] - 6, mark[3] - 8), 3, fill=SUN)
    draw.text((134, H - 152), "made with snipt", font=_font(34, weight=800, width=110), fill=BG)
    _counter(img, total, total)
    return img


# ---------------------------------------------------------------- jobb


def pick_quotes(
    moments: list[Moment],
    indices: list[int],
    words: list[Word],
    extras: dict[int, ClipExtras] | None,
) -> list[tuple[int, str, float]]:
    """(klippindeks, sitat, kildetid) for hvert klipp som har et brukbart sitat."""
    out: list[tuple[int, str, float]] = []
    seen: set[str] = set()
    for i in indices:
        moment = moments[i - 1]
        ws = clip_words(words, moment)
        quote = (extras or {}).get(i, ClipExtras()).quote or fallback_quote(ws)
        if not quote or quote.lower() in seen:
            continue
        seen.add(quote.lower())
        first = quote.split()[0].strip(",.;:!?\"'").lower()
        at = next((w.start for w in ws if w.text.strip(",.;:!?\"'").lower() == first), moment.start)
        out.append((i, quote, at))
    return out


def render_cards(
    job_dir: Path,
    moments: list[Moment],
    indices: list[int],
    words: list[Word],
    extras: dict[int, ClipExtras] | None,
    *,
    title: str | None,
) -> list[Slide]:
    """Rendrer sitatkort og karusell til `cards/`. Idempotent via `cards/cards.json`."""
    out_dir = job_dir / "cards"
    manifest = out_dir / MANIFEST
    if manifest.is_file():
        return load_manifest(job_dir)
    quotes = pick_quotes(moments, indices, words, extras)
    if not quotes:
        return []
    out_dir.mkdir(parents=True, exist_ok=True)
    source = title.strip() if title and title.strip() else None
    total = len(quotes) + 2
    slides: list[tuple[Slide, Image.Image]] = [
        (Slide("cover", "cover.png"), render_cover(source, len(quotes), total))
    ]
    for n, (i, quote, at) in enumerate(quotes, start=2):
        img = render_quote(
            quote, tint=TINTS[(i - 1) % len(TINTS)], source=source, at=at, n=n, total=total
        )
        slides.append((Slide("quote", f"quote_{i:02d}.png", clip=i, quote=quote), img))
    slides.append((Slide("end", "end.png"), render_end(source, total)))

    for slide, img in slides:
        with atomic_path(out_dir / slide.file) as tmp:
            img.save(tmp, format="PNG", optimize=True)
    images = [img for _, img in slides]
    with atomic_path(out_dir / "carousel.pdf") as tmp:
        images[0].save(tmp, format="PDF", save_all=True, append_images=images[1:], resolution=150)
    with atomic_path(out_dir / "carousel.zip") as tmp, zipfile.ZipFile(tmp, "w") as zf:
        for n, (slide, _) in enumerate(slides, start=1):
            zf.write(out_dir / slide.file, f"snipt-{n:02d}-{slide.kind}.png")
    data = {"version": 1, "slides": [s.__dict__ for s, _ in slides]}
    atomic_write_text(manifest, json.dumps(data, ensure_ascii=False))
    log.info("quote cards rendered", extra={"cards": len(slides)})
    return [s for s, _ in slides]


def load_manifest(job_dir: Path) -> list[Slide]:
    path = job_dir / "cards" / MANIFEST
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [Slide(**s) for s in data.get("slides", [])]
    except (OSError, ValueError, TypeError):
        return []
