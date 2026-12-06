"""Sitatkort: valg av sitat i berikelsen, rendering av kort og karusell, og API-et."""

import json
import zipfile

import pytest
from PIL import Image

from core.llm.budget import LLMBudget
from core.llm.client import FakeLLMClient
from core.llm.enrich import (
    ClipExtras,
    dump_extras,
    enrich_clips,
    load_extras,
    tidy_quote,
    validate_extras,
)
from core.llm.validate import Moment
from core.render.cards import (
    H,
    W,
    _font,
    fallback_quote,
    load_manifest,
    pick_quotes,
    render_cards,
    wrap,
)
from core.security import SERVABLE_KEY
from core.storage import LocalStorage
from core.transcribe.base import Word
from db import repo
from db.models import JobStatus
from db.session import session_scope

TEXT = (
    "So um the launch is honestly the easy part. Nobody tells you that the real work "
    "starts the day after, when nobody is watching anymore. My first startup went bust "
    "in six weeks because we never talked to a single customer. Taste as you go, not "
    "at the end, that is the whole secret to cooking and to building products."
)


def _words(text=TEXT, step=0.4):
    return [Word(w, i * step, i * step + 0.3) for i, w in enumerate(text.split())]


def _moments():
    return [Moment(0.0, 9.0, "a", "h", 92, "r"), Moment(9.0, 19.0, "b", "h", 87, "r")]


# ------------------------------------------------------------------ sitatvalg


def test_tidy_quote_strips_filler_and_punctuates():
    assert tidy_quote(["so,", "um", "the", "launch", "is", "the", "easy", "part"]) == (
        "The launch is the easy part."
    )
    assert (
        tidy_quote(["Why", "would", "you", "ever", "do", "that?"]) == "Why would you ever do that?"
    )
    assert tidy_quote(["um", "yes", "ok"]) is None
    assert tidy_quote(["word"] * 80) is None  # for langt for et kort


def test_validate_extras_reads_quote_span():
    ws = _words()
    m = Moment(0.0, 60.0, "a", "h", 90, "r")
    clips = {1: (m, ws)}
    raw = {
        "clips": [
            {
                "clip": 1,
                "highlights": [],
                "emojis": [],
                "broll": [],
                "quote": {"start_word": 9, "end_word": 24},
            }
        ]
    }
    quote = validate_extras(raw, clips, max_broll=0)[1].quote
    assert (
        quote
        == "Nobody tells you that the real work starts the day after, when nobody is watching anymore."
    )


@pytest.mark.parametrize(
    "span",
    [
        {"start_word": 5, "end_word": 2},
        {"start_word": 0, "end_word": 999},
        {"start_word": 0, "end_word": 45},
        {"start_word": "0", "end_word": 3},
        None,
    ],
)
def test_validate_extras_ignores_bad_quote(span):
    ws = _words()
    clips = {1: (Moment(0.0, 60.0, "a", "h", 90, "r"), ws)}
    raw = {"clips": [{"clip": 1, "highlights": [], "emojis": [], "broll": [], "quote": span}]}
    assert validate_extras(raw, clips, max_broll=0)[1].quote is None


def test_enrich_with_fake_client_picks_quote():
    extras = enrich_clips(_moments(), _words(), FakeLLMClient(), LLMBudget(5, 10**6), max_broll=0)
    assert all(e.quote for e in extras.values())


def test_extras_roundtrip_keeps_quote():
    data = json.loads(json.dumps(dump_extras({1: ClipExtras(quote="Hello there, world.")})))
    assert load_extras(data)[1].quote == "Hello there, world."
    assert load_extras({"1": {}})[1].quote is None  # eldre enrich.json uten sitat


def test_fallback_quote_is_first_sentence():
    assert fallback_quote(_words()) == "The launch is honestly the easy part."


def test_pick_quotes_falls_back_and_dedupes():
    ws = _words()
    ex = {
        1: ClipExtras(quote="Same line here, five words."),
        2: ClipExtras(quote="same line here, five words."),
    }
    picked = pick_quotes(_moments(), [1, 2], ws, ex)
    assert [i for i, _, _ in picked] == [1]
    picked = pick_quotes(_moments(), [1, 2], ws, None)
    assert picked[0][1] == "The launch is honestly the easy part."
    assert picked[0][2] == pytest.approx(ws[2].start)  # tidspunktet der sitatet starter


