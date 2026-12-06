"""Redigeringer fra redigeringsvisningen: en «oppskrift» per klipp som rendringen følger.

Alt er lagret i kildetid (sekunder i originalvideoen), så oppskriften fortsatt
stemmer når brukeren flytter start og slutt. Ord identifiseres med starttiden sin.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Any, Literal

from core.llm.enrich import ClipExtras
from core.render.crop import Crop
from core.subtitles.styles import SubtitleStyle
from core.transcribe.base import Word

Position = Literal["top", "middle", "bottom"]
POSITIONS: tuple[str, ...] = ("top", "middle", "bottom")
SIZE_RANGE = (0.6, 1.6)
MAX_HOOK_CHARS = 80
# Hvor langt start og slutt kan flyttes utenfor det AI-en valgte (sekunder).
TRIM_PAD = 20.0
_T_TOL = 0.005  # toleranse når ord slås opp på starttid


def _key(t: float) -> str:
    return f"{t:.3f}"


@dataclass
class ClipEdits:
    start: float | None = None
    end: float | None = None
    # Rettet tekst per ord: starttid → ny tekst
    word_text: dict[str, str] = field(default_factory=dict)
    position: Position = "bottom"
    size: float = 1.0
    # Farger per ord; None = AI-ens valg. Tom streng i ordboken = ingen farge.
    colors: dict[str, str] | None = None
    # Emojier; None = AI-ens valg.
    emojis: list[tuple[float, str]] | None = None
    broll: bool = True
    # Manuelt utsnitt: midten av 9:16-rammen som andel av kildebredden (0–1). None = auto.
    crop_x: float | None = None
    hook_title: str = ""

    def to_json(self) -> str:
        data: dict[str, Any] = {
            "start": self.start,
            "end": self.end,
            "word_text": self.word_text,
            "position": self.position,
            "size": self.size,
            "colors": self.colors,
            "emojis": [[t, e] for t, e in self.emojis] if self.emojis is not None else None,
            "broll": self.broll,
            "crop_x": self.crop_x,
            "hook_title": self.hook_title,
        }
        return json.dumps(data, ensure_ascii=False)

    @classmethod
    def from_json(cls, raw: str | None) -> ClipEdits | None:
        if not raw:
            return None
        try:
            d = json.loads(raw)
            emojis = d.get("emojis")
            return cls(
                start=_opt_float(d.get("start")),
                end=_opt_float(d.get("end")),
                word_text={str(k): str(v) for k, v in (d.get("word_text") or {}).items()},
                position=d.get("position") if d.get("position") in POSITIONS else "bottom",
                size=_clamp(float(d.get("size") or 1.0), *SIZE_RANGE),
                colors=(
                    {str(k): str(v) for k, v in d["colors"].items()}
                    if isinstance(d.get("colors"), dict)
                    else None
                ),
                emojis=[(float(t), str(e)) for t, e in emojis] if emojis is not None else None,
                broll=bool(d.get("broll", True)),
                crop_x=_opt_float(d.get("crop_x")),
                hook_title=str(d.get("hook_title") or "")[:MAX_HOOK_CHARS],
            )
        except (ValueError, TypeError, KeyError, AttributeError):
            return None


def _opt_float(v: Any) -> float | None:
    return None if v is None else float(v)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def apply_word_text(words: list[Word], edits: ClipEdits | None) -> list[Word]:
    """Bytter ut teksten i ord brukeren har rettet."""
    if edits is None or not edits.word_text:
        return words
    out = []
    for w in words:
        new = edits.word_text.get(_key(w.start))
        out.append(Word(new, w.start, w.end, w.probability) if new is not None else w)
    return out


def apply_extras(extras: ClipExtras | None, edits: ClipEdits | None) -> ClipExtras | None:
    """AI-ens farger, emojier og B-roll, med brukerens endringer på toppen."""
    if edits is None:
        return extras
    base = extras or ClipExtras()
    highlights = base.highlights
    if edits.colors is not None:
        highlights = {float(k): v for k, v in edits.colors.items() if v}
    return ClipExtras(
        highlights=highlights,
        emojis=list(edits.emojis) if edits.emojis is not None else list(base.emojis),
        broll=list(base.broll) if edits.broll else [],
    )


def style_with_edits(style: SubtitleStyle, edits: ClipEdits | None) -> SubtitleStyle:
    """Plassering og størrelse på undertekstene."""
    if edits is None:
        return style
    size = _clamp(edits.size, *SIZE_RANGE)
    s = replace(style, font_size=style.font_size * size)
    if edits.position == "top":
        return replace(s, alignment=8, margin_v=0.16 if edits.hook_title else 0.10)
    if edits.position == "middle":
        return replace(s, alignment=5, margin_v=0.0)
    return s


def manual_crop(base: Crop, src_w: int, crop_x: float) -> Crop:
    """Utsnitt med fast midtpunkt (andel av kildebredden), innenfor bildet."""
    center = _clamp(crop_x, 0.0, 1.0) * src_w
    x = int(_clamp(center - base.width / 2, 0, max(0, src_w - base.width))) // 2 * 2
    return Crop(base.width, base.height, x, base.y)


def trim_bounds(edits: ClipEdits | None, start: float, end: float) -> tuple[float, float]:
    """Start og slutt for klippet etter brukerens trimming."""
    if edits is None:
        return start, end
    return (
        edits.start if edits.start is not None else start,
        edits.end if edits.end is not None else end,
    )


def word_key(t: float) -> str:
    return _key(t)


def find_word(words: list[Word], t: float) -> Word | None:
    for w in words:
        if abs(w.start - t) <= _T_TOL:
            return w
    return None
