import itertools
import re

import pytest

from core.ffmpeg import escape_filter_value, subtitles_filter
from core.render.crop import center_crop
from core.subtitles.ass import (
    escape_text,
    format_time,
    generate_ass,
    group_words,
    wrap,
)
from core.subtitles.styles import STYLES, ass_color, get_style
from core.transcribe.base import Word


def ws(text, start=0.0, step=0.4, dur=0.3):
    out, t = [], start
    for tok in text.split():
        out.append(Word(tok, round(t, 3), round(t + dur, 3)))
        t += step
    return out


@pytest.mark.parametrize(
    "sec,expected",
    [
        (0, "0:00:00.00"),
        (1.234, "0:00:01.23"),
        (1.235, "0:00:01.24"),
        (61.5, "0:01:01.50"),
        (3723.456, "1:02:03.46"),
        (-1, "0:00:00.00"),
        (59.999, "0:01:00.00"),
    ],
)
def test_format_time(sec, expected):
    assert format_time(sec) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("{\\b1}hack", "(/b1)hack"),
        ("back\\Nslash", "back/Nslash"),
        ("multi\nline\ttab", "multi line tab"),
        ("vanlig tekst, æøå!", "vanlig tekst, æøå!"),
    ],
)
def test_escape_text(raw, expected):
    assert escape_text(raw) == expected


def test_ass_color():
    assert ass_color("#FFE600") == "&H0000E6FF"
    assert ass_color("#000000", 128) == "&H80000000"
    with pytest.raises(ValueError):
        ass_color("#FFF")


def test_get_style():
    assert get_style("bold").uppercase
    with pytest.raises(ValueError):
        get_style("comic")


def test_wrap_balances_and_respects_lines():
    tokens = ["this", "is", "a", "fairly", "long", "subtitle", "line", "here"]
    lines = wrap(tokens, 16, 2)
    assert len(lines) == 2
    texts = [" ".join(tokens[i] for i in line) for line in lines]
    assert all(len(t) <= 22 for t in texts)
    assert sum(len(line) for line in lines) == len(tokens)
    assert wrap(["kort"], 16, 2) == [[0]]
    assert wrap([], 16, 2) == []
    assert len(wrap(["x" * 40] * 5, 10, 2)) == 2


def test_group_words_breaks():
    words = ws("Hello there. This is a longer sentence that keeps going and going and going")
    words.append(Word("after", 30.0, 30.3))  # stor pause
    cues = group_words(words, max_chars=16, max_lines=2)
    assert [w.text for w in cues[0].words] == ["Hello", "there."]
    assert cues[-1].words[0].text == "after"
    for c in cues:
        assert len(" ".join(w.text for w in c.words)) <= 32
        assert c.end >= c.words[-1].end
    for a, b in itertools.pairwise(cues):
        assert a.end <= b.start + 1e-9  # ingen overlapp mellom cues


def _dialogues(ass):
    return [line for line in ass.splitlines() if line.startswith("Dialogue:")]


def _times(line):
    m = re.match(r"Dialogue: 0,(\d+):(\d\d):(\d\d)\.(\d\d),(\d+):(\d\d):(\d\d)\.(\d\d)", line)
    h1, m1, s1, c1, h2, m2, s2, c2 = map(int, m.groups())
    return (h1 * 3600 + m1 * 60 + s1 + c1 / 100, h2 * 3600 + m2 * 60 + s2 + c2 / 100)


def test_generate_ass_timing_relative_and_contiguous():
    words = ws(
        "before words here. Hook line starts now and it keeps going. More words after", start=10.0
    )
    ass = generate_ass(
        words, clip_start=11.2, clip_end=14.0, style=STYLES["bold"], width=1080, height=1920
    )
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
    assert "WrapStyle: 2" in ass
    lines = _dialogues(ass)
    assert lines
    times = [_times(line) for line in lines]
    assert times[0][0] >= 0
    assert all(e <= 2.8 + 1e-6 for _, e in times)  # aldri forbi klippets slutt
    assert all(e > s for s, e in times)
    # ordvis utheving: én hendelse per ord, sammenhengende innen en cue
    assert sum("\\c&H0000E6FF" in line for line in lines) == len(lines)
    assert any(s2 == e1 for (_, e1), (s2, _) in itertools.pairwise(times))
    assert "BEFORE" not in ass  # ord før klippstart utelates
    assert "HOOK" in ass  # uppercase-stil


