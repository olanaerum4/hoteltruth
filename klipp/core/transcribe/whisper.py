"""Transkribering med faster-whisper (ordtidsstempler)."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

from core.errors import TranscriptionError
from core.transcribe.base import Segment, Transcript, Word, normalize_words

log = logging.getLogger("klipp.transcribe")
_models: dict[tuple[str, str, str], Any] = {}
_lock = threading.Lock()


def _load_model(name: str, device: str, compute_type: str) -> Any:
    key = (name, device, compute_type)
    with _lock:
        if key not in _models:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:  # pragma: no cover
                raise TranscriptionError(
                    "faster-whisper er ikke installert (uv sync --extra whisper)"
                ) from exc
            log.info("loading whisper model", extra={"model": name, "device": device})
            _models[key] = WhisperModel(name, device=device, compute_type=compute_type)
        return _models[key]


class FasterWhisperTranscriber:
    def __init__(
        self,
        model: str = "small",
        device: str = "auto",
        compute_type: str = "int8",
        language: str | None = None,
        loader: Any = None,
    ) -> None:
        self.model_name = model
        self.device = device
        self.compute_type = compute_type
        self.language = language
        self._loader = loader or _load_model

    def transcribe(self, audio_path: Path) -> Transcript:
        model = self._loader(self.model_name, self.device, self.compute_type)
        try:
            segments_iter, info = model.transcribe(
                str(audio_path),
                language=self.language,
                word_timestamps=True,
                vad_filter=True,
                beam_size=5,
                condition_on_previous_text=False,
            )
            segments: list[Segment] = []
            for seg in segments_iter:
                words = normalize_words(
                    [
                        Word(
                            text=w.word,
                            start=float(w.start),
                            end=float(w.end),
                            probability=float(w.probability),
                        )
                        for w in (seg.words or [])
                    ]
                )
                if not words:
                    continue
                segments.append(
                    Segment(
                        start=words[0].start, end=words[-1].end, text=seg.text.strip(), words=words
                    )
                )
        except TranscriptionError:
            raise
        except Exception as exc:
            raise TranscriptionError(f"whisper feilet: {exc}") from exc
        if not segments:
            raise TranscriptionError(
                "ingen tale funnet",
                user_message="No speech was found in the video, so there is nothing to clip.",
            )
        return Transcript(
            language=str(info.language), duration=float(info.duration), segments=segments
        )
