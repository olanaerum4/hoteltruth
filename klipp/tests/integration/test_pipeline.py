"""Hele pipelinen på en generert 60 s testvideo med syntetisk tale.

Standard: whisper og LLM mockes (fake-backends). Med --run-real-models brukes
faster-whisper (tiny) og Anthropic (krever ANTHROPIC_API_KEY).
"""

import json
import os
import shutil
from datetime import UTC, datetime, timedelta

import pytest

from core.errors import DownloadError, TransientDownloadError
from core.ingest import DownloadResult
from core.probe import probe
from core.render.cards import load_manifest
from core.storage import LocalStorage
from db import repo
from db.models import ClipStatus, JobStatus
from db.session import session_scope
from worker import tasks

pytestmark = pytest.mark.integration


@pytest.fixture
def pipeline_settings(migrated_settings, run_real_models):
    if run_real_models:
        migrated_settings.transcriber_backend = "faster_whisper"
        migrated_settings.whisper_model = "tiny"
        migrated_settings.whisper_device = "cpu"
        if os.environ.get("ANTHROPIC_API_KEY"):
            from pydantic import SecretStr

            migrated_settings.llm_backend = "anthropic"
            migrated_settings.anthropic_api_key = SecretStr(os.environ["ANTHROPIC_API_KEY"])
    return migrated_settings


def _upload_job(settings, video):
    storage = LocalStorage(settings.storage_root)
    with session_scope(settings.database_url) as s:
        job = repo.create_job(
            s, source_type="upload", original_filename="v.mp4", subtitle_style="bold"
        )
        job_id = job.id
    shutil.copy(video, storage.job_dir(job_id) / "source.mp4")
    return job_id


def _job(settings, job_id):
    with session_scope(settings.database_url) as s:
        job = repo.get_job(s, job_id, with_clips=True)
        s.expunge_all()
        return job


def test_full_pipeline(pipeline_settings, sample_video):
    s = pipeline_settings
    job_id = _upload_job(s, sample_video)
    assert tasks.run_job(job_id, s) == JobStatus.SUCCEEDED
    job = _job(s, job_id)
    assert job.status == JobStatus.SUCCEEDED and job.step == "done" and job.progress == 1.0
    assert job.error_code is None
    assert job.duration_seconds == pytest.approx(60, abs=0.3)
    assert job.llm_calls >= 1 and job.llm_input_tokens > 0
    assert 1 <= len(job.clips) <= s.clip_count
    storage = LocalStorage(s.storage_root)
    for clip in job.clips:
        assert clip.status == ClipStatus.READY
        assert s.clip_min_seconds <= clip.duration <= s.clip_max_seconds
        video = storage.path(clip.video_key)
        info = probe(video)
        assert info.display_size == (1080, 1920)
        assert info.duration == pytest.approx(clip.duration, abs=0.25)
        assert storage.path(clip.thumb_key).stat().st_size > 0
    job_dir = storage.job_dir(job_id)
    for name in ("audio.wav", "transcript.json", "moments.json", "meta.json", "enrich.json"):
        assert (job_dir / name).exists()
    # Berikelsen (fake LLM) ga fargede ord i undertekstene, og emojier hvis fonten finnes
    enrich = json.loads((job_dir / "enrich.json").read_text())
    assert any(c["highlights"] for c in enrich.values())
    ass = next((job_dir / "subs").glob("*.ass")).read_text()
    assert "\\c&H006EFF3D}" in ass  # grønt nøkkelord
    if s.emoji_font_path.is_file():
        assert list((job_dir / "emoji").glob("*.png"))
    assert job.llm_calls >= 2  # valg + berikelse
    # Sitatkort: forside, ett kort per klipp med sitat, sluttkort, PDF og ZIP
    slides = load_manifest(job_dir)
    assert slides[0].kind == "cover" and slides[-1].kind == "end"
    assert all(s.quote for s in slides if s.kind == "quote")
    for name in ("carousel.pdf", "carousel.zip", *(s.file for s in slides)):
        assert (job_dir / "cards" / name).stat().st_size > 0


def test_rerun_is_idempotent(pipeline_settings, sample_video, monkeypatch):
    s = pipeline_settings
    job_id = _upload_job(s, sample_video)
    assert tasks.run_job(job_id, s) == JobStatus.SUCCEEDED
    first = _job(s, job_id)

    # Simuler at jobben kjøres på nytt (f.eks. etter en krasj): ingen nye LLM-kall eller transkribering.
    with session_scope(s.database_url) as ses:
        repo.update_job(ses, job_id, status=JobStatus.RUNNING)
    monkeypatch.setattr(
        tasks, "get_llm_client", lambda _s: pytest.fail("LLM skal ikke kalles igjen")
    )
    monkeypatch.setattr(
        tasks, "get_transcriber", lambda _s: pytest.fail("whisper skal ikke kjøres igjen")
    )
    assert tasks.run_job(job_id, s) == JobStatus.SUCCEEDED
    second = _job(s, job_id)
    assert [(c.index, c.start, c.end) for c in second.clips] == [
        (c.index, c.start, c.end) for c in first.clips
    ]
    assert second.llm_calls == first.llm_calls
    clips_dir = LocalStorage(s.storage_root).job_dir(job_id) / "clips"
    assert len(list(clips_dir.iterdir())) == len(first.clips)
    # En ferdig jobb kjøres ikke igjen
    assert tasks.run_job(job_id, s) == JobStatus.SUCCEEDED


