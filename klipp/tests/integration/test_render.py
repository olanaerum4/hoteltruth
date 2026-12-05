import json
import subprocess

import pytest

from core.errors import RenderError
from core.probe import probe
from core.render.render import ClipSpec, render_clip, render_clips
from core.transcribe.fake import fake_transcript

pytestmark = pytest.mark.integration


def _stream_info(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return json.loads(out)


def test_render_clip_in_path_with_space_and_apostrophe(sample_video, tmp_path, settings):
    job_dir = tmp_path / "Ola's klipp mappe" / "jobs" / ("a" * 32)
    words = fake_transcript(60).words
    res = render_clip(
        sample_video,
        job_dir,
        ClipSpec(1, 10.0, 16.0, "bold"),
        words,
        src_size=(640, 360),
        settings=settings,
    )
    assert res.error is None
    info = _stream_info(res.video)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert (v["width"], v["height"]) == (1080, 1920)
    assert v["pix_fmt"] == "yuv420p"
    assert a["codec_name"] == "aac"
    assert float(info["format"]["duration"]) == pytest.approx(6.0, abs=0.15)
    assert res.thumbnail.exists() and res.thumbnail.stat().st_size > 1000
    assert (job_dir / "subs" / "clip_01_bold.ass").exists()
    assert not list((job_dir / "clips").glob(".*tmp*"))


def test_subtitles_are_burned_in(sample_video, tmp_path, settings):
    """Sammenligner et bilde med og uten undertekster – de skal være forskjellige der teksten står."""
    job_dir = tmp_path / "job"
    words = fake_transcript(60).words
    with_subs = render_clip(
        sample_video,
        job_dir,
        ClipSpec(1, 10.0, 14.0, "bold"),
        words,
        src_size=(640, 360),
        settings=settings,
    )
    without = render_clip(
        sample_video,
        tmp_path / "job2",
        ClipSpec(1, 10.0, 14.0, "bold"),
        [],
        src_size=(640, 360),
        settings=settings,
    )

    def frame(path):
        return subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                "1.0",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-vf",
                "crop=1080:500:0:900,scale=108:50",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "gray",
                "-",
            ],
            capture_output=True,
            check=True,
        ).stdout

    a, b = frame(with_subs.video), frame(without.video)
    diff = sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)
    assert diff > 3, f"forventet synlige undertekster, gjennomsnittlig forskjell {diff:.2f}"


def test_render_clips_parallel_and_partial_failure(sample_video, tmp_path, settings):
    words = fake_transcript(60).words
    specs = [
        ClipSpec(1, 5.0, 10.0, "clean"),
        ClipSpec(2, 20.0, 25.0, "karaoke"),
        ClipSpec(3, 30.0, 35.0, "bold"),
    ]
    done = []
    results = render_clips(
        sample_video,
        tmp_path / "j",
        specs,
        words,
        src_size=(640, 360),
        settings=settings,
        on_done=done.append,
    )
    assert [r.index for r in results] == [1, 2, 3]
    assert all(r.error is None for r in results)
    assert len(done) == 3
    for r in results:
        assert probe(r.video).display_size == (1080, 1920)

    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"nope")
    with pytest.raises(RenderError, match="alle"):
        render_clips(bad, tmp_path / "k", specs[:2], words, src_size=(640, 360), settings=settings)


def test_rerender_is_idempotent(sample_video, tmp_path, settings):
    words = fake_transcript(60).words
    job_dir = tmp_path / "j"
    r1 = render_clip(
        sample_video,
        job_dir,
        ClipSpec(1, 5.0, 10.0, "bold"),
        words,
        src_size=(640, 360),
        settings=settings,
    )
    r2 = render_clip(
        sample_video,
        job_dir,
        ClipSpec(1, 5.0, 10.0, "clean"),
        words,
        src_size=(640, 360),
        settings=settings,
    )
    assert r1.video == r2.video
    assert sorted(p.name for p in (job_dir / "clips").iterdir()) == ["clip_01.mp4"]
