"""Valg av øyeblikk: prompt, kall, validering, revisjon, sammenslåing og rangering."""

from __future__ import annotations

import logging
import math
from importlib import resources
from string import Template
from typing import Any

from core import metrics
from core.errors import LLMError
from core.llm.budget import LLMBudget, estimate_tokens
from core.llm.chunking import Chunk, build_lines, chunk_lines
from core.llm.client import LLMClient, Message
from core.llm.validate import RESPONSE_SCHEMA, Moment, dedupe_and_rank, validate_response
from core.transcribe.base import Transcript

log = logging.getLogger("klipp.llm.select")
PROMPT_VERSION = "select_moments_v2"


def load_prompt(version: str = PROMPT_VERSION) -> Template:
    text = (
        resources.files("core.llm").joinpath(f"prompts/{version}.txt").read_text(encoding="utf-8")
    )
    return Template(text)


def render_system(
    template: Template, *, chunk: Chunk, count: int, min_seconds: float, max_seconds: float
) -> str:
    return template.substitute(
        min_seconds=f"{min_seconds:g}",
        max_seconds=f"{max_seconds:g}",
        first_line=f"L{chunk.lines[0].id}",
        last_line=f"L{chunk.lines[-1].id}",
        count=count,
    )


def render_user(
    chunk: Chunk, *, count: int, min_seconds: float, max_seconds: float, language: str
) -> str:
    return (
        f"Clip length: {min_seconds:g}-{max_seconds:g} s. Number of clips: {count}. "
        f"Transcript language: {language}. Lines: L{chunk.lines[0].id}-L{chunk.lines[-1].id}.\n\n"
        f"Transcript:\n{chunk.render()}"
    )


def revision_message(errors: list[str]) -> str:
    bullet = "\n".join(f"- {e}" for e in errors[:20])
    return (
        "Your previous answer had these problems:\n"
        f"{bullet}\n\n"
        "Fix them and send the complete answer again. Use line IDs from the transcript "
        "(the number after L), respect the duration limits and reply with JSON only, "
        "matching the schema."
    )


def candidates_per_chunk(count: int, n_chunks: int) -> int:
    if n_chunks <= 1:
        return min(count + 2, 10)
    return max(2, min(10, math.ceil((count + 2) * 1.5 / n_chunks)))


def select_moments(
    transcript: Transcript,
    client: LLMClient,
    budget: LLMBudget,
    *,
    count: int,
    min_seconds: float,
    max_seconds: float,
    max_revisions: int,
    max_output_tokens: int,
    chunk_seconds: float,
    overlap_seconds: float,
    structured_output: bool = True,
    extra_instructions: str = "",
) -> list[Moment]:
    lines = build_lines(transcript)
    if not lines:
        raise LLMError("tom transkripsjon", user_message="No speech found to pick clips from.")
    total = lines[-1].end - lines[0].start
    if total < min_seconds:
        raise LLMError(
            "for lite tale",
            user_message=f"The video has too little speech for clips of at least {min_seconds:g} seconds.",
        )
    chunks = chunk_lines(lines, chunk_seconds=chunk_seconds, overlap_seconds=overlap_seconds)
    per_chunk = candidates_per_chunk(count, len(chunks))
    template = load_prompt()
    log.info(
        "selecting moments",
        extra={"chunks": len(chunks), "lines": len(lines), "per_chunk": per_chunk},
    )

    candidates: list[Moment] = []
    for n, chunk in enumerate(chunks, start=1):
        candidates.extend(
            _select_in_chunk(
                chunk,
                client,
                budget,
                template=template,
                transcript=transcript,
                count=per_chunk,
                min_seconds=min_seconds,
                max_seconds=max_seconds,
                max_revisions=max_revisions,
                max_output_tokens=max_output_tokens,
                structured_output=structured_output,
                extra_instructions=extra_instructions,
                label=f"chunk {n}/{len(chunks)}",
            )
        )
    chosen = dedupe_and_rank(candidates, count=count)
    if not chosen:
        raise LLMError(
            "ingen gyldige klipp",
            user_message="We couldn't find any moments in this video that work as short clips.",
        )
    log.info("moments selected", extra={"candidates": len(candidates), "chosen": len(chosen)})
    return chosen


def _select_in_chunk(
    chunk: Chunk,
    client: LLMClient,
    budget: LLMBudget,
    *,
    template: Template,
    transcript: Transcript,
    count: int,
    min_seconds: float,
    max_seconds: float,
    max_revisions: int,
    max_output_tokens: int,
    structured_output: bool,
    label: str,
    extra_instructions: str = "",
) -> list[Moment]:
    if chunk.end - chunk.start < min_seconds:
        return []
    system = render_system(
        template, chunk=chunk, count=count, min_seconds=min_seconds, max_seconds=max_seconds
    )
    if extra_instructions:
        system = f"{system.rstrip()}\n\n{extra_instructions.strip()}\n"
    messages: list[Message] = [
        {
            "role": "user",
            "content": render_user(
                chunk,
                count=count,
                min_seconds=min_seconds,
                max_seconds=max_seconds,
                language=transcript.language,
            ),
        }
    ]
    best: list[Moment] = []
    schema: dict[str, Any] | None = RESPONSE_SCHEMA if structured_output else None
    for attempt in range(max_revisions + 1):
        budget.check(
            estimate_tokens(system + "".join(str(m["content"]) for m in messages)),
            max_output_tokens,
        )
        try:
            resp = client.complete(
                system=system, messages=messages, max_tokens=max_output_tokens, json_schema=schema
            )
        except LLMError:
            metrics.LLM_CALLS.labels(outcome="error").inc()
            raise
        budget.record(resp, purpose=f"select {label} attempt {attempt + 1}")
        moments, errors = validate_response(
            resp.text,
            lines=chunk.lines,
            min_seconds=min_seconds,
            max_seconds=max_seconds,
        )
        metrics.LLM_CALLS.labels(outcome="valid" if not errors else "invalid").inc()
        if len(moments) > len(best):
            best = moments
        if not errors:
            return moments
        log.warning(
            "llm output needs revision",
            extra={"errors": errors, "valid": len(moments), "attempt": attempt + 1},
        )
        if resp.stop_reason == "max_tokens":
            errors.append(
                "The answer was cut off because it was too long. Keep the reasons shorter."
            )
        messages = [
            *messages,
            {"role": "assistant", "content": resp.text or "(empty answer)"},
            {"role": "user", "content": revision_message(errors)},
        ]
    return best