def test_generate_ass_clean_style_one_event_per_cue_with_linebreak():
    words = ws("this is a sentence that is long enough to wrap onto two lines nicely.")
    ass = generate_ass(
        words, clip_start=0, clip_end=10, style=STYLES["clean"], width=1080, height=1920
    )
    lines = _dialogues(ass)
    assert all("\\c&H" not in line for line in lines)
    assert any("\\N" in line for line in lines)
    assert "Style: Default,DejaVu Sans,73," in ass  # 0.038 * 1920
    assert ",3," in ass.split("Style: Default")[1].split("\n")[0]  # BorderStyle 3


def test_generate_ass_escapes_and_karaoke():
    words = [Word("{\\fs200}evil", 0.0, 0.5), Word("text.", 0.5, 1.0)]
    ass = generate_ass(
        words, clip_start=0, clip_end=2, style=STYLES["karaoke"], width=720, height=1280
    )
    body = "".join(_dialogues(ass))
    assert "\\fs200" not in body
    assert "(/fs200)evil" in body
    assert "\\fscx112" in body


def test_generate_ass_skips_zero_length_words():
    words = [Word("a", 0.0, 0.0), Word("a", 0.0, 0.0), Word("b.", 0.0, 0.5)]
    ass = generate_ass(
        words, clip_start=0, clip_end=1, style=STYLES["bold"], width=1080, height=1920
    )
    for line in _dialogues(ass):
        s, e = _times(line)
        assert e > s


def test_escape_filter_value_space_and_apostrophe():
    path = "/tmp/my clips/Ola's video/sub:1.ass"
    escaped = escape_filter_value(path)
    # Nivå 1: ' -> \' og : -> \:   Nivå 2: \ -> \\ og ' -> \'
    assert escaped == "/tmp/my clips/Ola\\\\\\'s video/sub\\\\:1.ass"
    assert subtitles_filter(__import__("pathlib").Path(path)).startswith(
        "subtitles=filename=/tmp/my clips/Ola"
    )
    assert escape_filter_value("a[b],c;d") == "a\\[b\\]\\,c\\;d"


@pytest.mark.parametrize(
    "src,expected",
    [
        ((1920, 1080), (606, 1080, 656, 0)),
        ((1080, 1920), (1080, 1920, 0, 0)),
        ((720, 1280), (720, 1280, 0, 0)),
        ((1080, 1080), (606, 1080, 236, 0)),
        ((640, 360), (202, 360, 218, 0)),
        ((1080, 2400), (1080, 1920, 0, 240)),
        ((1281, 721), (404, 720, 438, 0)),
    ],
)
def test_center_crop(src, expected):
    c = center_crop(*src, 1080, 1920)
    assert (c.width, c.height, c.x, c.y) == expected
    assert c.width % 2 == 0 and c.height % 2 == 0
    assert c.x + c.width <= src[0] and c.y + c.height <= src[1]
    assert c.filter() == f"crop=w={c.width}:h={c.height}:x={c.x}:y={c.y}"


def test_center_crop_invalid():
    with pytest.raises(ValueError):
        center_crop(0, 100, 1080, 1920)


def test_cues_never_need_lines_longer_than_max_chars():
    from core.subtitles.ass import group_words, wrap

    text = "you need one sharp knife and the rest is practice every single day"
    ws = [Word(t, i * 0.3, i * 0.3 + 0.25) for i, t in enumerate(text.split())]
    for cue in group_words(ws, max_chars=16, max_lines=2, max_seconds=10):
        tokens = [w.text for w in cue.words]
        for line in wrap(tokens, 16, 2):
            assert len(" ".join(tokens[i] for i in line)) <= 16 or len(line) == 1
