"""Tidslinje for et klipp: hvilke deler av kilden som beholdes, og hvordan tid mappes.

Uten tekstredigering er det ett segment (hele klippet). Når brukeren sletter ord,
blir klippet flere segmenter som limes sammen. Alt som plasseres i tid
(undertekster, ansiktssporing, B-roll, emojier) mappes fra kildetid til utdatatid her.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from core.transcribe.base import Word

MIN_SEGMENT = 0.12


@dataclass(frozen=True)
class Timeline:
    """Segmentene er (start, slutt) i kildetid, sortert og uten overlapp."""

    segments: tuple[tuple[float, float], ...]

    @classmethod
    def single(cls, start: float, end: float) -> Timeline:
        return cls(((start, end),))

    @classmethod
    def with_cuts(cls, start: float, end: float, cuts: Sequence[tuple[float, float]]) -> Timeline:
        """Fjerner `cuts` (kildetid) fra [start, end]. Små rester slås bort."""
        keep: list[tuple[float, float]] = []
        cur = start
        for a, b in sorted((max(start, a), min(end, b)) for a, b in cuts):
            if b <= a:
                continue
            if a - cur >= MIN_SEGMENT:
                keep.append((cur, a))
            cur = max(cur, b)
        if end - cur >= MIN_SEGMENT:
            keep.append((cur, end))
        if not keep:
            raise ValueError("alt innhold i klippet er fjernet")
        return cls(tuple(keep))

    @property
    def start(self) -> float:
        return self.segments[0][0]

    @property
    def end(self) -> float:
        return self.segments[-1][1]

    @property
    def duration(self) -> float:
        return sum(b - a for a, b in self.segments)

    @property
    def is_simple(self) -> bool:
        return len(self.segments) == 1

    def to_output(self, t: float) -> float | None:
        """Kildetid → utdatatid, eller None hvis tidspunktet er kuttet bort."""
        offset = 0.0
        for a, b in self.segments:
            if a - 1e-6 <= t <= b + 1e-6:
                return round(offset + min(max(t, a), b) - a, 3)
            offset += b - a
        return None

    def to_output_clamped(self, t: float) -> float:
        """Som `to_output`, men et kuttet tidspunkt flyttes til starten av neste segment."""
        offset = 0.0
        for a, b in self.segments:
            if t < a:
                return round(offset, 3)
            if t <= b:
                return round(offset + t - a, 3)
            offset += b - a
        return round(offset, 3)

    def map_words(self, words: Sequence[Word]) -> list[Word]:
        """Ord som overlever kuttene, med tider i utdatatid."""
        return [w for _, w in self.map_words_indexed(words)]

    def map_words_indexed(self, words: Sequence[Word]) -> list[tuple[int, Word]]:
        """Som `map_words`, men med indeksen til ordet i `words`."""
        out: list[tuple[int, Word]] = []
        for i, w in enumerate(words):
            mid = (w.start + w.end) / 2
            if self.to_output(mid) is None:
                continue
            s = self.to_output_clamped(w.start)
            e = self.to_output_clamped(w.end)
            if e - s < 0.05:
                e = s + 0.05
            out.append((i, Word(w.text, s, e, w.probability)))
        return out


def cuts_for_removed_words(
    words: Sequence[Word], removed: Sequence[int], *, clip_start: float, clip_end: float
) -> list[tuple[float, float]]:
    """Gjør slettede ord (indekser i `words`) om til kutt i kildetid.

    Sammenhengende slettede ord blir ett kutt. Kuttet går til midten av pausene
    rundt ordene, så ingen stavelser fra nabo-ordene klippes bort.
    """
    gone = sorted({i for i in removed if 0 <= i < len(words)})
    groups: list[list[int]] = []
    for i in gone:
        if groups and i == groups[-1][-1] + 1:
            groups[-1].append(i)
        else:
            groups.append([i])
    cuts: list[tuple[float, float]] = []
    for g in groups:
        first, last = words[g[0]], words[g[-1]]
        start = (words[g[0] - 1].end + first.start) / 2 if g[0] > 0 else clip_start
        end = (last.end + words[g[-1] + 1].start) / 2 if g[-1] + 1 < len(words) else clip_end
        cuts.append((round(start, 3), round(end, 3)))
    return cuts
