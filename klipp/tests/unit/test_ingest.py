import asyncio
from pathlib import Path

import pytest

from core.config import Settings
from core.errors import DownloadError, InputValidationError, TransientDownloadError
from core.ingest import (
    check_video_mime,
    download_url,
    find_source,
    save_stream,
    upload_extension,
    validate_url,
)

MP4_HEAD = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64
PNG_HEAD = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_mime_accepts_mp4_and_rejects_png():
    assert check_video_mime(MP4_HEAD) == "video/mp4"
    with pytest.raises(InputValidationError, match="avvist"):
        check_video_mime(PNG_HEAD)
    with pytest.raises(InputValidationError):
        check_video_mime(b"just text pretending to be .mp4")


def test_upload_extension():
    assert upload_extension("x.weird", "video/quicktime") == ".mov"
    assert upload_extension(None, "video/webm") == ".webm"


async def _agen(chunks):
    for c in chunks:
        yield c


def test_save_stream_ok(tmp_path):
    dest = tmp_path / "source.mp4"
    n = asyncio.run(save_stream(_agen([MP4_HEAD[:10], b"", MP4_HEAD[10:]]), dest, 1000))
    assert n == len(MP4_HEAD) and dest.read_bytes() == MP4_HEAD


def test_save_stream_too_large(tmp_path):
    dest = tmp_path / "source.mp4"
    with pytest.raises(InputValidationError, match="for stor"):
        asyncio.run(save_stream(_agen([MP4_HEAD, MP4_HEAD]), dest, len(MP4_HEAD) + 5))
    assert not dest.exists() and list(tmp_path.iterdir()) == []


def test_save_stream_empty_and_wrong_type(tmp_path):
    with pytest.raises(InputValidationError, match="tom"):
        asyncio.run(save_stream(_agen([]), tmp_path / "a.mp4", 100))
    with pytest.raises(InputValidationError):
        asyncio.run(save_stream(_agen([PNG_HEAD]), tmp_path / "b.mp4", 1000))
    assert list(tmp_path.iterdir()) == []


def public(_host):
    return ["93.184.216.34"]


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/x",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://",
        "https://u:p@example.com/v",
        "https://x.com/" + "a" * 3000,
    ],
)
def test_validate_url_rejects(url):
    with pytest.raises(InputValidationError):
        validate_url(url, resolver=public)


@pytest.mark.parametrize(
    "ip", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "::1", "192.168.1.1", "fd00::1"]
)
def test_validate_url_blocks_private(ip):
    with pytest.raises(InputValidationError, match="ikke-offentlig"):
        validate_url("https://internal.example/v", resolver=lambda h: [ip])


def test_validate_url_ok_and_dns_error():
    assert (
        validate_url("  https://www.youtube.com/watch?v=abc ", resolver=public)
        == "https://www.youtube.com/watch?v=abc"
    )

    def boom(_):
        raise OSError("nx")

    with pytest.raises(InputValidationError, match="DNS"):
        validate_url("https://nope.invalid", resolver=boom)


class FakeYDL:
    behaviour = "ok"
    last_opts: dict = {}

    def __init__(self, opts):
        FakeYDL.last_opts = opts
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download):
        b = FakeYDL.behaviour
        if b == "long":
            reason = self.opts["match_filter"]({"duration": 10**6})
            raise RuntimeError(f"ERROR: {reason}")
        if b == "live":
            assert self.opts["match_filter"]({"is_live": True})
            return {"title": "live", "is_live": True}
        if b == "timeout":
            raise RuntimeError("Read timed out")
        if b == "404":
            raise RuntimeError("HTTP Error 404: Not Found")
        if b == "bot":
            raise RuntimeError(
                "ERROR: [youtube] abc: Sign in to confirm you\u2019re not a bot. Use --cookies"
            )
        if b == "none":
            return None
        out = Path(self.opts["outtmpl"].replace("%(ext)s", "webm"))
        out.write_bytes(b"x" * 100)
        out.with_suffix(".part").write_bytes(b"y")
        return {"title": "Min video", "duration": 30}


@pytest.fixture
def s(tmp_path):
    return Settings(_env_file=None, max_video_seconds=600)


def test_download_ok(tmp_path, s):
    FakeYDL.behaviour = "ok"
    res = download_url("https://example.com/v", tmp_path, s, ydl_factory=FakeYDL)
    assert res.path == tmp_path / "source.webm" and res.path.exists()
    assert res.title == "Min video"
    assert not (tmp_path / ".download").exists()
    assert FakeYDL.last_opts["noplaylist"] is True
    assert FakeYDL.last_opts["match_filter"]({"duration": 30}) is None
    assert find_source(tmp_path) == res.path


@pytest.mark.parametrize(
    "behaviour,exc,msg",
    [
        ("long", DownloadError, "too long"),
        ("live", DownloadError, "Live streams"),
        ("timeout", TransientDownloadError, "download"),
        ("404", DownloadError, "download"),
        ("bot", DownloadError, "upload the file"),
        ("none", DownloadError, "download"),
    ],
)
def test_download_errors(tmp_path, s, behaviour, exc, msg):
    FakeYDL.behaviour = behaviour
    with pytest.raises(exc) as ei:
        download_url("https://example.com/v", tmp_path, s, ydl_factory=FakeYDL)
    assert type(ei.value) is exc
    assert msg in ei.value.user_message


def test_find_source_none(tmp_path):
    assert find_source(tmp_path) is None


def test_download_uses_proxy_and_hides_it(tmp_path, monkeypatch):
    monkeypatch.setenv("YTDLP_PROXY", "http://user:hemmelig@proxy.example:8000")
    monkeypatch.setenv("YTDLP_MAX_HEIGHT", "720")
    from core.config import Settings

    s = Settings(_env_file=None)
    proxy = "http://user:hemmelig@proxy.example:8000"

    class ProxyYDL(FakeYDL):
        def extract_info(self, url, download):
            raise RuntimeError(f"Unable to connect to {proxy}: Sign in to confirm you're not a bot")

    with pytest.raises(DownloadError) as ei:
        download_url("https://example.com/v", tmp_path, s, ydl_factory=ProxyYDL)
    assert FakeYDL.last_opts["proxy"] == proxy
    assert "height<=720" in FakeYDL.last_opts["format"]
    assert "hemmelig" not in str(ei.value) and "hemmelig" not in repr(ei.value)
    assert ei.value.__cause__ is None
    assert "upload the file" in ei.value.user_message
    assert "hemmelig" not in repr(s)


def test_download_uses_cookies_and_removes_them(tmp_path, monkeypatch):
    import base64

    raw = ".youtube.com\tTRUE\t/\tTRUE\t0\tSID\themmelig"
    seen = {}

    class CookieYDL(FakeYDL):
        def extract_info(self, url, download):
            path = Path(self.opts["cookiefile"])
            seen["path"] = path
            seen["text"] = path.read_text()
            seen["mode"] = path.stat().st_mode & 0o777
            return super().extract_info(url, download)

    from core.config import Settings

    for value in (raw, base64.b64encode(raw.encode()).decode()):
        monkeypatch.setenv("YTDLP_COOKIES", value)
        s = Settings(_env_file=None)
        FakeYDL.behaviour = "ok"
        download_url("https://example.com/v", tmp_path / value[:4], s, ydl_factory=CookieYDL)
        assert seen["text"].startswith("# Netscape HTTP Cookie File")
        assert "SID\themmelig" in seen["text"]
        assert seen["mode"] == 0o600
        assert not seen["path"].exists()
        assert "hemmelig" not in repr(s)
