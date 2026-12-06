from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from core.storage import LocalStorage
from db import repo
from db.models import ClipStatus, JobStatus
from db.session import session_scope

PUBLIC = ["93.184.216.34"]


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch):
    monkeypatch.setattr("core.ingest._resolve", lambda host: PUBLIC)


def test_create_job_from_url(client, dispatcher):
    r = client.post("/api/jobs", data={"url": "https://example.com/v", "rights_confirmed": "true"})
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["status"] == "queued"
    assert body["source_type"] == "url"
    assert body["subtitle_style"] == "bold"
    assert dispatcher.jobs == [body["id"]]
    r2 = client.get(f"/api/jobs/{body['id']}")
    assert r2.json()["id"] == body["id"]


def test_create_job_requires_rights(client):
    r = client.post("/api/jobs", data={"url": "https://example.com/v"})
    assert r.status_code == 400
    assert "rights" in r.json()["error"]["message"]


@pytest.mark.parametrize(
    "data,msg",
    [
        ({"rights_confirmed": "on"}, "either a link or a file"),
        ({"rights_confirmed": "on", "url": "ftp://x"}, "http"),
        (
            {"rights_confirmed": "on", "url": "https://e.com/v", "subtitle_style": "comic"},
            "caption style",
        ),
    ],
)
def test_create_job_bad_input(client, data, msg):
    r = client.post("/api/jobs", data=data)
    assert r.status_code == 400
    assert msg in r.json()["error"]["message"]
    assert "Traceback" not in r.text


def test_upload_valid_video(client, dispatcher, short_video, migrated_settings):
    with short_video.open("rb") as fh:
        r = client.post(
            "/api/jobs",
            data={"rights_confirmed": "true", "subtitle_style": "clean"},
            files={"file": ("../../evil name.mp4", fh, "video/mp4")},
        )
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["source"] == "evil_name.mp4"
    assert body["subtitle_style"] == "clean"
    job_dir = LocalStorage(migrated_settings.storage_root).job_dir(body["id"])
    assert (job_dir / "source.mp4").exists()


def test_upload_rejects_fake_video(client, tmp_path, migrated_settings):
    fake = tmp_path / "x.mp4"
    fake.write_bytes(b"not a video at all" * 100)
    with fake.open("rb") as fh:
        r = client.post(
            "/api/jobs", data={"rights_confirmed": "1"}, files={"file": ("x.mp4", fh, "video/mp4")}
        )
    assert r.status_code == 400
    assert "Unsupported file type" in r.json()["error"]["message"]
    assert not any((migrated_settings.storage_root / "jobs").iterdir())


def test_upload_rejects_video_without_audio(client, tmp_path):
    from tests.media import make_test_video

    v = make_test_video(tmp_path / "silent.mp4", seconds=6, audio=False)
    with v.open("rb") as fh:
        r = client.post(
            "/api/jobs", data={"rights_confirmed": "1"}, files={"file": ("s.mp4", fh, "video/mp4")}
        )
    assert r.status_code == 400
    assert "audio track" in r.json()["error"]["message"]


def test_request_size_limit(migrated_settings, dispatcher):
    migrated_settings.max_request_mb = 1
    c = TestClient(create_app(migrated_settings, dispatcher=dispatcher))
    big = b"\x00" * (2 * 1024 * 1024)
    r = c.post(
        "/api/jobs", data={"rights_confirmed": "1"}, files={"file": ("a.mp4", big, "video/mp4")}
    )
    assert r.status_code == 413
    assert "too large" in r.json()["error"]["message"]


def test_streaming_size_limit_without_content_length(migrated_settings, dispatcher):
    import asyncio

    from api.limits import MaxBodySizeMiddleware

    sent = []

    async def app(scope, receive, send):
        while True:
            msg = await receive()
            if not msg.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})

    async def receive_gen():
        for _ in range(5):
            yield {"type": "http.request", "body": b"x" * 100, "more_body": True}

    gen = receive_gen()

    async def receive():
        return await gen.__anext__()

    async def send(m):
        sent.append(m)

    mw = MaxBodySizeMiddleware(app, max_bytes=250)
    asyncio.run(mw({"type": "http", "headers": []}, receive, send))
    assert sent[0]["status"] == 413


