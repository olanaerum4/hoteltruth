"""Transkribering med faster-whisper (ordtidsstempler)."""

from __future__ import annotations

import logging
import threading
import wave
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


def release_models() -> None:
    """Fjerner innlastede modeller fra minnet (brukes på servere med lite minne)."""
    import gc

    with _lock:
        _models.clear()
    gc.collect()


def load_wav_16k_mono(path: Path) -> Any:
    """Leser en 16 kHz mono 16-bit WAV (laget av extract_audio) som float32 i [-1, 1].

    Vi gir Whisper lyden direkte i stedet for filstien, så vi ikke er avhengige
    av at PyAV-versjonen passer med faster-whisper (PyAV 19 fjernet en innstilling
    faster-whisper 1.2 bruker).
    """
    import numpy as np

    with wave.open(str(path), "rb") as w:
        if w.getframerate() != 16000 or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise TranscriptionError(
                f"uventet lydformat: {w.getframerate()} Hz, "
                f"{w.getnchannels()} kanaler, {w.getsampwidth() * 8} bit"
            )
        frames = w.readframes(w.getnframes())
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0


class FasterWhisperTranscriber:
    def __init__(
        self,
        model: str = "small",
        device: str = "auto",
        compute_type: str = "int8",
        language: str | None = None,
        loader: Any = None,
        keep_loaded: bool = True,
    ) -> None:
        self.model_name = model
        self.device = device
        self.compute_type = compute_type
        self.language = language
        self._loader = loader or _load_model
        self.keep_loaded = keep_loaded

    def transcribe(self, audio_path: Path) -> Transcript:
        try:
            return self._transcribe(audio_path)
        finally:
            if not self.keep_loaded:
                release_models()

    def _transcribe(self, audio_path: Path) -> Transcript:
        model = self._loader(self.model_name, self.device, self.compute_type)
        try:
            segments_iter, info = model.transcribe(
                load_wav_16k_mono(audio_path),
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
