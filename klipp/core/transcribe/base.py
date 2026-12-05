"""Datamodell for transkripsjoner og grensesnittet for transkribering."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    probability: float = 1.0


@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


@dataclass
class Transcript:
    language: str
    duration: float
    segments: list[Segment]

    @property
    def words(self) -> list[Word]:
        return [w for s in self.segments for w in s.words]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transcript:
        return cls(
            language=data["language"],
            duration=float(data["duration"]),
            segments=[
                Segment(
                    start=float(s["start"]),
                    end=float(s["end"]),
                    text=s["text"],
                    words=[Word(**w) for w in s.get("words", [])],
                )
                for s in data["segments"]
            ],
        )

    @classmethod
    def load(cls, path: Path) -> Transcript:
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


def normalize_words(words: list[Word]) -> list[Word]:
    """Sorterer, fjerner tomme ord og sørger for at tidene er monotone og ikke-overlappende."""
    out: list[Word] = []
    for w in sorted(words, key=lambda w: (w.start, w.end)):
        text = w.text.strip()
        if not text:
            continue
        start = max(w.start, out[-1].end if out else 0.0)
        end = max(w.end, start)
        out.append(
            Word(text=text, start=round(start, 3), end=round(end, 3), probability=w.probability)
        )
    return out


class Transcriber(Protocol):
    def transcribe(self, audio_path: Path) -> Transcript: ...
