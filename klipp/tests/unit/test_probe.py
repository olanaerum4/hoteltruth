import json
from pathlib import Path

import pytest

from core.errors import InputValidationError
from core.probe import MediaInfo, parse_ffprobe, validate_media

FIX = Path(__file__).parent.parent / "fixtures"


def test_parse_landscape():
    info = parse_ffprobe((FIX / "ffprobe_landscape.json").read_text())
    assert info.duration == pytest.approx(125.458)
    assert (info.width, info.height) == (1920, 1080)
    assert info.has_audio
    assert info.video_codec == "h264"
    assert info.fps == pytest.approx(29.97, abs=0.01)
    assert info.rotation == 0
    assert info.display_size == (1920, 1080)


def test_parse_rotated_skips_cover_art():
    info = parse_ffprobe((FIX / "ffprobe_phone_rotated.json").read_text())
    assert info.video_codec == "hevc"
    assert info.rotation == 270
    assert info.display_size == (1080, 1920)
    assert info.fps == 60


def test_rotate_tag():
    data = json.loads((FIX / "ffprobe_landscape.json").read_text())
    data["streams"][0]["tags"] = {"rotate": "90"}
    assert parse_ffprobe(data).display_size == (1080, 1920)
    data["streams"][0]["tags"] = {"rotate": "abc"}
    assert parse_ffprobe(data).rotation == 0
    data["streams"][0].pop("tags")
    data["streams"][0]["side_data_list"] = [{"rotation": "bad"}]
    assert parse_ffprobe(data).rotation == 0


@pytest.mark.parametrize(
    "mutate,msg",
    [
        (
            lambda d: d.update(streams=[s for s in d["streams"] if s["codec_type"] != "video"]),
            "no video",
        ),
        (lambda d: (d["format"].pop("duration"), d["streams"][0].pop("duration")), "duration"),
        (lambda d: d["streams"][0].update(width=0), "resolution"),
    ],
)
def test_parse_errors(mutate, msg):
    data = json.loads((FIX / "ffprobe_landscape.json").read_text())
    mutate(data)
    with pytest.raises(InputValidationError) as ei:
        parse_ffprobe(data)
    assert msg in ei.value.user_message


def test_invalid_json():
    with pytest.raises(InputValidationError):
        parse_ffprobe("{not json")


def test_fps_edge_cases():
    data = json.loads((FIX / "ffprobe_landscape.json").read_text())
    data["streams"][0]["avg_frame_rate"] = "1/0"
    data["streams"][0]["r_frame_rate"] = "x/y"
    assert parse_ffprobe(data).fps == 0.0


def _info(**kw):
    base = dict(
        duration=100,
        width=1920,
        height=1080,
        has_audio=True,
        video_codec="h264",
        format_name="mp4",
        fps=30,
    )
    base.update(kw)
    return MediaInfo(**base)


def test_validate_media():
    validate_media(_info(), min_seconds=10, max_seconds=200)
    with pytest.raises(InputValidationError, match="mangler lyd"):
        validate_media(_info(has_audio=False), min_seconds=10, max_seconds=200)
    with pytest.raises(InputValidationError) as e:
        validate_media(_info(duration=5), min_seconds=10, max_seconds=200)
    assert "too short" in e.value.user_message
    with pytest.raises(InputValidationError) as e:
        validate_media(_info(duration=500), min_seconds=10, max_seconds=200)
    assert "too long" in e.value.user_message
