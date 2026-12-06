"""Beregning av 9:16 senterbeskjæring."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Crop:
    width: int
    height: int
    x: int
    y: int

    def filter(self) -> str:
        return f"crop={self.width}:{self.height}:{self.x}:{self.y}"


def _even(v: float) -> int:
    return max(2, int(v) // 2 * 2)


def center_crop(src_w: int, src_h: int, target_w: int, target_h: int) -> Crop:
    """Største utsnitt med målformatet, sentrert i kilden. Alle verdier er partall."""
    if src_w <= 0 or src_h <= 0:
        raise ValueError("kildestørrelse må være positiv")
    target = target_w / target_h
    if src_w / src_h > target:  # kilden er bredere: kutt sidene
        h = _even(src_h)
        w = _even(min(src_w, src_h * target))
    else:  # kilden er høyere: kutt topp/bunn
        w = _even(src_w)
        h = _even(min(src_h, src_w / target))
    x = _even((src_w - w) / 2) if src_w - w >= 2 else 0
    y = _even((src_h - h) / 2) if src_h - h >= 2 else 0
    return Crop(w, h, x, y)
