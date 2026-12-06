"""Deterministisk transkribering for tester og demo uten modell."""

from __future__ import annotations

import re
from pathlib import Path

from core.probe import probe_duration
from core.transcribe.base import Segment, Transcript, Word

DEFAULT_SCRIPT = (
    "Here is the one thing nobody tells you about learning to cook. "
    "You do not need expensive knives. You need one sharp knife and the patience to use it. "
    "When I started, I bought a whole set and used exactly one of them. "
    "The secret is salt. Salt your pasta water until it tastes like the sea. "
    "That single change made my food taste like a restaurant overnight. "
    "Now let me tell you a quick story. My grandmother never measured anything. "
    "She cooked by smell and by sound, and her bread was perfect every single time. "
    "So here is my practical tip. Taste your food at every step, not just at the end. "
    "If you remember one thing from this video, remember that. Taste as you go. "
    "Thanks for watching, and do not forget to subscribe for more cooking tips."
)


def fake_transcript(
    duration: float, script: str = DEFAULT_SCRIPT, language: str = "en"
) -> Transcript:
    """Fordeler ordene i manus jevnt over varigheten, med en liten pause mellom setninger."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", script) if s.strip()]
    n_words = sum(len(s.split()) for s in sentences)
    pause = 0.4
    usable = max(duration - 1.0 - pause * len(sentences), 1.0)
    slot = usable / max(n_words, 1)
    t = 0.5
    segments: list[Segment] = []
    for sentence in sentences:
        words: list[Word] = []
        for token in sentence.split():
            start, end = t, t + slot * 0.85
            words.append(Word(text=token, start=round(start, 3), end=round(end, 3)))
            t += slot
        segments.append(
            Segment(start=words[0].start, end=words[-1].end, text=sentence, words=words)
        )
        t += pause
    return Transcript(language=language, duration=duration, segments=segments)


class FakeTranscriber:
    def __init__(self, script: str = DEFAULT_SCRIPT) -> None:
        self.script = script

    def transcribe(self, audio_path: Path) -> Transcript:
        return fake_transcript(probe_duration(audio_path), self.script)
