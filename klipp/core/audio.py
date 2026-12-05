"""Lydekstraksjon til 16 kHz mono WAV (det whisper forventer)."""

from __future__ import annotations

from pathlib import Path

from core import ffmpeg
from core.errors import TranscriptionError
from core.storage import atomic_path


def extract_audio(src: Path, dest: Path, *, threads: int = 0, timeout: float = 1800) -> Path:
    with atomic_path(dest) as tmp:
        ffmpeg.run(
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-v",
                "error",
                "-threads",
                str(threads),
                "-i",
                src,
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                "-f",
                "wav",
                tmp,
            ],
            timeout=timeout,
            error_cls=TranscriptionError,
        )
    return dest
