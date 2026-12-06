"""Validering av LLM-output og snapping av tidsstempler til ordgrenser."""

from __future__ import annotations

import bisect
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from core.llm.chunking import Line, ends_sentence
from core.transcribe.base import Word

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start_line": {"type": "integer"},
                    "end_line": {"type": "integer"},
                    "title": {"type": "string"},
                    "hook": {"type": "string"},
                    "score": {"type": "number"},
                    "reason": {"type": "string"},
                },
                "required": ["start_line", "end_line", "title", "hook", "score", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["clips"],
    "additionalProperties": False,
}


class ClipCandidate(BaseModel):
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    title: str = Field(min_length=1)
    hook: str = Field(min_length=1)
    score: float = Field(ge=0, le=100)
    reason: str = ""

    @field_validator("title", "hook", "reason")
    @classmethod
    def _strip(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("title")
    @classmethod
    def _title_len(cls, v: str) -> str:
        return v if len(v) <= 80 else v[:79].rstrip() + "…"


class ClipList(BaseModel):
    clips: list[Any]


@dataclass(frozen=True)
class Moment:
    start: float
    end: float
    title: str
    hook: str
    score: float
    reason: str

    @property
    def duration(self) -> float:
        return self.end - self.start

    def to_dict(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "end": self.end,
            "title": self.title,
            "hook": self.hook,
            "score": self.score,
            "reason": self.reason,
        }


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.M)


def extract_json(text: str) -> Any:
    """Finner JSON-objektet i svaret (tåler kodegjerder og tekst rundt)."""
    cleaned = _FENCE.sub("", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found in the answer")
    return json.loads(cleaned[start : end + 1])


class WordIndex:
    """Raskt oppslag av nærmeste ordgrense."""

    def __init__(self, words: list[Word]) -> None:
        self.words = words
        self.starts = [w.start for w in words]
        self.ends = [w.end for w in words]

    def nearest_start(self, t: float) -> int:
        return _nearest(self.starts, t)

    def nearest_end(self, t: float) -> int:
        return _nearest(self.ends, t)


def _nearest(values: list[float], t: float) -> int:
    i = bisect.bisect_left(values, t)
    if i == 0:
        return 0
    if i == len(values):
        return len(values) - 1
    return i if values[i] - t < t - values[i - 1] else i - 1


def snap_moment(
    start: float,
    end: float,
    index: WordIndex,
    *,
    min_seconds: float,
    max_seconds: float,
    tolerance: float = 1.5,
) -> tuple[float, float] | str:
    """Snapper til nærmeste ord-start/-slutt og håndhever varighetsgrensene.

    Returnerer (start, end) eller en feilmelding som kan sendes tilbake til modellen.
    """
    words = index.words
    si = index.nearest_start(start)
    ei = index.nearest_end(end)
    if abs(words[si].start - start) > tolerance:
        return f"start {start:.2f} does not match a word boundary in the transcript (closest is {words[si].start:.2f})"
    if abs(words[ei].end - end) > tolerance:
        return f"end {end:.2f} does not match a word boundary in the transcript (closest is {words[ei].end:.2f})"
    if ei < si:
        return f"end {end:.2f} comes before start {start:.2f}"
    s = words[si].start
    # For langt: kutt slutten tilbake, helst på en setningsslutt.
    if words[ei].end - s > max_seconds:
        candidates = [
            k for k in range(si, ei + 1) if min_seconds <= words[k].end - s <= max_seconds
        ]
        if not candidates:
            return f"clip {start:.2f}-{end:.2f} lasts {end - start:.1f}s but must last {min_seconds:g}-{max_seconds:g}s"
        sentence = [k for k in candidates if ends_sentence(words[k])]
        ei = (sentence or candidates)[-1]
    duration = words[ei].end - s
    if duration < min_seconds:
        return f"clip {start:.2f}-{end:.2f} lasts {duration:.1f}s but must last at least {min_seconds:g}s"
    return round(s, 3), round(words[ei].end, 3)


def validate_response(
    text: str,
    *,
    lines: Sequence[Line],
    min_seconds: float,
    max_seconds: float,
) -> tuple[list[Moment], list[str]]:
    """Returnerer gyldige øyeblikk og en liste med feil (tom hvis alt var gyldig).

    Modellen svarer med linje-ID-er. De slås opp her og blir til eksakte ordgrenser.
    """
    errors: list[str] = []
    try:
        raw = extract_json(text)
    except (ValueError, json.JSONDecodeError) as exc:
        return [], [
            f"The answer was not valid JSON ({exc}). Reply with JSON only, matching the schema."
        ]
    try:
        parsed = ClipList.model_validate(raw)
    except ValidationError:
        return [], ['The JSON must be an object with a "clips" field containing a list.']
    words = [w for line in lines for w in line.words]
    if not words:
        return [], ["The transcript contains no words."]
    by_id = {line.id: line for line in lines}
    first, last = lines[0].id, lines[-1].id
    index = WordIndex(words)
    moments: list[Moment] = []
    for i, item in enumerate(parsed.clips, start=1):
        try:
            c = ClipCandidate.model_validate(item)
        except ValidationError as exc:
            fields = ", ".join(".".join(str(p) for p in e["loc"]) or "clip" for e in exc.errors())
            errors.append(f"Clip {i}: invalid fields ({fields}).")
            continue
        if c.end_line < c.start_line:
            errors.append(
                f"Clip {i}: end_line (L{c.end_line}) comes before start_line (L{c.start_line})."
            )
            continue
        missing = [n for n in (c.start_line, c.end_line) if n not in by_id]
        if missing:
            errors.append(
                f"Clip {i}: line L{missing[0]} is not in the transcript (use L{first}-L{last})."
            )
            continue
        start, end = by_id[c.start_line].start, by_id[c.end_line].end
        snapped = snap_moment(start, end, index, min_seconds=min_seconds, max_seconds=max_seconds)
        if isinstance(snapped, str):
            errors.append(f"Clip {i} (L{c.start_line}-L{c.end_line}): {snapped}.")
            continue
        s, e = snapped
        moment = Moment(start=s, end=e, title=c.title, hook=c.hook, score=c.score, reason=c.reason)
        if any(overlap_ratio(moment, m) > 0.5 for m in moments):
            errors.append(f"Clip {i}: overlaps with another clip.")
            continue
        moments.append(moment)
    return moments, errors


def overlap_ratio(a: Moment, b: Moment) -> float:
    inter = min(a.end, b.end) - max(a.start, b.start)
    if inter <= 0:
        return 0.0
    return inter / min(a.duration, b.duration)


def dedupe_and_rank(moments: list[Moment], *, count: int, max_overlap: float = 0.3) -> list[Moment]:
    """Sorterer etter score og fjerner klipp som overlapper mye med et bedre klipp."""
    chosen: list[Moment] = []
    for m in sorted(moments, key=lambda m: (-m.score, m.start)):
        if all(overlap_ratio(m, c) <= max_overlap for c in chosen):
            chosen.append(m)
        if len(chosen) >= count:
            break
    return chosen