def test_rate_limit(migrated_settings, dispatcher):
    migrated_settings.rate_limit_jobs_per_window = 2
    c = TestClient(create_app(migrated_settings, dispatcher=dispatcher))
    data = {"url": "https://example.com/v", "rights_confirmed": "1"}
    assert c.post("/api/jobs", data=data).status_code == 202
    assert c.post("/api/jobs", data=data).status_code == 202
    r = c.post("/api/jobs", data=data)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


def test_unknown_job_404(client):
    r = client.get("/api/jobs/" + "f" * 32)
    assert r.status_code == 404
    assert r.json()["error"]["message"] == "Job not found."
    assert client.get("/api/jobs/../../etc").status_code == 404


def _make_finished_job(settings, with_file=True):
    storage = LocalStorage(settings.storage_root)
    with session_scope(settings.database_url) as s:
        job = repo.create_job(
            s, source_type="url", source_url="https://e.com", subtitle_style="bold"
        )
        repo.replace_clips(
            s, job.id, [{"start": 1.0, "end": 20.0, "title": "T", "hook": "H", "score": 88}], "bold"
        )
        key = f"jobs/{job.id}/clips/clip_01.mp4"
        if with_file:
            p = storage.path(key)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"\x00\x00\x00\x18ftypmp42")
        repo.update_clip(
            s,
            job.id,
            1,
            status=ClipStatus.READY,
            video_key=key,
            thumb_key=key,
            width=1080,
            height=1920,
        )
        repo.update_job(s, job.id, status=JobStatus.SUCCEEDED, step="done", progress=1.0)
        return job.id


def test_job_with_clips_and_signed_download(client, migrated_settings):
    job_id = _make_finished_job(migrated_settings)
    body = client.get(f"/api/jobs/{job_id}").json()
    assert body["finished_at"] is not None
    clip = body["clips"][0]
    assert clip["duration"] == 19.0 and clip["score"] == 88
    assert (
        "/storage" not in clip["video_url"]
        and str(migrated_settings.storage_root) not in clip["video_url"]
    )
    r = client.get(clip["download_url"])
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    assert "snipt-01.mp4" in r.headers["content-disposition"]
    assert "attachment" not in client.get(clip["video_url"]).headers.get("content-disposition", "")
    q = parse_qs(urlparse(clip["video_url"]).query)
    tampered = f"/api/files?k={q['k'][0].replace('01', '02')}&e={q['e'][0]}&s={q['s'][0]}"
    assert client.get(tampered).status_code == 403


def test_signed_url_for_missing_file(client, migrated_settings):
    job_id = _make_finished_job(migrated_settings, with_file=False)
    clip = client.get(f"/api/jobs/{job_id}").json()["clips"][0]
    assert client.get(clip["video_url"]).status_code == 404