def test_url_job_retries_transient_download(migrated_settings, sample_video, monkeypatch):
    s = migrated_settings
    with session_scope(s.database_url) as ses:
        job_id = repo.create_job(
            ses, source_type="url", source_url="https://example.com/v", subtitle_style="clean"
        ).id
    calls = []

    def fake_download(url, dest_dir, settings):
        calls.append(url)
        if len(calls) == 1:
            raise TransientDownloadError("Read timed out")
        dest = dest_dir / "source.mp4"
        shutil.copy(sample_video, dest)
        return DownloadResult(dest, "Min fine video")

    monkeypatch.setattr("core.pipeline.download_url", fake_download)
    assert tasks.run_job(job_id, s, attempt=0) == "retry"
    assert tasks.run_job(job_id, s, attempt=1) == JobStatus.SUCCEEDED
    job = _job(s, job_id)
    assert job.title == "Min fine video"
    assert all(c.subtitle_style == "clean" for c in job.clips)


def test_retries_exhausted_and_permanent_errors(migrated_settings, monkeypatch):
    s = migrated_settings
    with session_scope(s.database_url) as ses:
        a = repo.create_job(
            ses, source_type="url", source_url="https://e.com/a", subtitle_style="bold"
        ).id
        b = repo.create_job(
            ses, source_type="url", source_url="https://e.com/b", subtitle_style="bold"
        ).id

    def flaky(url, dest_dir, settings):
        raise TransientDownloadError("timed out")

    monkeypatch.setattr("core.pipeline.download_url", flaky)
    assert tasks.run_job(a, s, attempt=3, max_retries=3) == JobStatus.FAILED
    job = _job(s, a)
    assert job.error_code == "download_failed" and "download" in job.error_message

    def gone(url, dest_dir, settings):
        raise DownloadError("404", user_message="The video does not exist.")

    monkeypatch.setattr("core.pipeline.download_url", gone)
    assert tasks.run_job(b, s) == JobStatus.FAILED
    assert _job(s, b).error_message == "The video does not exist."


def test_unexpected_error_is_hidden(migrated_settings, sample_video, monkeypatch):
    s = migrated_settings
    job_id = _upload_job(s, sample_video)

    def boom(*a, **k):
        raise ZeroDivisionError("secret stack detail")

    monkeypatch.setattr("core.pipeline.probe", boom)
    assert tasks.run_job(job_id, s) == JobStatus.FAILED
    job = _job(s, job_id)
    assert job.error_code == "internal_error" and "secret" not in job.error_message


def test_missing_upload_and_missing_job(migrated_settings):
    s = migrated_settings
    with session_scope(s.database_url) as ses:
        job_id = repo.create_job(ses, source_type="upload", subtitle_style="bold").id
    assert tasks.run_job(job_id, s) == JobStatus.FAILED
    assert "no longer exists" in _job(s, job_id).error_message
    assert tasks.run_job("0" * 32, s) == "missing"


def test_rerender_task(pipeline_settings, sample_video):
    s = pipeline_settings
    job_id = _upload_job(s, sample_video)
    tasks.run_job(job_id, s)
    assert tasks.rerender(job_id, 1, "karaoke", s) is True
    clip = _job(s, job_id).clips[0]
    assert clip.status == ClipStatus.READY and clip.subtitle_style == "karaoke"
    assert (LocalStorage(s.storage_root).job_dir(job_id) / "subs" / "clip_01_karaoke.ass").exists()
    # Tekstredigering: et kutt på 2 s gjør klippet 2 s kortere
    with session_scope(s.database_url) as ses:
        c = repo.get_clip(ses, job_id, 1)
        cut = (c.start + 2.0, c.start + 4.0)
        repo.update_clip(ses, job_id, 1, cuts=json.dumps([cut]))
    assert tasks.rerender(job_id, 1, "karaoke", s) is True
    clip = _job(s, job_id).clips[0]
    info = probe(LocalStorage(s.storage_root).path(clip.video_key))
    assert info.duration == pytest.approx(clip.end - clip.start - 2.0, abs=0.25)
    assert clip.duration == pytest.approx(clip.end - clip.start - 2.0, abs=0.01)
    assert tasks.rerender(job_id, 99, "bold", s) is False
    # Kildefil slettet -> tydelig feil på klippet
    (LocalStorage(s.storage_root).job_dir(job_id) / "source.mp4").unlink()
    assert tasks.rerender(job_id, 1, "bold", s) is False
    clip = _job(s, job_id).clips[0]
    assert clip.status == ClipStatus.FAILED and "deleted" in clip.error_message


