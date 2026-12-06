"""LLM-klienter: Anthropic (ekte) og deterministiske varianter for test/demo."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Protocol

from core.config import Settings
from core.errors import LLMError, TransientLLMError

log = logging.getLogger("klipp.llm")


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    stop_reason: str | None = None


Message = dict[str, Any]


class LLMClient(Protocol):
    def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResponse: ...


class AnthropicClient:
    FALLBACK_BETA = "server-side-fallback-2026-07-01"

    def __init__(
        self,
        api_key: str | None,
        model: str,
        effort: str = "low",
        fallbacks: bool = True,
        sdk_client: Any = None,
    ) -> None:
        if sdk_client is None:
            import anthropic

            if not api_key:
                raise LLMError(
                    "ANTHROPIC_API_KEY mangler", user_message="The AI service is not configured."
                )
            sdk_client = anthropic.Anthropic(api_key=api_key, max_retries=3, timeout=300)
        self.client = sdk_client
        self.model = model
        self.effort = effort
        # Haiku har ikke server-side fallback ved avslag; parameteren sendes da ikke.
        self.fallbacks = fallbacks and not model.startswith("claude-haiku")

    def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        import anthropic

        output_config: dict[str, Any] = {"effort": self.effort}
        if json_schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": json_schema}
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
            "output_config": output_config,
        }
        try:
            if self.fallbacks:
                resp = self.client.beta.messages.create(
                    **kwargs, betas=[self.FALLBACK_BETA], fallbacks="default"
                )
            else:
                resp = self.client.messages.create(**kwargs)
        except (
            anthropic.RateLimitError,
            anthropic.APIConnectionError,
            anthropic.InternalServerError,
        ) as exc:
            raise TransientLLMError(f"forbigående API-feil: {exc}") from exc
        except anthropic.APIStatusError as exc:
            if exc.status_code in (408, 409, 429, 529) or exc.status_code >= 500:
                raise TransientLLMError(f"API-feil {exc.status_code}: {exc}") from exc
            raise LLMError(f"API-feil {exc.status_code}: {exc}") from exc
        if resp.stop_reason == "refusal":
            raise LLMError("modellen avslo forespørselen")
        text = "".join(
            getattr(b, "text", "") for b in resp.content if getattr(b, "type", None) == "text"
        )
        usage = resp.usage
        return LLMResponse(
            text=text,
            input_tokens=int(usage.input_tokens or 0)
            + int(getattr(usage, "cache_read_input_tokens", 0) or 0)
            + int(getattr(usage, "cache_creation_input_tokens", 0) or 0),
            output_tokens=int(usage.output_tokens or 0),
            model=str(getattr(resp, "model", self.model)),
            stop_reason=resp.stop_reason,
        )


_LINE = re.compile(r"^\[(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\]\s+(.*)$")
_LIMITS = re.compile(
    r"Clip length: (\d+(?:\.\d+)?)-(\d+(?:\.\d+)?) s.*?Number of clips: (\d+)", re.S
)


class FakeLLMClient:
    """Deterministisk «redaktør»: velger setningsjusterte vinduer fra transkripsjonslinjene.

    Brukes med LLM_BACKEND=fake (demo uten API-nøkkel) og i tester. Den leser
    samme brukermelding som den ekte modellen får, så hele valideringsløpet testes.
    """

    def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        import json

        prompt = messages[0]["content"]
        m = _LIMITS.search(prompt)
        lo, hi, count = (
            (float(m.group(1)), float(m.group(2)), int(m.group(3))) if m else (15.0, 60.0, 3)
        )
        lines = [
            (float(a), float(b), t)
            for a, b, t in (x.groups() for x in map(_LINE.match, prompt.splitlines()) if x)
        ]
        target = (lo + hi) / 2
        clips: list[dict[str, Any]] = []
        i = 0
        while i < len(lines) and len(clips) < count:
            start = lines[i][0]
            j = i
            while j + 1 < len(lines) and lines[j][1] - start < target:
                j += 1
            end = lines[j][1]
            # Stopp gjerne på en setningsslutt
            k = j
            while (
                k > i
                and not lines[k][2].rstrip().endswith((".", "!", "?"))
                and lines[k - 1][1] - start >= lo
            ):
                k -= 1
            end = lines[k][1]
            if lo <= end - start <= hi:
                hook = lines[i][2]
                clips.append(
                    {
                        "start": start,
                        "end": end,
                        "title": " ".join(hook.split()[:7]).rstrip(".,!?"),
                        "hook": hook,
                        "score": max(40, 90 - 7 * len(clips)),
                        "reason": "Self-contained passage with a clear opening.",
                    }
                )
                i = k + 1
            else:
                i += 1
        text = json.dumps({"clips": clips}, ensure_ascii=False)
        return LLMResponse(
            text=text,
            input_tokens=len(system + prompt) // 4,
            output_tokens=len(text) // 4,
            model="fake",
        )


class ScriptedLLMClient:
    """Returnerer forhåndsdefinerte svar i rekkefølge (for tester)."""

    def __init__(self, responses: list[str | Exception]) -> None:
        self.responses = list(responses)
        self.calls: list[list[Message]] = []

    def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        self.calls.append([dict(m) for m in messages])
        if not self.responses:
            raise AssertionError("ScriptedLLMClient: tom for svar")
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return LLMResponse(text=r, input_tokens=1000, output_tokens=200, model="scripted")


def get_llm_client(settings: Settings) -> LLMClient:
    if settings.llm_backend == "fake":
        return FakeLLMClient()
    key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
    return AnthropicClient(
        api_key=key,
        model=settings.anthropic_model,
        effort=settings.anthropic_effort,
        fallbacks=settings.anthropic_fallbacks,
    )
