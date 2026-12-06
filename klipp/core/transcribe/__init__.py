from __future__ import annotations

from core.config import Settings
from core.transcribe.base import Segment, Transcriber, Transcript, Word

__all__ = ["Segment", "Transcriber", "Transcript", "Word", "get_transcriber"]


def get_transcriber(settings: Settings) -> Transcriber:
    if settings.transcriber_backend == "fake":
        from core.transcribe.fake import FakeTranscriber

        return FakeTranscriber()
    from core.transcribe.whisper import FasterWhisperTranscriber

    return FasterWhisperTranscriber(
        model=settings.whisper_model,
        device=settings.whisper_device,
        compute_type=settings.whisper_compute_type,
        language=settings.whisper_language,
        keep_loaded=settings.whisper_keep_loaded,
    )
