"""VidFetch-klienten, mot et simulert API (formen er fra https://www.vidfetch.dev/openapi.json)."""

import json

import httpx
import pytest

from core import vidfetch
from core.config import Settings
from core.errors import DownloadError, TransientDownloadError
from core.ingest import DownloadResult, download_url

YT = "https://www.youtube.com/watch?v=abc123"
FILE = b"\x00\x00\x00\x18ftypmp42" + b"x" * 5000


def settings(monkeypatch, **env):
    monkeypatch.setenv("VIDFETCH_API_KEY", "vf_live_sk_hemmelig")
    monkeypatch.delenv("VIDKRAKEN_API_KEY", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    return Settings(_env_file=None)


DONE = {
    "id": "dl_1",
    "status": "completed",
    "url": YT,
    "format": "720p",
    "created_at": "2026-12-07T10:00:00Z",
    "title": "Episode 1",
    "download_url": "https://cdn.example/f.mp4",
    "size_bytes": len(FILE),
}


def fake_api(
    statuses,
    *,
    info=None,
    info_status=200,
    submit_status=202,
    submit_body=None,
    file_status=200,
    seen=None,
):
    """Simulert VidFetch: gir statusene i rekkefølge ved hver statussjekk."""
    seen = seen if seen is not None else {}
    queue = list(statuses)

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host == "cdn.example":
            seen["file_auth"] = request.headers.get("authorization")
            return httpx.Response(file_status, content=FILE)
        seen.setdefault("auth", request.headers.get("authorization"))
        if request.method == "POST" and path == "/v1/info":
            seen["info"] = json.loads(request.content)
            return httpx.Response(
                info_status, json=info if info is not None else {"title": "Ep", "duration": 150}
            )
        if request.method == "POST" and path == "/v1/downloads":
            seen["body"] = json.loads(request.content)
            body = submit_body or {"id": "dl_1", "status": "queued"}
            return httpx.Response(submit_status, json=body)
        if request.method == "GET" and path == "/v1/downloads/dl_1":
            seen["polls"] = seen.get("polls", 0) + 1
            return httpx.Response(200, json=queue.pop(0) if len(queue) > 1 else queue[0])
        if request.method == "DELETE" and path == "/v1/downloads/dl_1":
            seen["deleted"] = True
            return httpx.Response(204)
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr(vidfetch.time, "sleep", lambda _s: None)


def test_pick_format():
    assert vidfetch.pick_format(1080) == "1080p"
    assert vidfetch.pick_format(900) == "720p"
    assert vidfetch.pick_format(100) == "144p"


def test_happy_path(tmp_path, monkeypatch):
    s = settings(monkeypatch, YTDLP_MAX_HEIGHT=720)
    client, seen = fake_api([{"id": "dl_1", "status": "processing", "progress": 40}, DONE])
    res = download_url(YT, tmp_path, s, http_client=client)
    assert res.path == tmp_path / "source.mp4" and res.path.read_bytes() == FILE
    assert res.title == "Episode 1"
    assert seen["auth"] == "Bearer vf_live_sk_hemmelig"
    assert seen["info"] == {"url": YT}
    assert seen["body"] == {"url": YT, "format": "720p", "destination": "url"}
    assert seen["polls"] == 2
    assert seen["file_auth"] is None  # nøkkelen sendes ikke til filverten
    assert seen["deleted"] is True  # kopien hos VidFetch slettes
    assert not (tmp_path / "source.mp4.part").exists()


def test_too_long_is_rejected_before_spending(tmp_path, monkeypatch):
    s = settings(monkeypatch, MAX_VIDEO_SECONDS=60)
    client, seen = fake_api([DONE], info={"title": "Lang", "duration_seconds": 3600})
    with pytest.raises(DownloadError) as ei:
        download_url(YT, tmp_path, s, http_client=client)
    assert "too long" in ei.value.user_message
    assert "body" not in seen  # ingen jobb opprettet


def test_info_failure_does_not_block(tmp_path, monkeypatch):
    s = settings(monkeypatch)
    client, _ = fake_api([DONE], info_status=500, info={"detail": {"code": "internal"}})
    assert download_url(YT, tmp_path, s, http_client=client).title == "Episode 1"


@pytest.mark.parametrize(
    ("status", "code"),
    [(402, "quota_exceeded"), (401, "unauthorized"), (429, "platform_at_capacity")],
)
def test_falls_back_to_ytdlp_when_unavailable(tmp_path, monkeypatch, status, code):
    s = settings(monkeypatch)
    client, _ = fake_api(
        [DONE], submit_status=status, submit_body={"detail": {"code": code, "message": "x"}}
    )
    called = {}

    def fake_ytdlp(url, dest_dir, settings, *, ydl_factory=None):
        called["url"] = url
        return DownloadResult(path=dest_dir / "source.mp4", title="via yt-dlp")

    monkeypatch.setattr("core.ingest._download_with_ytdlp", fake_ytdlp)
    res = download_url(YT, tmp_path, s, http_client=client)
    assert called["url"] == YT and res.title == "via yt-dlp"


def test_transient_failure_tries_vidkraken(tmp_path, monkeypatch):
    s = settings(monkeypatch, VIDKRAKEN_API_KEY="vk")
    client, _ = fake_api(
        [{"id": "dl_1", "status": "failed", "error_code": "download_failed", "error_message": "x"}]
    )
    from core import vidkraken

    monkeypatch.setattr(
        vidkraken, "download", lambda url, d, s, client=None: (d / "source.mp4", "via kraken")
    )
    assert download_url(YT, tmp_path, s, http_client=client).title == "via kraken"


@pytest.mark.parametrize(
    ("job", "exc", "text"),
    [
        ({"error_code": "video_unavailable"}, DownloadError, "private"),
        ({"error_code": "invalid_url"}, DownloadError, "single YouTube video"),
        ({"error_code": "download_failed"}, TransientDownloadError, None),
        (
            {"error_code": "something_new", "error_detail": {"retryable": True}},
            TransientDownloadError,
            None,
        ),
        ({"error_code": "something_new"}, DownloadError, None),
    ],
)
def test_failed_jobs(tmp_path, monkeypatch, job, exc, text):
    s = settings(monkeypatch)
    client, seen = fake_api([{"id": "dl_1", "status": "failed", "error_message": "nope", **job}])
    with pytest.raises(exc) as ei:
        download_url(YT, tmp_path, s, http_client=client)
    assert type(ei.value) is exc
    if text:
        assert text in ei.value.user_message
    assert seen["deleted"] is True


def test_invalid_url_on_info(tmp_path, monkeypatch):
    s = settings(monkeypatch)
    client, seen = fake_api(
        [DONE], info_status=400, info={"detail": {"code": "invalid_url", "message": "no"}}
    )
    with pytest.raises(DownloadError) as ei:
        download_url(YT, tmp_path, s, http_client=client)
    assert "single YouTube video" in ei.value.user_message and "body" not in seen


def test_timeout_is_transient(tmp_path, monkeypatch):
    s = settings(monkeypatch, VIDFETCH_TIMEOUT_SECONDS=5)
    client, _ = fake_api([{"id": "dl_1", "status": "queued"}])
    t = iter(range(0, 1000, 3))
    with pytest.raises(TransientDownloadError):
        vidfetch.download(
            YT, tmp_path, s, client=client, sleep=lambda _s: None, clock=lambda: next(t)
        )


def test_file_size_limit(tmp_path):
    client, _ = fake_api([DONE])
    with pytest.raises(DownloadError):
        vidfetch._fetch_file(client, "https://cdn.example/f.mp4", tmp_path, max_bytes=100)
    assert not (tmp_path / "source.mp4.part").exists()
    assert not (tmp_path / "source.mp4").exists()


def test_non_youtube_skips_vidfetch(tmp_path, monkeypatch):
    s = settings(monkeypatch)
    monkeypatch.setattr(vidfetch, "download", lambda *a, **k: pytest.fail("skal ikke brukes"))
    monkeypatch.setattr(
        "core.ingest._download_with_ytdlp",
        lambda url, dest_dir, settings, *, ydl_factory=None: "ytdlp",
    )
    assert download_url("https://vimeo.com/1", tmp_path, s) == "ytdlp"
