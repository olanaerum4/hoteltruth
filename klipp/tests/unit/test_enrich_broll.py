"""Berikelse (farger, emojier, B-roll-forslag), emoji-bilder og B-roll-nedlasting."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from core import broll
from core.config import Settings
from core.errors import LLMError
from core.llm.budget import LLMBudget
from core.llm.client import FakeLLMClient, ScriptedLLMClient
from core.llm.enrich import (
    PALETTE,
    BRoll,
    ClipExtras,
    _is_emoji,
    dump_extras,
    enrich_clips,
    load_extras,
    render_clip_words,
    validate_extras,
)
from core.llm.validate import Moment
from core.subtitles.ass import generate_ass
from core.subtitles.emoji import emoji_filename, render_emoji
from core.subtitles.styles import get_style
from core.transcribe.base import Word


def _words(n=60, start=100.0, step=0.5):
    return [Word(f"w{i}", start + i * step, start + i * step + 0.4) for i in range(n)]


def _clips():
    ws = _words()
    m = Moment(100.0, 130.0, "t", "h", 80, "r")
    return {1: (m, ws)}, m, ws


# ------------------------------------------------------------------ prompt og validering


def test_render_clip_words_has_indices_and_times():
    text = render_clip_words(2, _words(25), 100.0)
    assert text.startswith("Clip 2 (12 s):\n[0]w0 [1]w1")
    assert "[10@5.0]w10" in text and "[20@10.0]w20" in text


def test_validate_extras_filters_bad_items():
    clips, _m, ws = _clips()
    raw = {
        "clips": [
            {
                "clip": 1,
                "highlights": [
                    {"word": 5, "color": "green"},
                    {"word": 6, "color": "red"},  # nabo → hoppes over
                    {"word": 20, "color": "purple"},  # ukjent farge
                    {"word": 999, "color": "yellow"},
                    {"word": 30, "color": "yellow"},
                    "rubbish",
                ],
                "emojis": [
                    {"word": 1, "emoji": "🔥"},  # i de første 2 s
                    {"word": 10, "emoji": "💰"},
                    {"word": 12, "emoji": "😂"},  # for nær forrige
                    {"word": 30, "emoji": "abc"},  # ikke emoji
                    {"word": 40, "emoji": "🤯"},
                ],
                "broll": [
                    {"start_word": 2, "end_word": 8, "query": "too early"},
                    {"start_word": 20, "end_word": 40, "query": "  city   skyline night "},
                    {"start_word": 22, "end_word": 30, "query": "overlapping"},
                    {"start_word": 50, "end_word": 59, "query": "too late"},
                    {"start_word": 9, "end_word": 3, "query": "backwards"},
                ],
            },
            {"clip": 7, "highlights": [{"word": 1, "color": "yellow"}]},
            "nope",
        ]
    }
    ex = validate_extras(raw, clips, max_broll=2)[1]
    assert ex.highlights == {ws[5].start: PALETTE["green"], ws[30].start: PALETTE["yellow"]}
    assert ex.emojis == [(ws[10].start, "💰"), (ws[40].start, "🤯")]
    assert len(ex.broll) == 1
    b = ex.broll[0]
    assert b.query == "city skyline night" and b.start == ws[20].start
    assert b.end - b.start <= 4.0


def test_validate_extras_garbage_gives_empty():
    clips, *_ = _clips()
    assert validate_extras("nope", clips, max_broll=2)[1] == ClipExtras()
    assert validate_extras({"clips": "x"}, clips, max_broll=2)[1] == ClipExtras()


def test_is_emoji():
    assert _is_emoji("🔥") and _is_emoji("❤️") and _is_emoji("👍🏽")
    assert not _is_emoji("") and not _is_emoji("ok") and not _is_emoji("🔥🔥🔥🔥🔥🔥🔥🔥🔥")


def test_extras_roundtrip():
    ex = ClipExtras({1.5: "#FFE600"}, [(3.0, "🔥")], [BRoll(5.0, 8.0, "city", "broll/x.mp4")])
    data = json.loads(json.dumps(dump_extras({2: ex})))
    assert load_extras(data) == {2: ex}


def test_enrich_clips_with_fake_client():
    ws = _words(80)
    moments = [Moment(100.0, 130.0, "a", "h", 80, "r"), Moment(131.0, 139.0, "b", "h", 70, "r")]
    budget = LLMBudget(5, 10**6)
    extras = enrich_clips(moments, ws, FakeLLMClient(), budget, max_broll=2)
    assert budget.calls == 1
    assert extras[1].highlights and extras[1].emojis and extras[1].broll
    assert extras[1].broll[0].query == "city skyline"
    assert enrich_clips([], ws, FakeLLMClient(), budget) == {}


def test_enrich_clips_invalid_json_raises():
    moments = [Moment(100.0, 130.0, "a", "h", 80, "r")]
    with pytest.raises(LLMError, match="ugyldig JSON"):
        enrich_clips(moments, _words(), ScriptedLLMClient(["nope"]), LLMBudget(5, 10**6))


# ------------------------------------------------------------------ undertekstfarger


def test_generate_ass_with_keyword_colors():
    ws = [Word("make", 0.0, 0.3), Word("money", 0.3, 0.7), Word("fast", 0.7, 1.0)]
    ass = generate_ass(
        ws,
        clip_start=0,
        clip_end=2,
        style=get_style("clean"),
        width=1080,
        height=1920,
        colors=[None, "#3DFF6E", None],
    )
    assert "make {\\c&H006EFF3D}money{\\r} fast" in ass
    karaoke = generate_ass(
        ws,
        clip_start=0,
        clip_end=2,
        style=get_style("bold"),
        width=1080,
        height=1920,
        colors=[None, "#FF4D4D", None],
    )
    assert "{\\c&H004D4DFF}MONEY{\\r}" in karaoke


# ------------------------------------------------------------------ emoji-bilder


def test_emoji_filename():
    assert emoji_filename("🔥") == "1f525.png"
    assert emoji_filename("❤️") == "2764.png"


def test_render_emoji(tmp_path):
    font = Settings(_env_file=None).emoji_font_path
    if not font.is_file():
        pytest.skip("Noto Color Emoji er ikke installert")
    p = render_emoji("🔥", tmp_path, font)
    assert p is not None and p.stat().st_size > 1000
    assert render_emoji("🔥", tmp_path, font) == p  # cache
    assert render_emoji("🔥", tmp_path / "x", tmp_path / "missing.ttf") is None


# ------------------------------------------------------------------ B-roll


PEXELS = {
    "videos": [
        {
            "duration": 12,
            "video_files": [
                {
                    "file_type": "video/mp4",
                    "link": "https://videos.pexels.com/a-land.mp4",
                    "width": 1920,
                    "height": 1080,
                },
                {
                    "file_type": "video/mp4",
                    "link": "https://videos.pexels.com/a-port.mp4",
                    "width": 1080,
                    "height": 1920,
                },
                {
                    "file_type": "video/webm",
                    "link": "https://videos.pexels.com/a.webm",
                    "width": 1080,
                    "height": 1920,
                },
            ],
        },
        {
            "duration": 1,
            "video_files": [
                {
                    "file_type": "video/mp4",
                    "link": "https://videos.pexels.com/short.mp4",
                    "width": 1080,
                    "height": 1920,
                }
            ],
        },
    ]
}
PIXABAY = {
    "hits": [
        {
            "duration": 9,
            "videos": {
                "large": {"url": "https://cdn.pixabay.com/v/l.mp4", "width": 1920, "height": 1080},
                "tiny": {"url": "", "height": 0},
            },
        }
    ]
}


def _client(video_bytes: bytes, seen: list[str]) -> httpx.Client:
    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        if req.url.host == "api.pexels.com":
            assert req.headers["Authorization"] == "px-key"
            return httpx.Response(200, json=PEXELS)
        if req.url.path == "/api/videos/":
            assert req.url.params["key"] == "pb-key"
            return httpx.Response(200, json=PIXABAY)
        return httpx.Response(200, content=video_bytes)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_provider_selection():
    assert broll.get_provider(Settings(_env_file=None)) is None
    s = Settings(_env_file=None, pexels_api_key="a", pixabay_api_key="b")
    assert isinstance(broll.get_provider(s), broll.PexelsProvider)
    s2 = s.model_copy(update={"broll_provider": "pixabay"})
    assert isinstance(broll.get_provider(s2), broll.PixabayProvider)
    assert broll.get_provider(s.model_copy(update={"broll_provider": "none"})) is None
    assert broll.get_provider(Settings(_env_file=None, broll_provider="pexels")) is None


def test_pexels_and_pixabay_search():
    seen: list[str] = []
    c = _client(b"", seen)
    px = broll.PexelsProvider("px-key", client=c).search("city")
    assert [v.url for v in px] == [
        "https://videos.pexels.com/a-land.mp4",
        "https://videos.pexels.com/a-port.mp4",
        "https://videos.pexels.com/short.mp4",
    ]
    pb = broll.PixabayProvider("pb-key", client=c).search("city")
    assert [v.url for v in pb] == ["https://cdn.pixabay.com/v/l.mp4"]


def test_download_rejects_foreign_hosts(tmp_path):
    with pytest.raises(ValueError, match="ikke tillatt"):
        broll.download("http://169.254.169.254/x.mp4", tmp_path / "x.mp4", httpx.Client())
    with pytest.raises(ValueError):
        broll.download("https://evil.example/x.mp4", tmp_path / "x.mp4", httpx.Client())


def test_fetch_broll_downloads_best_portrait(tmp_path, sample_video, monkeypatch):
    seen: list[str] = []
    data = Path(sample_video).read_bytes()
    c = _client(data, seen)
    ex = {1: ClipExtras(broll=[BRoll(10.0, 13.0, "city"), BRoll(20.0, 22.0, "city")])}
    stats = broll.fetch_broll(ex, tmp_path, broll.PexelsProvider("px-key", client=c), client=c)
    assert stats == {"found": 2, "missing": 0, "provider": "pexels"}
    assert ex[1].broll[0].file == "broll/clip_01_0.mp4"
    assert (tmp_path / "broll" / "clip_01_0.mp4").stat().st_size == len(data)
    # Portrett valgt først; ikke samme video to ganger; den korte (1 s) er for kort for 3 s-forslaget
    downloads = [u for u in seen if "pexels.com/" in u and "api." not in u]
    assert downloads[0] == "https://videos.pexels.com/a-port.mp4"
    assert len(set(downloads)) == 2

    # Andre gang: ingenting lastes ned på nytt
    seen.clear()
    broll.fetch_broll(ex, tmp_path, broll.PexelsProvider("px-key", client=c), client=c)
    assert seen == []


def test_fetch_broll_handles_errors(tmp_path):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.pexels.com":
            return httpx.Response(200, json=PEXELS)
        return httpx.Response(200, content=b"not a video")

    c = httpx.Client(transport=httpx.MockTransport(handler))
    ex = {1: ClipExtras(broll=[BRoll(10.0, 13.0, "city")])}
    stats = broll.fetch_broll(ex, tmp_path, broll.PexelsProvider("k", client=c), client=c)
    assert stats["missing"] == 1 and ex[1].broll[0].file is None

    def nothing(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"videos": []})

    c2 = httpx.Client(transport=httpx.MockTransport(nothing))
    stats = broll.fetch_broll(ex, tmp_path, broll.PexelsProvider("k", client=c2), client=c2)
    assert stats["missing"] == 1
