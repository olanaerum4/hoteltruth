"""Undertekststiler. Størrelser er relative til videohøyden, så de skalerer med oppløsningen."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


def ass_color(rgb: str, alpha: int = 0) -> str:
    """'#RRGGBB' + alfa (0 = ugjennomsiktig, 255 = gjennomsiktig) -> '&HAABBGGRR'."""
    rgb = rgb.lstrip("#")
    if len(rgb) != 6:
        raise ValueError(f"ugyldig farge: {rgb!r}")
    r, g, b = rgb[0:2], rgb[2:4], rgb[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


@dataclass(frozen=True)
class SubtitleStyle:
    name: str
    font_size: float  # andel av videohøyden
    primary: str
    outline_color: str
    back_color: str
    back_alpha: int
    outline: float  # andel av videohøyden
    shadow: float
    bold: bool
    uppercase: bool
    margin_v: float  # andel av videohøyden fra bunnen
    max_chars_per_line: int
    max_lines: int
    highlight: Literal["none", "color", "pop"]
    highlight_color: str = "#FFE600"
    border_style: int = 1  # 1 = kontur + skygge, 3 = boks bak teksten
    alignment: int = 2  # ASS numpad: 2 = nede i midten, 5 = midten, 8 = oppe i midten

    def px(self, fraction: float, height: int) -> int:
        return max(1, round(fraction * height))


STYLES: dict[str, SubtitleStyle] = {
    "bold": SubtitleStyle(
        name="bold",
        font_size=0.052,
        primary="#FFFFFF",
        outline_color="#000000",
        back_color="#000000",
        back_alpha=128,
        outline=0.0045,
        shadow=0.0015,
        bold=True,
        uppercase=True,
        margin_v=0.26,
        max_chars_per_line=16,
        max_lines=2,
        highlight="color",
        highlight_color="#FFE600",
    ),
    "clean": SubtitleStyle(
        name="clean",
        font_size=0.038,
        primary="#FFFFFF",
        outline_color="#000000",
        back_color="#000000",
        back_alpha=96,
        outline=0.006,
        shadow=0.0,
        bold=False,
        uppercase=False,
        margin_v=0.14,
        max_chars_per_line=24,
        max_lines=2,
        highlight="none",
        border_style=3,
    ),
    "karaoke": SubtitleStyle(
        name="karaoke",
        font_size=0.048,
        primary="#FFFFFF",
        outline_color="#101010",
        back_color="#000000",
        back_alpha=160,
        outline=0.004,
        shadow=0.002,
        bold=True,
        uppercase=False,
        margin_v=0.30,
        max_chars_per_line=18,
        max_lines=2,
        highlight="pop",
        highlight_color="#3DFF8B",
    ),
}


def get_style(name: str) -> SubtitleStyle:
    try:
        return STYLES[name]
    except KeyError as exc:
        raise ValueError(f"ukjent undertekststil: {name}") from exc
