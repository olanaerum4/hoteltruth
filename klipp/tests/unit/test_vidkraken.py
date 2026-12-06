import json

import httpx
import pytest

from core import vidkraken
from core.config import Settings
from core.errors import DownloadError, TransientDownloadError
from core.ingest import download_url

YT = "https://www.youtube.com/watch?v=abc123"
FILE = b"\x00\x00\x00\x18ftypmp42" + b"x" * 5000


def settings(monkeypatch, **env):
    monkeypatch.setenv("VIDKRAKEN_API_KEY", "vk-hemmelig")
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    return Settings(_env_file=None)


def fake_api(statuses, *, submit_status=200, submit_body=None, file_status=200, seen=None):
    """Simulert Vid Kraken: gir statusene i rekkefølge ved hver statussjekk."""
    seen = seen if seen is not None else {}
    queue = list(statuses)

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path == "/api/v2/download":
            seen["auth"] = request.headers.get("authorization")
            seen["body"] = json.loads(request.content)
            body = submit_body or {
                "jobId": "job1",
                "title": "Episode 1",
                "duration": 150,
                "status": "IN_QUEUE",
            }
            return httpx.Response(submit_status, json=body)
        if request.method == "GET" and path == "/api/v2/download/job1":
            seen["polls"] = seen.get("polls", 0) + 1
            return httpx.Response(200, json=queue.pop(0) if len(queue) > 1 else queue[0])
        if request.method == "GET" and request.url.host == "cdn.example":
            seen["file_auth"] = request.headers.get("authorization")
            return httpx.Response(file_status, content=FILE)
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


DONE = {"status": "COMPLETED", "downloadUrl": "https://cdn.example/f.mp4", "fileSize": len(FILE)}


def test_is_youtube_and_format():
    assert vidkraken.is_youtube("https://youtu.be/x")
    assert vidkraken.is_youtube("https://m.youtube.com/watch?v=x")
    assert not vidkraken.is_youtube("https://vimeo.com/1")
    assert not vidkraken.is_youtube("https://youtube.com.evil.example/x")
    assert vidkraken.pick_format(1080) == "1080"
    assert vidkraken.pick_format(900) == "720"
    assert vidkraken.pick_format(200) == "360"


def test_happy_path(tmp_path, monkeypatch):
    s = settings(monkeypatch, YTDLP_MAX_HEIGHT=720)
    client, seen = fake_api([{"status": "IN_PROGRESS"}, DONE])
    monkeypatch.setattr(vidkraken.time, "sleep", lambda _s: None)
    res = download_url(YT, tmp_path, s, http_client=client)
    assert res.path == tmp_path / "source.mp4" and res.path.read_bytes() == FILE
    assert res.title == "Episode 1"
    assert seen["auth"] == "Bearer vk-hemmelig"
    assert seen["body"] == {"url": YT, "format": "720"}
    assert seen["polls"] == 2
    assert seen["file_auth"] is None  # nøkkelen sendes ikke til filverten
    assert not (tmp_path / "source.mp4.part").exists()


def test_falls_back_to_ytdlp_when_quota_used(tmp_path, monkeypatch):
    s = settings(monkeypatch)
    client, _ = fake_api([DONE], submit_status=403, submit_body={"error": "limit reached"})
    called = {}

    def fake_ytdlp(url, dest_dir, settings, *, ydl_factory=None):
        called["url"] = url
        from core.ingest import DownloadResult

        return DownloadResult(path=dest_dir / "source.mp4", title="via yt-dlp")

    monkeypatch.setattr("core.ingest._download_with_ytdlp", fake_ytdlp)
    res = download_url(YT, tmp_path, s, http_client=client)
    assert called["url"] == YT and res.title == "via yt-dlp"


def test_non_youtube_skips_vidkraken(tmp_path, monkeypatch):
    s = settings(monkeypatch)
    monkeypatch.setattr(
        vidkraken, "download", lambda *a, **k: pytest.fail("Vid Kraken skal ikke brukes")
    )
    monkeypatch.setattr(
        "core.ingest._download_with_ytdlp",
        lambda url, dest_dir, settings, *, ydl_factory=None: "ytdlp",
    )
    assert download_url("https://vimeo.com/1", tmp_path, s) == "ytdlp"


@pytest.mark.parametrize(
    ("code", "exc", "text"),
    [
        ("PRIVATE_VIDEO", DownloadError, "private"),
        ("VIDEO_NOT_FOUND", DownloadError, "deleted"),
        ("NETWORK_ERROR", TransientDownloadError, None),
        ("SOMETHING_NEW", DownloadError, None),
    ],
)
def test_failed_jobs(tmp_path, monkeypatch, code, exc, text):
    s = settings(monkeypatch)
    client, _ = fake_api([{"status": "FAILED", "errorCode": code, "error": "nope"}])
    with pytest.raises(exc) as ei:
        download_url(YT, tmp_path, s, http_client=client)
    assert type(ei.value) is exc
    if text:
        assert text in ei.value.user_message


def test_too_long_is_rejected_before_waiting(tmp_path, monkeypatch):
    s = settings(monkeypatch, MAX_VIDEO_SECONDS=60)
    client, seen = fake_api(
        [DONE], submit_body={"jobId": "job1", "duration": 3600, "status": "IN_QUEUE"}
    )
    with pytest.raises(DownloadError) as ei:
        download_url(YT, tmp_path, s, http_client=client)
    assert "too long" in ei.value.user_message
    assert "polls" not in seen


def test_timeout_is_transient(tmp_path, monkeypatch):
    s = settings(monkeypatch, VIDKRAKEN_TIMEOUT_SECONDS=5)
    client, _ = fake_api([{"status": "IN_PROGRESS"}])
    t = iter(range(0, 1000, 3))
    with pytest.raises(TransientDownloadError):
        vidkraken.download(
            YT, tmp_path, s, client=client, sleep=lambda _s: None, clock=lambda: next(t)
        )


def test_file_size_limit(tmp_path):
    client, _ = fake_api([DONE])
    with pytest.raises(DownloadError):
        vidkraken._fetch_file(client, "https://cdn.example/f.mp4", tmp_path, max_bytes=100)
    assert not (tmp_path / "source.mp4.part").exists()
    assert not (tmp_path / "source.mp4").exists()


def test_key_never_in_settings_repr(monkeypatch):
    assert "vk-hemmelig" not in repr(settings(monkeypatch))
