"""Generering av ASS-undertekster med ordvis utheving."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from core.llm.chunking import ends_sentence
from core.subtitles.styles import SubtitleStyle, ass_color
from core.transcribe.base import Word


def format_time(seconds: float) -> str:
    """Sekunder -> ASS-tid `H:MM:SS.cc` (hundredeler)."""
    cs_total = max(0, round(seconds * 100))
    h, rem = divmod(cs_total, 360_000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def escape_text(text: str) -> str:
    """Gjør transkribert tekst trygg i en Dialogue-linje.

    `{` og `}` starter/avslutter override-blokker og `\\` starter kommandoer som `\\N`,
    så de byttes med synlige, ufarlige tegn. Linjeskift og tabulatorer blir mellomrom.
    """
    out = text.replace("\\", "/").replace("{", "(").replace("}", ")")
    return " ".join(out.split())


@dataclass(frozen=True)
class Cue:
    words: tuple[Word, ...]
    start: float
    end: float
    # Fast farge per ord (nøkkelord fra AI-redaktøren), justert etter `words`
    colors: tuple[str | None, ...] = ()


def group_words(
    words: list[Word],
    *,
    max_chars: int,
    max_lines: int,
    max_gap: float = 0.8,
    max_seconds: float = 3.5,
) -> list[Cue]:
    """Grupperer ord i korte undertekstbiter som passer på `max_lines` linjer."""
    budget = max_chars * max_lines
    cues: list[list[Word]] = []
    cur: list[Word] = []
    for w in words:
        if cur:
            length = len(" ".join(x.text for x in cur)) + 1 + len(w.text)
            if (
                length > budget
                or not _fits([x.text for x in cur] + [w.text], max_chars, max_lines)
                or w.start - cur[-1].end > max_gap
                or w.end - cur[0].start > max_seconds
                or ends_sentence(cur[-1])
            ):
                cues.append(cur)
                cur = []
        cur.append(w)
    if cur:
        cues.append(cur)
    out: list[Cue] = []
    for i, ws in enumerate(cues):
        next_start = cues[i + 1][0].start if i + 1 < len(cues) else None
        hold = 0.35 if next_start is None else min(0.35, max(0.0, next_start - ws[-1].end))
        out.append(Cue(tuple(ws), ws[0].start, ws[-1].end + hold))
    return out


def _fits(tokens: list[str], max_chars: int, max_lines: int) -> bool:
    """Kan ordene brytes på `max_lines` linjer uten at noen linje blir for lang?"""
    for line in wrap(tokens, max_chars, max_lines):
        if sum(len(tokens[i]) for i in line) + len(line) - 1 > max_chars and len(line) > 1:
            return False
    return True


def wrap(tokens: list[str], max_chars: int, max_lines: int) -> list[list[int]]:
    """Fordeler tokens på så få linjer som mulig (maks `max_lines`) og balanserer linjelengdene.

    Velger antall linjer slik at ingen linje er lengre enn `max_chars` når det går, og
    minimerer deretter den lengste linjen (dynamisk programmering over bruddpunkter).
    """
    n = len(tokens)
    if n == 0:
        return []

    def span(i: int, j: int) -> int:  # lengden av tokens[i:j] med mellomrom
        return sum(len(t) for t in tokens[i:j]) + (j - i - 1)

    best: list[list[int]] = [list(range(n))]
    for lines in range(1, min(max_lines, n) + 1):
        # cost[k][j]: minste mulige lengste linje når tokens[:j] fordeles på k linjer
        inf = float("inf")
        cost = [[inf] * (n + 1) for _ in range(lines + 1)]
        back = [[0] * (n + 1) for _ in range(lines + 1)]
        cost[0][0] = 0
        for k in range(1, lines + 1):
            for j in range(k, n + 1):
                for i in range(k - 1, j):
                    c = max(cost[k - 1][i], span(i, j))
                    if c < cost[k][j]:
                        cost[k][j], back[k][j] = c, i
        breaks: list[list[int]] = []
        j = n
        for k in range(lines, 0, -1):
            i = back[k][j]
            breaks.insert(0, list(range(i, j)))
            j = i
        best = breaks
        if cost[lines][n] <= max_chars:
            break
    return best


def _cue_text(cue: Cue, style: SubtitleStyle, active: int | None) -> str:
    tokens = [escape_text(w.text) for w in cue.words]
    if style.uppercase:
        tokens = [t.upper() for t in tokens]
    rendered: list[str] = []
    hl = ass_color(style.highlight_color)
    for i, tok in enumerate(tokens):
        fixed = cue.colors[i] if i < len(cue.colors) else None
        if active == i and style.highlight == "color":
            rendered.append(f"{{\\c{ass_color(fixed) if fixed else hl}}}{tok}{{\\r}}")
        elif active == i and style.highlight == "pop":
            color = ass_color(fixed) if fixed else hl
            rendered.append(f"{{\\c{color}\\fscx112\\fscy112}}{tok}{{\\r}}")
        elif fixed:
            rendered.append(f"{{\\c{ass_color(fixed)}}}{tok}{{\\r}}")
        else:
            rendered.append(tok)
    lines = wrap(tokens, style.max_chars_per_line, style.max_lines)
    return "\\N".join(" ".join(rendered[i] for i in line) for line in lines)


HOOK_SECONDS = 3.5


def _hook_style_line(width: int, height: int, font: str) -> str:
    """Stil for krok-tittelen: stor, fet tekst i en mørk boks øverst."""
    margin_h = round(width * 0.08)
    fields = [
        "Hook",
        font.replace(",", " "),
        str(round(height * 0.042)),
        ass_color("#FFFFFF"),
        ass_color("#FFFFFF"),
        ass_color("#111111"),
        ass_color("#111111", 40),
        "-1",
        "0",
        "0",
        "0",
        "100",
        "100",
        "0",
        "0",
        "3",
        str(round(height * 0.012)),
        "0",
        "8",
        str(margin_h),
        str(margin_h),
        str(round(height * 0.06)),
        "1",
    ]
    return f"Style: {','.join(fields)}\n"


WATERMARK_TEXT = "snipt"
WATERMARK_PINK = "#FF5CA8"


def _mark_style_line(width: int, height: int, font: str) -> str:
    """Stil for vannmerket: liten, halvgjennomsiktig hvit tekst med mørk kant."""
    fields = [
        "Mark",
        font.replace(",", " "),
        str(round(height * 0.024)),
        ass_color("#FFFFFF", 30),
        ass_color("#FFFFFF", 30),
        ass_color("#1D1534", 40),
        ass_color("#000000", 100),
        "-1",
        "0",
        "0",
        "0",
        "100",
        "100",
        "0",
        "0",
        "1",
        str(max(1, round(height * 0.0018))),
        "0",
        "9",
        "0",
        "0",
        "0",
        "1",
    ]
    return "Style: " + ",".join(fields) + "\n"


def watermark_dialogue(duration: float, width: int, height: int) -> str:
    """«▮ snipt» øverst til høyre gjennom hele klippet, med merkevarens rosa kutt foran."""
    x, y = round(width * 0.955), round(height * 0.035)
    w, h = max(2, round(height * 0.007)), round(height * 0.018)
    pink = ass_color(WATERMARK_PINK, 30)[2:]  # &HAABBGGRR -> AABBGGRR
    drawing = f"{{\\1c&H{pink[2:]}&\\1a&H{pink[:2]}&\\p1}}m 0 0 l {w} 0 {w} {h} 0 {h}{{\\p0}}"
    text = f"{{\\1c&HFFFFFF&}} {WATERMARK_TEXT}"
    return (
        f"Dialogue: 2,{format_time(0)},{format_time(duration)},Mark,,0,0,0,,"
        f"{{\\pos({x},{y})}}{drawing}{text}\n"
    )


def build_header(
    style: SubtitleStyle,
    width: int,
    height: int,
    font: str,
    *,
    hook: bool = False,
    mark: bool = False,
) -> str:
    size = style.px(style.font_size, height)
    outline = style.px(style.outline, height) if style.outline else 0
    shadow = style.px(style.shadow, height) if style.shadow else 0
    margin_h = round(width * 0.07)
    margin_v = style.px(style.margin_v, height)
    fields = [
        "Default",
        font.replace(",", " "),
        str(size),
        ass_color(style.primary),
        ass_color(style.highlight_color),
        ass_color(style.outline_color),
        ass_color(style.back_color, style.back_alpha),
        "-1" if style.bold else "0",
        "0",
        "0",
        "0",
        "100",
        "100",
        "0",
        "0",
        str(style.border_style),
        str(outline),
        str(shadow),
        str(style.alignment),
        str(margin_h),
        str(margin_h),
        str(margin_v),
        "1",
    ]
    return (
        "[Script Info]\n"
        "; Generert av klipp\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n"
        "YCbCr Matrix: TV.709\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: {','.join(fields)}\n"
        + (_hook_style_line(width, height, font) if hook else "")
        + (_mark_style_line(width, height, font) if mark else "")
        + "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )


def _dialogue(start: float, end: float, text: str) -> str:
    return f"Dialogue: 0,{format_time(start)},{format_time(end)},Default,,0,0,0,,{text}\n"


def generate_ass(
    words: list[Word],
    *,
    clip_start: float,
    clip_end: float,
    style: SubtitleStyle,
    width: int,
    height: int,
    font: str = "DejaVu Sans",
    colors: Sequence[str | None] | None = None,
    hook_title: str = "",
    watermark: bool = False,
) -> str:
    """Lager en komplett ASS-fil for ett klipp. Tider er relative til klippets start.

    `colors` (valgfri, samme lengde som `words`) gir enkeltord en fast farge, for
    eksempel nøkkelord som AI-redaktøren har valgt ut. `hook_title` vises øverst
    de første sekundene.
    """
    duration = clip_end - clip_start
    inside: list[Word] = []
    color_of: dict[int, str] = {}
    for i, w in enumerate(words):
        if not (w.end > clip_start and w.start < clip_end and w.text.strip()):
            continue
        nw = Word(
            w.text, max(0.0, w.start - clip_start), min(duration, w.end - clip_start), w.probability
        )
        if colors is not None and i < len(colors) and colors[i]:
            color_of[id(nw)] = str(colors[i])
        inside.append(nw)
    cues = [
        Cue(c.words, c.start, c.end, tuple(color_of.get(id(w)) for w in c.words))
        for c in group_words(inside, max_chars=style.max_chars_per_line, max_lines=style.max_lines)
    ]
    hook = escape_text(hook_title)
    out = [build_header(style, width, height, font, hook=bool(hook), mark=watermark)]
    if watermark:
        out.append(watermark_dialogue(duration, width, height))
    if hook:
        end = min(HOOK_SECONDS, duration)
        tokens = hook.split()
        hook = "\\N".join(" ".join(tokens[i] for i in line) for line in wrap(tokens, 22, 3))
        out.append(
            f"Dialogue: 1,{format_time(0)},{format_time(end)},Hook,,0,0,0,,"
            f"{{\\fad(150,250)}}{hook}\n"
        )
    for cue in cues:
        cue_end = min(cue.end, duration)
        if style.highlight == "none":
            out.append(_dialogue(cue.start, cue_end, _cue_text(cue, style, None)))
            continue
        for i, w in enumerate(cue.words):
            start = cue.start if i == 0 else w.start
            end = cue.words[i + 1].start if i + 1 < len(cue.words) else cue_end
            if round(end * 100) <= round(start * 100):
                continue
            out.append(_dialogue(start, end, _cue_text(cue, style, i)))
    return "".join(out)