def test_rerender(client, dispatcher, migrated_settings):
    job_id = _make_finished_job(migrated_settings)
    r = client.post(f"/api/jobs/{job_id}/clips/1/rerender", json={"subtitle_style": "karaoke"})
    assert r.status_code == 202
    clip = r.json()["clips"][0]
    assert clip["status"] == "rendering" and clip["subtitle_style"] == "karaoke"
    assert dispatcher.rerenders == [(job_id, 1, "karaoke")]
    assert (
        client.post(
            f"/api/jobs/{job_id}/clips/1/rerender", json={"subtitle_style": "bold"}
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/jobs/{job_id}/clips/9/rerender", json={"subtitle_style": "bold"}
        ).status_code
        == 404
    )
    r = client.post(f"/api/jobs/{job_id}/clips/1/rerender", json={"subtitle_style": "nope"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"


def test_rerender_requires_finished_job(client, dispatcher):
    job_id = client.post(
        "/api/jobs", data={"url": "https://example.com/v", "rights_confirmed": "1"}
    ).json()["id"]
    assert (
        client.post(
            f"/api/jobs/{job_id}/clips/1/rerender", json={"subtitle_style": "bold"}
        ).status_code
        == 409
    )


def test_unhandled_errors_are_hidden(migrated_settings):
    class Broken:
        def process_job(self, job_id):
            raise RuntimeError("secret internal detail /var/lib")

    c = TestClient(
        create_app(migrated_settings, dispatcher=Broken()), raise_server_exceptions=False
    )
    r = c.post("/api/jobs", data={"url": "https://example.com/v", "rights_confirmed": "1"})
    assert r.status_code == 500
    assert "secret" not in r.text and r.json()["error"]["code"] == "internal_error"


def test_visual_mode_only_when_available(client, migrated_settings, dispatcher):
    data = {"url": "https://example.com/v", "rights_confirmed": "true", "visual_mode": "true"}
    r = client.post("/api/jobs", data=data)
    assert r.status_code == 400 and "Visual mode" in r.json()["error"]["message"]
    assert client.get("/api/config").json()["visual_mode"] is False

    from pydantic import SecretStr

    migrated_settings.gemini_api_key = SecretStr("g-key")
    cfg = client.get("/api/config").json()
    assert cfg["visual_mode"] is True and cfg["visual_max_minutes"] == 45
    r = client.post("/api/jobs", data=data)
    assert r.status_code == 202, r.text
    assert r.json()["visual_mode"] is True
    with session_scope(migrated_settings.database_url) as s:
        assert repo.get_job(s, r.json()["id"]).visual_mode is True


def test_config_broll_credit(client, migrated_settings):
    from pydantic import SecretStr

    assert client.get("/api/config").json()["broll_credit"] is None
    migrated_settings.pexels_api_key = SecretStr("p")
    assert client.get("/api/config").json()["broll_credit"]["name"] == "Pexels"


def _write_transcript(settings, job_id):
    from core.transcribe.fake import fake_transcript

    path = LocalStorage(settings.storage_root).job_dir(job_id) / "transcript.json"
    path.write_text(fake_transcript(30).to_json())


def test_text_editing_flow(client, dispatcher, migrated_settings):
    job_id = _make_finished_job(migrated_settings)
    r = client.get(f"/api/jobs/{job_id}/clips/1/transcript")
    assert r.status_code == 410  # transkripsjonen mangler
    _write_transcript(migrated_settings, job_id)

    data = client.get(f"/api/jobs/{job_id}/clips/1/transcript").json()
    words = data["words"]
    assert words and data["removed"] == []
    assert all(1.0 - 0.5 < w["start"] < 20.0 for w in words)

    r = client.post(f"/api/jobs/{job_id}/clips/1/edit", json={"removed": [2, 3, 4, 10]})
    assert r.status_code == 202, r.text
    clip = r.json()["clips"][0]
    assert clip["status"] == "rendering" and clip["edited"] is True
    assert clip["duration"] < 19.0
    assert dispatcher.rerenders[-1] == (job_id, 1, "bold")
    with session_scope(migrated_settings.database_url) as s:
        cuts = repo.get_clip(s, job_id, 1).cut_list
    assert len(cuts) == 2

    # Mens klippet rendres kan det ikke redigeres
    assert client.post(f"/api/jobs/{job_id}/clips/1/edit", json={"removed": []}).status_code == 409
    with session_scope(migrated_settings.database_url) as s:
        repo.update_clip(s, job_id, 1, status=ClipStatus.READY)
    assert client.get(f"/api/jobs/{job_id}/clips/1/transcript").json()["removed"] == [2, 3, 4, 10]

    # Angre alt
    r = client.post(
        f"/api/jobs/{job_id}/clips/1/edit", json={"removed": [], "subtitle_style": "clean"}
    )
    assert r.json()["clips"][0]["edited"] is False
    assert dispatcher.rerenders[-1] == (job_id, 1, "clean")


def test_text_editing_rejects_bad_edits(client, migrated_settings):
    job_id = _make_finished_job(migrated_settings)
    _write_transcript(migrated_settings, job_id)
    n = len(client.get(f"/api/jobs/{job_id}/clips/1/transcript").json()["words"])
    r = client.post(f"/api/jobs/{job_id}/clips/1/edit", json={"removed": [9999]})
    assert r.status_code == 400 and "Unknown word" in r.json()["error"]["message"]
    r = client.post(f"/api/jobs/{job_id}/clips/1/edit", json={"removed": list(range(n))})
    assert r.status_code == 400 and "every word" in r.json()["error"]["message"]
    r = client.post(f"/api/jobs/{job_id}/clips/1/edit", json={"removed": list(range(n - 3))})
    assert r.status_code == 400 and "3 seconds" in r.json()["error"]["message"]
    assert client.get(f"/api/jobs/{job_id}/clips/7/transcript").status_code == 404