# ------------------------------------------------------------------ rendering


def test_wrap_respects_width():
    font = _font(60)
    lines = wrap(TEXT, font, 700)
    assert len(lines) > 3 and all(font.getlength(x) <= 700 for x in lines)


def test_render_cards_writes_carousel(tmp_path):
    slides = render_cards(tmp_path, _moments(), [1, 2], _words(), None, title="Episode 112")
    assert [s.kind for s in slides] == ["cover", "quote", "quote", "end"]
    cards = tmp_path / "cards"
    for s in slides:
        with Image.open(cards / s.file) as img:
            assert img.size == (W, H)
    assert (cards / "carousel.pdf").read_bytes().count(b"/Type /Page\n") + (
        cards / "carousel.pdf"
    ).read_bytes().count(b"/Type /Page ") >= 1
    with zipfile.ZipFile(cards / "carousel.zip") as zf:
        assert zf.namelist() == [
            "snipt-01-cover.png",
            "snipt-02-quote.png",
            "snipt-03-quote.png",
            "snipt-04-end.png",
        ]
    assert load_manifest(tmp_path) == slides
    # idempotent: andre kjøring gjenbruker manifestet
    (cards / "cover.png").write_bytes(b"x")
    assert render_cards(tmp_path, _moments(), [1, 2], _words(), None, title="x") == slides
    assert (cards / "cover.png").read_bytes() == b"x"


def test_render_cards_without_title_and_non_latin(tmp_path):
    ws = _words("Привет всем, это самый важный урок который я когда либо получал в жизни.")
    m = [Moment(0.0, 10.0, "a", "h", 80, "r")]
    slides = render_cards(tmp_path, m, [1], ws, None, title=None)
    assert [s.kind for s in slides] == ["cover", "quote", "end"]


def test_render_cards_nothing_to_quote(tmp_path):
    assert render_cards(tmp_path, _moments(), [1], [Word("hi", 0, 0.2)], None, title=None) == []
    assert not (tmp_path / "cards").exists()


# ------------------------------------------------------------------ nedlasting og API


@pytest.mark.parametrize(
    ("key", "ok"),
    [
        ("jobs/" + "a" * 32 + "/cards/quote_01.png", True),
        ("jobs/" + "a" * 32 + "/cards/carousel.pdf", True),
        ("jobs/" + "a" * 32 + "/cards/carousel.zip", True),
        ("jobs/" + "a" * 32 + "/cards/cards.json", False),
        ("jobs/" + "a" * 32 + "/cards/../transcript.json", False),
        ("jobs/" + "a" * 32 + "/transcript.json", False),
    ],
)
def test_servable_keys(key, ok):
    assert bool(SERVABLE_KEY.match(key)) is ok


def _finished_job_with_cards(settings):
    with session_scope(settings.database_url) as s:
        job = repo.create_job(
            s, source_type="url", source_url="https://e.com", subtitle_style="bold"
        )
        job_id = job.id
        repo.update_job(s, job_id, status=JobStatus.SUCCEEDED, step="done", progress=1.0)
    job_dir = LocalStorage(settings.storage_root).job_dir(job_id)
    render_cards(job_dir, _moments(), [1, 2], _words(), None, title="Episode 112")
    return job_id


def test_job_includes_quote_cards(client, migrated_settings):
    job_id = _finished_job_with_cards(migrated_settings)
    cards = client.get(f"/api/jobs/{job_id}").json()["quote_cards"]
    assert [s["kind"] for s in cards["slides"]] == ["cover", "quote", "quote", "end"]
    assert cards["slides"][1]["quote"] == "The launch is honestly the easy part."
    r = client.get(cards["slides"][1]["image_url"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    r = client.get(cards["pdf_url"])
    assert r.headers["content-type"] == "application/pdf"
    assert "snipt-carousel.pdf" in r.headers["content-disposition"]
    r = client.get(cards["zip_url"])
    assert r.headers["content-type"] == "application/zip"


def test_quote_cards_hidden_until_done_or_disabled(client, migrated_settings):
    job_id = _finished_job_with_cards(migrated_settings)
    with session_scope(migrated_settings.database_url) as s:
        repo.update_job(s, job_id, status=JobStatus.RUNNING)
    assert client.get(f"/api/jobs/{job_id}").json()["quote_cards"] is None
