"""Fra ord til tidsstemplede linjer, og fra linjer til vinduer (chunks) for LLM-et."""

from __future__ import annotations

from dataclasses import dataclass

from core.transcribe.base import Transcript, Word

SENTENCE_END = (".", "!", "?", "…", "。", "！", "？")


@dataclass(frozen=True)
class Line:
    start: float
    end: float
    text: str
    words: tuple[Word, ...]

    def render(self) -> str:
        return f"[{self.start:.2f}-{self.end:.2f}] {self.text}"


def ends_sentence(word: Word) -> bool:
    return word.text.rstrip("\"')]»”").endswith(SENTENCE_END)


def build_lines(
    transcript: Transcript,
    *,
    max_words: int = 14,
    max_seconds: float = 7.0,
    gap_seconds: float = 1.0,
) -> list[Line]:
    """Deler ordene i korte fraser. Brudd ved setningsslutt, lange pauser eller maks lengde.

    Start og slutt på hver linje er eksakte ordgrenser, så modellen kan kopiere dem.
    """
    lines: list[Line] = []
    cur: list[Word] = []

    def flush() -> None:
        if cur:
            lines.append(Line(cur[0].start, cur[-1].end, " ".join(w.text for w in cur), tuple(cur)))
            cur.clear()

    for word in transcript.words:
        if cur and (word.start - cur[-1].end > gap_seconds):
            flush()
        cur.append(word)
        if (
            ends_sentence(word)
            or len(cur) >= max_words
            or cur[-1].end - cur[0].start >= max_seconds
        ):
            flush()
    flush()
    return lines


@dataclass(frozen=True)
class Chunk:
    start: float
    end: float
    lines: tuple[Line, ...]

    def render(self) -> str:
        return "\n".join(line.render() for line in self.lines)


def chunk_lines(lines: list[Line], *, chunk_seconds: float, overlap_seconds: float) -> list[Chunk]:
    """Deler linjene i overlappende vinduer på maks `chunk_seconds`, alltid på linjegrenser."""
    if not lines:
        return []
    if lines[-1].end - lines[0].start <= chunk_seconds:
        return [Chunk(lines[0].start, lines[-1].end, tuple(lines))]
    chunks: list[Chunk] = []
    i = 0
    while i < len(lines):
        start = lines[i].start
        j = i
        while j + 1 < len(lines) and lines[j + 1].end - start <= chunk_seconds:
            j += 1
        chunk = tuple(lines[i : j + 1])
        chunks.append(Chunk(chunk[0].start, chunk[-1].end, chunk))
        if j == len(lines) - 1:
            break
        # Neste vindu starter `overlap_seconds` før slutten av dette (men alltid fremover).
        next_i = j + 1
        while next_i - 1 > i and lines[j].end - lines[next_i - 1].start < overlap_seconds:
            next_i -= 1
        i = max(next_i, i + 1)
    return chunks
