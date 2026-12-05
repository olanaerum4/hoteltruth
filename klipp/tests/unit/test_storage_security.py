import pytest

from api.ratelimit import SlidingWindowRateLimiter
from core.errors import InputValidationError, StorageError
from core.security import sanitize_filename, sign_key, verify_signature
from core.storage import LocalStorage, atomic_path, atomic_write_text

JOB = "a" * 32
KEY = f"jobs/{JOB}/clips/clip_01.mp4"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\me\\My Video.mp4", "My_Video.mp4"),
        ("Søt kåre's video!.mov", "Sot_kare_s_video_.mov"),
        ("...", "video"),
        ("", "video"),
        ("$(rm -rf).mp4", "rm_-rf_.mp4"),
    ],
)
def test_sanitize_filename(raw, expected):
    assert sanitize_filename(raw) == expected


def test_sanitize_truncates_keeping_extension():
    out = sanitize_filename("a" * 200 + ".mp4")
    assert len(out) == 80 and out.endswith(".mp4")
    assert len(sanitize_filename("b" * 200)) == 80


def test_sign_and_verify():
    p = sign_key("secret", KEY, 60, now=1000)
    assert verify_signature("secret", p["k"], p["e"], p["s"], now=1030)
    assert not verify_signature("secret", p["k"], p["e"], p["s"], now=1100)  # utløpt
    assert not verify_signature("other", p["k"], p["e"], p["s"], now=1030)
    assert not verify_signature("secret", KEY.replace("01", "02"), p["e"], p["s"], now=1030)
    assert not verify_signature("secret", p["k"], "abc", p["s"], now=1030)
    assert not verify_signature("secret", f"jobs/{JOB}/source.mp4", p["e"], p["s"], now=1030)


@pytest.mark.parametrize(
    "key", ["../secret", f"jobs/{JOB}/source.mp4", f"jobs/{JOB}/clips/../../x.mp4", "/etc/passwd"]
)
def test_sign_rejects_unservable(key):
    with pytest.raises(InputValidationError):
        sign_key("s", key, 60)


def test_local_storage(tmp_path):
    st = LocalStorage(tmp_path / "root")
    d = st.job_dir(JOB)
    assert d.is_dir()
    f = d / "clips" / "x.mp4"
    atomic_write_text(f, "hei")
    assert st.key_for(f) == f"jobs/{JOB}/clips/x.mp4"
    assert st.exists(f"jobs/{JOB}/clips/x.mp4")
    st.delete_job(JOB)
    assert not d.exists()


@pytest.mark.parametrize("key", ["", "/abs", "..\\x", "../outside", "a/../../b", "nul\x00"])
def test_storage_rejects_traversal(tmp_path, key):
    with pytest.raises(StorageError):
        LocalStorage(tmp_path).path(key)


def test_storage_rejects_bad_job_id(tmp_path):
    with pytest.raises(StorageError):
        LocalStorage(tmp_path).job_dir("../x")


def test_atomic_path_cleans_up_on_error(tmp_path):
    final = tmp_path / "out.txt"
    with pytest.raises(RuntimeError), atomic_path(final) as tmp:
        tmp.write_text("halv")
        raise RuntimeError
    assert not final.exists()
    assert list(tmp_path.iterdir()) == []


def test_rate_limiter():
    rl = SlidingWindowRateLimiter(2, 10)
    assert rl.hit("ip", now=0) is None
    assert rl.hit("ip", now=1) is None
    assert rl.hit("ip", now=2) == pytest.approx(8)
    assert rl.hit("other", now=2) is None
    assert rl.hit("ip", now=10.5) is None


def test_rate_limiter_gc():
    rl = SlidingWindowRateLimiter(1, 1)
    for i in range(10_001):
        rl.hit(f"k{i}", now=0)
    rl.hit("late", now=5)
    assert len(rl._hits) < 10
