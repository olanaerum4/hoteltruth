"""Ekte ansiktssporing (MediaPipe) og rendering med kutt, B-roll og bildeoverlegg."""

from __future__ import annotations

import json
import os
import subprocess

import pytest

from core.render import face
from core.render.render import ClipSpec, Overlay, plan_crop, render_clip
from core.render.timeline import Timeline
from core.transcribe.fake import fake_transcript

pytestmark = pytest.mark.integration


def _face_image():
    import matplotlib

    p = os.path.join(
        os.path.dirname(matplotlib.__file__), "mpl-data", "sample_data", "grace_hopper.jpg"
    )
    if not os.path.exists(p):
        pytest.skip("testbilde mangler")
    return p


@pytest.fixture(scope="module")
def moving_face_video(tmp_path_factory):
    """1280×720, 8 s: ansiktet står til venstre de første 4 s og til høyre etterpå."""
    out = tmp_path_factory.mktemp("face") / "face.mp4"
    img = _face_image()
    graph = (
        "color=c=gray:s=1280x720:d=8:r=25[bg];"
        "[1:v]scale=-2:420[f];"
        "[bg][f]overlay=x='if(lt(t,4),120,1280-120-w)':y=150[v]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-loop",
            "1",
            "-i",
            img,
            "-filter_complex",
            graph,
            "-map",
            "[v]",
            "-map",
            "0:a",
            "-t",
            "8",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(out),
        ],
        check=True,
    )
    return out


@pytest.fixture
def face_settings(settings, tmp_path):
    model = tmp_path / "models" / "face.tflite"
    try:
        face.ensure_face_model(model)
    except OSError as exc:
        pytest.skip(f"kunne ikke laste ned ansiktsmodellen: {exc}")
    face._detector_cache.clear()
    yield settings.model_copy(update={"crop_mode": "face", "face_model_path": model})
    face._detector_cache.clear()


def test_face_tracking_follows_the_speaker(moving_face_video, tmp_path, face_settings):
    spec = ClipSpec(1, 0.0, 8.0, "bold")
    crop = plan_crop(
        moving_face_video,
        tmp_path,
        spec,
        Timeline.single(0, 8),
        src_size=(1280, 720),
        settings=face_settings,
    )
    assert crop.width == 404
    assert len(crop.keyframes) == 2, crop.keyframes
    (t0, x0), (t1, x1) = crop.keyframes
    assert t0 == 0 and 3.0 <= t1 <= 5.5
    assert x0 < 400 and x1 > 700
    cache = json.loads((tmp_path / "face" / "clip_01.json").read_text())
    assert cache["range"] == [0.0, 8.0]

    # Andre gang brukes cachen (ingen detektor nødvendig)
    face._detector_cache[face_settings.face_model_path] = None
    again = plan_crop(
        moving_face_video,
        tmp_path,
        spec,
        Timeline.single(0, 8),
        src_size=(1280, 720),
        settings=face_settings,
    )
    assert again.keyframes == crop.keyframes


def test_render_with_face_crop_cuts_and_overlays(
    moving_face_video, sample_video, tmp_path, face_settings
):
    words = fake_transcript(8).words
    png = tmp_path / "dot.png"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=64x64",
            "-frames:v",
            "1",
            str(png),
        ],
        check=True,
    )
    res = render_clip(
        moving_face_video,
        tmp_path / "job",
        ClipSpec(1, 0.0, 8.0, "karaoke", cuts=((2.0, 3.0),)),
        words,
        src_size=(1280, 720),
        settings=face_settings,
        overlays=[
            Overlay(sample_video, 1.0, 2.5, "video"),
            Overlay(png, 0.5, 3.0, "image", x=500, y=300, width=128),
        ],
    )
    assert res.error is None
    info = json.loads(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(res.video),
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1080, 1920)
    assert float(info["format"]["duration"]) == pytest.approx(7.0, abs=0.2)
    assert any(s["codec_type"] == "audio" for s in info["streams"])
