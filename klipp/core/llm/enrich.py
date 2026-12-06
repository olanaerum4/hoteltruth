"""Berikelse av valgte klipp: fargede nøkkelord, emojier, søkeord for B-roll og et sitat.

Ett LLM-kall for alle klippene i jobben (kun klippenes egen tekst sendes, så det er
billig). Svaret valideres strengt, og alt som ikke passer forkastes stille.
Berikelsen er «best effort»: feiler den, rendres klippene uten.

Resultatet lagres med kildetid (ikke ordindekser), så det overlever at brukeren
senere kutter ord bort i tekstredigering.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from importlib import resources
from string import Template
from typing import Any

from core.errors import LLMError
from core.llm.budget import LLMBudget, estimate_tokens
from core.llm.client import LLMClient
from core.llm.validate import Moment, extract_json
from core.transcribe.base import Word

log = logging.getLogger("klipp.llm.enrich")

PALETTE: dict[str, str] = {
    "yellow": "#FFE600",
    "green": "#3DFF6E",
    "red": "#FF4D4D",
    "cyan": "#33D6FF",
    "pink": "#FF5CC8",
}

ENRICH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "clip": {"type": "integer"},
                    "highlights": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "word": {"type": "integer"},
                                "color": {"type": "string", "enum": list(PALETTE)},
                            },
                            "required": ["word", "color"],
                            "additionalProperties": False,
                        },
                    },
                    "emojis": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "word": {"type": "integer"},
                                "emoji": {"type": "string"},
                            },
                            "required": ["word", "emoji"],
                            "additionalProperties": False,
                        },
                    },
                    "broll": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "start_word": {"type": "integer"},
                                "end_word": {"type": "integer"},
                                "query": {"type": "string"},
                            },
                            "required": ["start_word", "end_word", "query"],
                            "additionalProperties": False,
                        },
                    },
                    "quote": {
                        "type": "object",
                        "properties": {
                            "start_word": {"type": "integer"},
                            "end_word": {"type": "integer"},
                        },
                        "required": ["start_word", "end_word"],
                        "additionalProperties": False,
                    },
                },
                "required": ["clip", "highlights", "emojis", "broll", "quote"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["clips"],
    "additionalProperties": False,
}


@dataclass
class BRoll:
    start: float  # kildetid
    end: float
    query: str
    file: str | None = None  # relativ sti i jobbmappen når den er lastet ned


@dataclass
class ClipExtras:
    highlights: dict[float, str] = field(default_factory=dict)  # ordets starttid → farge (#hex)
    emojis: list[tuple[float, str]] = field(default_factory=list)  # (kildetid, emoji)
    broll: list[BRoll] = field(default_factory=list)
    quote: str | None = None  # ordrett setning til sitatkort

    def to_dict(self) -> dict[str, Any]:
        return {
            "highlights": [{"t": t, "color": c} for t, c in sorted(self.highlights.items())],
            "emojis": [{"t": t, "emoji": e} for t, e in self.emojis],
            "broll": [asdict(b) for b in self.broll],
            "quote": self.quote,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ClipExtras:
        quote = data.get("quote")
        return cls(
            highlights={float(h["t"]): str(h["color"]) for h in data.get("highlights", [])},
            emojis=[(float(e["t"]), str(e["emoji"])) for e in data.get("emojis", [])],
            broll=[BRoll(**b) for b in data.get("broll", [])],
            quote=quote if isinstance(quote, str) and quote.strip() else None,
        )


def load_extras(data: dict[str, Any]) -> dict[int, ClipExtras]:
    return {int(k): ClipExtras.from_dict(v) for k, v in data.items()}


def dump_extras(extras: dict[int, ClipExtras]) -> dict[str, Any]:
    return {str(k): v.to_dict() for k, v in sorted(extras.items())}


def clip_words(words: list[Word], moment: Moment) -> list[Word]:
    return [w for w in words if w.end > moment.start and w.start < moment.end and w.text.strip()]


def render_clip_words(index: int, words: list[Word], start: float) -> str:
    parts = []
    for i, w in enumerate(words):
        tag = f"[{i}@{w.start - start:.1f}]" if i % 10 == 0 and i else f"[{i}]"
        parts.append(f"{tag}{w.text.strip()}")
    duration = (words[-1].end - start) if words else 0
    return f"Clip {index} ({duration:.0f} s):\n" + " ".join(parts)


def _is_emoji(text: str) -> bool:
    text = text.strip()
    if not text or len(text) > 8 or any(ch.isalnum() for ch in text):
        return False
    return any(ord(ch) >= 0x2190 for ch in text)


QUOTE_MIN_WORDS = 5
QUOTE_MAX_WORDS = 40
QUOTE_MAX_CHARS = 220
_FILLER = {"um", "uh", "erm", "eh", "hmm", "so", "and", "but", "like", "yeah", "well", "okay", "ok"}


def tidy_quote(words: list[str]) -> str | None:
    """Gjør et ordrett utsnitt om til et sitat: uten fyllord i starten, stor forbokstav, punktum."""
    tokens = [w.strip() for w in words if w.strip()]
    while tokens and tokens[0].strip(",.;:!?-–—\"'").lower() in _FILLER:
        tokens.pop(0)
    if len(tokens) < QUOTE_MIN_WORDS:
        return None
    text = " ".join(tokens).strip(" ,;:-–—")
    text = text[0].upper() + text[1:]
    if text[-1] not in ".!?…":
        text += "."
    if len(text) > QUOTE_MAX_CHARS:
        return None
    return text


def validate_extras(
    raw: Any,
    clips: dict[int, tuple[Moment, list[Word]]],
    *,
    max_broll: int,
) -> dict[int, ClipExtras]:
    """Tolker svaret. Ugyldige elementer hoppes over, gyldige beholdes."""
    out: dict[int, ClipExtras] = {i: ClipExtras() for i in clips}
    items = raw.get("clips") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("clip"), int):
            continue
        index = item["clip"]
        if index not in clips:
            continue
        moment, words = clips[index]
        ex = out[index]
        n = len(words)
        duration = moment.end - moment.start

        last_hl = -2
        for h in sorted(
            (h for h in item.get("highlights") or [] if isinstance(h, dict)),
            key=lambda h: h.get("word", -1) if isinstance(h.get("word"), int) else -1,
        ):
            i, color = h.get("word"), h.get("color")
            if not isinstance(i, int) or not 0 <= i < n or color not in PALETTE:
                continue
            if i - last_hl < 2:  # aldri to naboord
                continue
            ex.highlights[words[i].start] = PALETTE[str(color)]
            last_hl = i

        max_emojis = max(1, int(duration // 8))
        for e in item.get("emojis") or []:
            if len(ex.emojis) >= max_emojis or not isinstance(e, dict):
                continue
            i, emoji = e.get("word"), e.get("emoji")
            if not isinstance(i, int) or not 0 <= i < n or not isinstance(emoji, str):
                continue
            t = words[i].start
            if t - moment.start < 2 or not _is_emoji(emoji):
                continue
            if any(abs(t - other) < 3 for other, _ in ex.emojis):
                continue
            ex.emojis.append((t, emoji.strip()))

        for b in item.get("broll") or []:
            if len(ex.broll) >= max_broll or not isinstance(b, dict):
                continue
            si, ei, query = b.get("start_word"), b.get("end_word"), b.get("query")
            if not (isinstance(si, int) and isinstance(ei, int) and isinstance(query, str)):
                continue
            if not (0 <= si <= ei < n) or not query.strip():
                continue
            start = words[si].start
            end = min(words[ei].end, start + 4.0)
            if end - start < 1.5:
                end = min(start + 2.5, moment.end - 2)
            if start - moment.start < 3 or moment.end - end < 2 or end - start < 1.5:
                continue
            if any(start < o.end and end > o.start for o in ex.broll):
                continue
            ex.broll.append(BRoll(round(start, 3), round(end, 3), " ".join(query.split()[:6])))

        q = item.get("quote")
        if isinstance(q, dict):
            si, ei = q.get("start_word"), q.get("end_word")
            if (
                isinstance(si, int)
                and isinstance(ei, int)
                and 0 <= si <= ei < n
                and ei - si + 1 <= QUOTE_MAX_WORDS
            ):
                ex.quote = tidy_quote([w.text for w in words[si : ei + 1]])
    return out


def enrich_clips(
    moments: list[Moment],
    words: list[Word],
    client: LLMClient,
    budget: LLMBudget,
    *,
    max_broll: int = 2,
    max_output_tokens: int = 4000,
    structured_output: bool = True,
) -> dict[int, ClipExtras]:
    """Klippene er nummerert fra 1, i samme rekkefølge som `moments`."""
    clips = {i: (m, clip_words(words, m)) for i, m in enumerate(moments, start=1)}
    clips = {i: c for i, c in clips.items() if c[1]}
    if not clips:
        return {}
    template = Template(
        resources.files("core.llm").joinpath("prompts/enrich_v1.txt").read_text(encoding="utf-8")
    )
    system = template.substitute(colors=", ".join(PALETTE), max_broll=max_broll)
    user = "\n\n".join(render_clip_words(i, ws, m.start) for i, (m, ws) in clips.items())
    budget.check(estimate_tokens(system + user), max_output_tokens)
    resp = client.complete(
        system=system,
        messages=[{"role": "user", "content": user}],
        max_tokens=max_output_tokens,
        json_schema=ENRICH_SCHEMA if structured_output else None,
    )
    budget.record(resp, purpose="enrich")
    try:
        raw = extract_json(resp.text)
    except (ValueError, json.JSONDecodeError) as exc:
        raise LLMError(f"berikelse: ugyldig JSON ({exc})") from exc
    extras = validate_extras(raw, clips, max_broll=max_broll)
    log.info(
        "clips enriched",
        extra={
            "highlights": sum(len(e.highlights) for e in extras.values()),
            "emojis": sum(len(e.emojis) for e in extras.values()),
            "broll": sum(len(e.broll) for e in extras.values()),
            "quotes": sum(1 for e in extras.values() if e.quote),
        },
    )
    return extras
