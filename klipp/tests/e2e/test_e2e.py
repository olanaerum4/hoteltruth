"""E2E: last opp via API-et, poll til ferdig, last ned og verifiser klippene.

En bakgrunnstråd spiller rollen som Celery-worker, så API-et svarer umiddelbart
og polling skjer akkurat som fra frontend.
"""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from core.probe import probe
from worker import tasks

pytestmark = pytest.mark.e2e


class ThreadDispatcher:
    def __init__(self, settings):
        self.settings = settings
        self.threads = []

    def process_job(self, job_id):
        t = threading.Thread(target=tasks.run_job, args=(job_id, self.settings), daemon=True)
        t.start()
        self.threads.append(t)

    def rerender_clip(self, job_id, index, style):
        t = threading.Thread(
            target=tasks.rerender, args=(job_id, index, style, self.settings), daemon=True
        )
        t.start()
        self.threads.append(t)


def _poll(client, job_id, *, until, timeout=240):
    deadline = time.monotonic() + timeout
    seen_steps = []
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["step"] and (not seen_steps or seen_steps[-1] != job["step"]):
            seen_steps.append(job["step"])
        if until(job):
            return job, seen_steps
        time.sleep(0.3)
    raise AssertionError(f"tidsavbrudd, siste status {job['status']}/{job['step']}")


def test_upload_poll_download(migrated_settings, sample_video, tmp_path):
    s = migrated_settings
    client = TestClient(create_app(s, dispatcher=ThreadDispatcher(s)))

    with sample_video.open("rb") as fh:
        r = client.post(
            "/api/jobs",
            data={"rights_confirmed": "true", "subtitle_style": "bold"},
            files={"file": ("foredrag.mp4", fh, "video/mp4")},
        )
    assert r.status_code == 202, r.text
    job_id = r.json()["id"]

    job, steps = _poll(client, job_id, until=lambda j: j["status"] in {"succeeded", "failed"})
    assert job["status"] == "succeeded", job["error"]
    assert job["progress"] == 1.0
    assert steps[-1] == "done" and len(steps) >= 2
    assert len(job["clips"]) >= 1

    for clip in job["clips"]:
        assert clip["status"] == "ready"
        assert (clip["width"], clip["height"]) == (1080, 1920)
        assert s.clip_min_seconds <= clip["duration"] <= s.clip_max_seconds
        assert clip["title"] and clip["hook"] and 0 <= clip["score"] <= 100

        # Last ned via signert lenke og verifiser selve filen
        resp = client.get(clip["download_url"])
        assert resp.status_code == 200
        out = tmp_path / f"clip_{clip['index']}.mp4"
        out.write_bytes(resp.content)
        info = probe(out)
        assert info.display_size == (1080, 1920)
        assert s.clip_min_seconds - 0.3 <= info.duration <= s.clip_max_seconds + 0.3
        assert info.has_audio

        thumb = client.get(clip["thumbnail_url"])
        assert thumb.status_code == 200 and thumb.headers["content-type"] == "image/jpeg"

    # Bytt undertekststil på første klipp og vent til den er rendret på nytt
    r = client.post(f"/api/jobs/{job_id}/clips/1/rerender", json={"subtitle_style": "karaoke"})
    assert r.status_code == 202
    job, _ = _poll(client, job_id, until=lambda j: j["clips"][0]["status"] == "ready")
    assert job["clips"][0]["subtitle_style"] == "karaoke"


def test_failed_job_shows_friendly_error(migrated_settings, monkeypatch):
    s = migrated_settings
    monkeypatch.setattr("core.ingest._resolve", lambda host: ["93.184.216.34"])

    def no_video(url, dest_dir, settings):
        from core.errors import DownloadError

        raise DownloadError(
            "ERROR: Unsupported URL", user_message="Fant ingen video på denne lenken."
        )

    monkeypatch.setattr("core.pipeline.download_url", no_video)
    client = TestClient(create_app(s, dispatcher=ThreadDispatcher(s)))
    r = client.post("/api/jobs", data={"url": "https://example.com/blog", "rights_confirmed": "1"})
    job, _ = _poll(
        client, r.json()["id"], until=lambda j: j["status"] in {"succeeded", "failed"}, timeout=30
    )
    assert job["status"] == "failed"
    assert job["error"] == {
        "code": "download_failed",
        "message": "Fant ingen video på denne lenken.",
    }
