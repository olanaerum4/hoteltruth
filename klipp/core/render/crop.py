"""Beregning av 9:16-beskjæring: senter, eller ansiktssentrert med faste kameraposisjoner."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Crop:
    width: int
    height: int
    x: int
    y: int
    # (utdatatid, x) – utsnittet står på x fra tidspunktet og til neste nøkkelbilde
    keyframes: tuple[tuple[float, int], ...] = ()

    def x_expr(self) -> str:
        if len(self.keyframes) < 2:
            return str(self.keyframes[0][1] if self.keyframes else self.x)
        expr = str(self.keyframes[-1][1])
        for (_, x), (t_next, _) in zip(
            reversed(self.keyframes[:-1]), reversed(self.keyframes[1:]), strict=True
        ):
            expr = f"if(lt(t,{t_next:.3f}),{x},{expr})"
        return expr

    def filter(self) -> str:
        x = self.x_expr()
        if "," in x:
            x = f"'{x}'"
        return f"crop=w={self.width}:h={self.height}:x={x}:y={self.y}"

    def with_keyframes(self, keyframes: Sequence[tuple[float, int]]) -> Crop:
        return replace(self, keyframes=tuple(keyframes))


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