def test_cleanup(migrated_settings, sample_video):
    s = migrated_settings
    storage = LocalStorage(s.storage_root)
    old = _upload_job(s, sample_video)
    fresh = _upload_job(s, sample_video)
    orphan = storage.job_dir("b" * 32)
    past = datetime.now(UTC) - timedelta(hours=s.retention_hours + 1)
    os.utime(orphan, (past.timestamp(), past.timestamp()))
    with session_scope(s.database_url) as ses:
        repo.update_job(ses, old, created_at=past)
    summary = tasks.cleanup(s)
    assert summary == {"expired": 1, "orphans": 1, "sessions": 0}
    assert _job(s, old).status == JobStatus.EXPIRED
    assert not (s.storage_root / "jobs" / old).exists()
    assert (s.storage_root / "jobs" / fresh).exists()
    assert not orphan.exists()
    assert tasks.cleanup(s) == {"expired": 0, "orphans": 0, "sessions": 0}


def test_celery_tasks_eager(pipeline_settings, sample_video, monkeypatch):
    s = pipeline_settings
    monkeypatch.setattr(tasks, "_settings", lambda: s)
    tasks.celery_app.conf.task_always_eager = True
    try:
        job_id = _upload_job(s, sample_video)
        tasks.enqueue_job(job_id)
        assert _job(s, job_id).status == JobStatus.SUCCEEDED
        tasks.rerender_clip.delay(job_id, 1, "clean")
        assert _job(s, job_id).clips[0].subtitle_style == "clean"
        assert '"expired": 0' in tasks.cleanup_expired.delay().get()

        # retry-stien gjennom Celery
        with session_scope(s.database_url) as ses:
            url_job = repo.create_job(
                ses, source_type="url", source_url="https://e.com", subtitle_style="bold"
            ).id
        n = []

        def flaky(url, dest_dir, settings):
            n.append(1)
            if len(n) < 2:
                raise TransientDownloadError("timed out")
            shutil.copy(sample_video, dest_dir / "source.mp4")
            return DownloadResult(dest_dir / "source.mp4", None)

        monkeypatch.setattr("core.pipeline.download_url", flaky)
        tasks.process_job.apply(args=[url_job])
        assert len(n) == 2
        assert _job(s, url_job).status == JobStatus.SUCCEEDED
    finally:
        tasks.celery_app.conf.task_always_eager = False


def test_pipeline_with_broll(pipeline_settings, sample_video, monkeypatch):
    """B-roll-forslaget fra (fake) LLM søkes opp, lastes ned og legges inn i klippet."""
    from core import broll, pipeline

    class Stub:
        name = "stub"

        def search(self, query):
            assert query == "city skyline"
            return [broll.StockVideo("https://videos.pexels.com/x.mp4", 1080, 1920, 20, "stub")]

    def fake_download(url, dest, client):
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(sample_video, dest)
        return dest

    monkeypatch.setattr(pipeline, "get_provider", lambda s: Stub())
    monkeypatch.setattr(broll, "download", fake_download)
    s = pipeline_settings
    job_id = _upload_job(s, sample_video)
    assert tasks.run_job(job_id, s) == JobStatus.SUCCEEDED
    job_dir = LocalStorage(s.storage_root).job_dir(job_id)
    enrich = json.loads((job_dir / "enrich.json").read_text())
    files = [b["file"] for c in enrich.values() for b in c["broll"] if b["file"]]
    assert files and all((job_dir / f).is_file() for f in files)
    assert all(c.status == ClipStatus.READY for c in _job(s, job_id).clips)


def test_visual_job_uses_visual_selection(pipeline_settings, sample_video, monkeypatch):
    from pydantic import SecretStr

    from core import pipeline
    from core.llm.validate import Moment

    calls = []

    def fake_visual(transcript, source, job_dir, settings, budget):
        calls.append((source, budget.max_tokens))
        return [Moment(5.0, 20.0, "Visual pick", "hook", 88, "Something happens on screen.")]

    monkeypatch.setattr(pipeline, "select_moments_visual", fake_visual)
    s = pipeline_settings
    s.gemini_api_key = SecretStr("g")
    job_id = _upload_job(s, sample_video)
    with session_scope(s.database_url) as ses:
        repo.update_job(ses, job_id, visual_mode=True)
    assert tasks.run_job(job_id, s) == JobStatus.SUCCEEDED
    assert len(calls) == 1 and calls[0][1] == s.visual_max_tokens_per_job
    job = _job(s, job_id)
    assert [c.title for c in job.clips] == ["Visual pick"]

    # For lang video → tekstmodus
    s.visual_max_minutes = 0.5
    job2 = _upload_job(s, sample_video)
    with session_scope(s.database_url) as ses:
        repo.update_job(ses, job2, visual_mode=True)
    assert tasks.run_job(job2, s) == JobStatus.SUCCEEDED
    assert len(calls) == 1
