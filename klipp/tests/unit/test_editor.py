"""Redigeringsvisningen: oppskrift, forhåndsvisning, API og rendring med endringer."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from core.llm.enrich import ClipExtras
from core.render.crop import center_crop
from core.render.edits import (
    ClipEdits,
    apply_extras,
    apply_word_text,
    manual_crop,
    style_with_edits,
    trim_bounds,
    word_key,
)
from core.storage import LocalStorage
from core.subtitles.ass import generate_ass
from core.subtitles.styles import get_style
from core.transcribe.base import Word
from db import repo
from db.models import ClipStatus
from db.session import session_scope
from tests.unit.test_api_jobs import _make_finished_job, _write_transcript


@pytest.fixture(scope="module")
def wide_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from tests.media import make_test_video

    return make_test_video(tmp_path_factory.mktemp("ed") / "src.mp4", seconds=30, speech=False)


def _job_with_source(settings, video: Path) -> str:
    job_id = _make_finished_job(settings)
    _write_transcript(settings, job_id)
    shutil.copy(video, LocalStorage(settings.storage_root).job_dir(job_id) / "source.mp4")
    return job_id


# --- Oppskriften ---------------------------------------------------------------


def test_edits_roundtrip_and_bad_json():
    e = ClipEdits(
        start=2.0,
        end=12.5,
        word_text={"1.230": "Snipt"},
        position="top",
        size=1.2,
        colors={"1.230": "#FF0000"},
        emojis=[(2.0, "🔥")],
        broll=False,
        crop_x=0.3,
        hook_title="Vent til slutten",
    )
    back = ClipEdits.from_json(e.to_json())
    assert back == e
    assert ClipEdits.from_json(None) is None and ClipEdits.from_json("{ikke json") is None
    clamped = ClipEdits.from_json('{"size": 9, "position": "sideways"}')
    assert clamped is not None and clamped.size == 1.6 and clamped.position == "bottom"


def test_apply_helpers():
    words = [Word("hei", 1.23, 1.5), Word("verden", 1.6, 2.0)]
    e = ClipEdits(word_text={word_key(1.23): "Hei!"})
    assert [w.text for w in apply_word_text(words, e)] == ["Hei!", "verden"]
    assert apply_word_text(words, None) is words

    ai = ClipExtras(highlights={1.6: "#FFE600"}, emojis=[(1.6, "😂")])
    assert apply_extras(ai, None) is ai
    mine = apply_extras(ai, ClipEdits(colors={"1.230": "#FF0000", "1.600": ""}, broll=False))
    assert mine is not None and mine.highlights == {1.23: "#FF0000"} and mine.emojis == ai.emojis
    assert apply_extras(ai, ClipEdits(emojis=[]))
    assert apply_extras(ai, ClipEdits(emojis=[])).emojis == []  # type: ignore[union-attr]

    base = get_style("bold")
    top = style_with_edits(base, ClipEdits(position="top", size=1.5))
    assert top.alignment == 8 and top.font_size == pytest.approx(base.font_size * 1.5)
    assert style_with_edits(base, ClipEdits(position="middle")).alignment == 5
    assert style_with_edits(base, None) is base

    crop = center_crop(1920, 1080, 1080, 1920)
    assert manual_crop(crop, 1920, 0.0).x == 0
    assert manual_crop(crop, 1920, 1.0).x == 1920 - crop.width
    assert manual_crop(crop, 1920, 0.5).x == crop.x
    assert trim_bounds(ClipEdits(start=3.0), 1.0, 9.0) == (3.0, 9.0)


def test_hook_title_in_ass():
    ass = generate_ass(
        [Word("hei", 0.0, 0.5)],
        clip_start=0.0,
        clip_end=10.0,
        style=get_style("bold"),
        width=1080,
        height=1920,
        hook_title="Dette {visste} du ikke om video",
    )
    assert "Style: Hook," in ass
    hook_lines = [line for line in ass.splitlines() if ",Hook," in line]
    assert len(hook_lines) == 1 and "0:00:03.50" in hook_lines[0]
    assert "(visste)" in hook_lines[0] and "\\N" in hook_lines[0]
    assert "Style: Hook," not in generate_ass(
        [], clip_start=0, clip_end=5, style=get_style("bold"), width=1080, height=1920
    )


# --- API ----------------------------------------------------------------------


def test_editor_data_and_save(client, dispatcher, migrated_settings, wide_video):
    job_id = _job_with_source(migrated_settings, wide_video)
    r = client.get(f"/api/jobs/{job_id}/clips/1/editor")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["window"][0] == 0.0 and data["window"][1] == pytest.approx(30.0, abs=0.1)
    assert data["start"] == 1.0 and data["end"] == 20.0
    assert data["preview_url"].startswith("/api/files?")
    assert data["crop"]["can_reframe"] is True and 0 < data["crop"]["width_fraction"] < 1
    assert set(data["styles"]) == {"bold", "clean", "karaoke"}
    words = data["words"]
    assert words and data["removed"] == []

    # Forhåndsvisningen kan spilles av (og hentes i biter, så man kan hoppe i den).
    head = client.get(data["preview_url"], headers={"Range": "bytes=0-99"})
    assert head.status_code == 206 and len(head.content) == 100

    cut = next(i for i, w in enumerate(words) if w["start"] > 5)
    body = {
        "start": 2.0,
        "end": 25.0,
        "removed": [cut],
        "word_text": {"0": "Snipt", "1": words[1]["text"]},
        "subtitle_style": "karaoke",
        "position": "top",
        "size": 1.2,
        "colors": {"2": "#FF4D4D", "4": ""},
        "emojis": [{"index": 5, "emoji": "🔥"}],
        "broll": False,
        "crop_x": 0.25,
        "hook_title": "  Vent   til slutten ",
    }
    r = client.post(f"/api/jobs/{job_id}/clips/1/editor", json=body)
    assert r.status_code == 202, r.text
    clip = r.json()["clips"][0]
    assert clip["status"] == "rendering" and clip["edited"] is True
    assert clip["start"] == 2.0 and clip["end"] == 25.0 and clip["duration"] < 23.0
    assert dispatcher.rerenders[-1] == (job_id, 1, "karaoke")

    with session_scope(migrated_settings.database_url) as s:
        saved = ClipEdits.from_json(repo.get_clip(s, job_id, 1).edits)
        repo.update_clip(s, job_id, 1, status=ClipStatus.READY)
    assert saved is not None
    assert saved.word_text == {word_key(words[0]["start"]): "Snipt"}  # uendret ord lagres ikke
    assert saved.hook_title == "Vent til slutten" and saved.crop_x == 0.25
    assert saved.colors == {word_key(words[2]["start"]): "#FF4D4D", word_key(words[4]["start"]): ""}
    assert saved.emojis == [(words[5]["start"], "🔥")]

    again = client.get(f"/api/jobs/{job_id}/clips/1/editor").json()
    assert again["start"] == 2.0 and again["words"][0]["text"] == "Snipt"
    assert again["removed"] == [cut] and again["edits"]["position"] == "top"


@pytest.mark.parametrize(
    "patch,msg",
    [
        ({"start": 5.0, "end": 4.0}, "inside the preview"),
        ({"end": 60.0}, "inside the preview"),
        ({"start": 1.0, "end": 2.5}, "3 seconds"),
        ({"removed": [9999]}, "Unknown word"),
        ({"word_text": {"0": "   "}}, "can't be empty"),
        ({"colors": {"0": "red"}}, "Unknown color"),
        ({"emojis": [{"index": 0, "emoji": "abc"}]}, "not an emoji"),
    ],
)
def test_editor_rejects_bad_input(client, migrated_settings, wide_video, patch, msg):
    job_id = _job_with_source(migrated_settings, wide_video)
    body = {"start": 1.0, "end": 20.0, "subtitle_style": "bold", **patch}
    r = client.post(f"/api/jobs/{job_id}/clips/1/editor", json=body)
    assert r.status_code == 400, r.text
    assert msg in r.json()["error"]["message"]


def test_editor_needs_source(client, migrated_settings):
    job_id = _make_finished_job(migrated_settings)
    assert client.get(f"/api/jobs/{job_id}/clips/1/editor").status_code == 410
    assert client.get(f"/api/jobs/{job_id}/clips/9/editor").status_code == 404


# --- Rendring med oppskrift -------------------------------------------------------


def test_render_with_edits(settings, wide_video, tmp_path):
    from core.render.render import ClipSpec, render_clip

    s = settings.model_copy(update={"crop_mode": "face", "output_width": 360, "output_height": 640})
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    words = [Word("hei", 2.2, 2.6), Word("alle", 2.7, 3.1), Word("sammen", 3.2, 3.8)]
    edits = ClipEdits(
        word_text={word_key(2.2): "HALLO"},
        position="middle",
        crop_x=0.1,
        hook_title="Se her",
        broll=False,
    )
    res = render_clip(
        wide_video,
        job_dir,
        ClipSpec(index=1, start=2.0, end=6.0, style="bold"),
        words,
        src_size=(640, 360),
        settings=s,
        edits=edits,
    )
    assert res.video is not None and res.video.stat().st_size > 1000
    ass = (job_dir / "subs" / "clip_01_bold.ass").read_text(encoding="utf-8")
    assert "HALLO" in ass and "Se her" in ass and ",5," in ass.split("Style: Default,")[1][:200]
    # Manuelt utsnitt: ingen ansiktssporing (ingen cache skrevet).
    assert not (job_dir / "face").exists()


# --- Vannmerke -------------------------------------------------------------------


def test_watermark_in_ass():
    base = dict(clip_start=0.0, clip_end=4.0, style=get_style("clean"), width=1080, height=1920)
    marked = generate_ass([Word("hei", 0.0, 0.5)], watermark=True, **base)
    assert "Style: Mark," in marked
    line = next(x for x in marked.splitlines() if ",Mark," in x)
    assert line.startswith("Dialogue: 2,0:00:00.00,0:00:04.00,Mark,") and "snipt" in line
    assert "\\p1" in line and "\\pos(" in line
    plain = generate_ass([Word("hei", 0.0, 0.5)], **base)
    assert "Mark" not in plain


def test_watermarked_rules(settings):
    from core.accounts import watermarked

    on = settings.model_copy(update={"accounts_enabled": True})
    assert watermarked(on, "free") and watermarked(on, None)
    assert not watermarked(on, "pro") and not watermarked(on, "studio")
    # Uten kontoer: ingen merke, med mindre WATERMARK er slått på for alle.
    assert not watermarked(settings, "free")
    assert watermarked(settings.model_copy(update={"watermark": True}), "pro")
    assert not watermarked(on.model_copy(update={"watermark_free_plan": False}), "free")
