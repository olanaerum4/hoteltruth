"""Kostnadskontroll: maks antall kall og tokens per jobb, med logging per kall."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from core import metrics
from core.errors import LLMBudgetExceeded
from core.llm.client import LLMResponse

log = logging.getLogger("klipp.llm.budget")


def estimate_tokens(text: str) -> int:
    """Grovt, konservativt anslag (≈3,5 tegn per token)."""
    return int(len(text) / 3.5) + 1


@dataclass
class LLMBudget:
    max_calls: int
    max_tokens: int
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def check(self, estimated_input: int, max_output: int) -> None:
        if self.calls >= self.max_calls:
            raise LLMBudgetExceeded(f"maks {self.max_calls} LLM-kall per jobb nådd")
        if self.total_tokens + estimated_input + max_output > self.max_tokens:
            raise LLMBudgetExceeded(
                f"tokenbudsjett: brukt {self.total_tokens}, neste kall opptil "
                f"{estimated_input + max_output}, grense {self.max_tokens}"
            )

    def record(self, resp: LLMResponse, *, purpose: str) -> None:
        self.calls += 1
        self.input_tokens += resp.input_tokens
        self.output_tokens += resp.output_tokens
        metrics.LLM_TOKENS.labels(direction="input").inc(resp.input_tokens)
        metrics.LLM_TOKENS.labels(direction="output").inc(resp.output_tokens)
        log.info(
            "llm call",
            extra={
                "purpose": purpose,
                "model": resp.model,
                "input_tokens": resp.input_tokens,
                "output_tokens": resp.output_tokens,
                "job_calls": self.calls,
                "job_tokens": self.total_tokens,
                "stop_reason": resp.stop_reason,
            },
        )
