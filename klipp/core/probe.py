"""ffprobe: kjøring og parsing av metadata."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core import ffmpeg
from core.errors import InputValidationError


@dataclass(frozen=True)
class MediaInfo:
    duration: float
    width: int
    height: int
    has_audio: bool
    video_codec: str
    format_name: str
    fps: float
    rotation: int = 0

    @property
    def display_size(self) -> tuple[int, int]:
        """Bredde/høyde etter rotasjon (telefonvideoer lagres ofte rotert)."""
        if self.rotation % 180:
            return self.height, self.width
        return self.width, self.height


def _fps(rate: str | None) -> float:
    if not rate or rate in {"0/0", "0"}:
        return 0.0
    num, _, den = rate.partition("/")
    try:
        return float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


def _rotation(stream: dict[str, Any]) -> int:
    tags = stream.get("tags") or {}
    if "rotate" in tags:
        try:
            return int(tags["rotate"]) % 360
        except ValueError:
            return 0
    for side in stream.get("side_data_list") or []:
        if "rotation" in side:
            try:
                return int(float(side["rotation"])) % 360
            except (TypeError, ValueError):
                return 0
    return 0


def parse_ffprobe(raw: str | dict[str, Any]) -> MediaInfo:
    """Parser `ffprobe -print_format json -show_format -show_streams`."""
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as exc:
        raise InputValidationError(
            "ffprobe ga ugyldig JSON", user_message="The file is not a valid video."
        ) from exc
    streams = data.get("streams") or []
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video"
            and not (s.get("disposition") or {}).get("attached_pic")
        ),
        None,
    )
    if video is None:
        raise InputValidationError("ingen videostrøm", user_message="The file contains no video.")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    fmt = data.get("format") or {}
    duration_raw = fmt.get("duration") or video.get("duration")
    try:
        duration = float(duration_raw)
    except (TypeError, ValueError) as exc:
        raise InputValidationError(
            "ukjent varighet", user_message="Couldn't read the video's duration."
        ) from exc
    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    if width <= 0 or height <= 0:
        raise InputValidationError(
            "ugyldig oppløsning", user_message="The video has an invalid resolution."
        )
    return MediaInfo(
        duration=duration,
        width=width,
        height=height,
        has_audio=has_audio,
        video_codec=str(video.get("codec_name") or "unknown"),
        format_name=str(fmt.get("format_name") or "unknown"),
        fps=_fps(video.get("avg_frame_rate")) or _fps(video.get("r_frame_rate")),
        rotation=_rotation(video),
    )


def probe(path: Path, *, timeout: float = 60) -> MediaInfo:
    proc = ffmpeg.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        timeout=timeout,
        error_cls=InputValidationError,
    )
    return parse_ffprobe(proc.stdout)


def validate_media(info: MediaInfo, *, min_seconds: float, max_seconds: float) -> None:
    if not info.has_audio:
        raise InputValidationError(
            "mangler lyd", user_message="The video has no audio track, so it cannot be transcribed."
        )
    if info.duration < min_seconds:
        raise InputValidationError(
            "for kort", user_message=f"The video is too short (minimum {int(min_seconds)} seconds)."
        )
    if info.duration > max_seconds:
        raise InputValidationError(
            "for lang",
            user_message=f"The video is too long (maximum {int(max_seconds // 60)} minutes).",
        )


def probe_duration(path: Path, *, timeout: float = 60) -> float:
    """Varighet for en vilkårlig mediefil (også ren lyd)."""
    proc = ffmpeg.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            path,
        ],
        timeout=timeout,
        error_cls=InputValidationError,
    )
    try:
        return float(proc.stdout.strip())
    except ValueError as exc:
        raise InputValidationError("ukjent varighet") from exc
