"""LLM-klienter: Anthropic, OpenAI og Gemini (ekte), reserveoppsett og deterministiske varianter for test/demo.

Alle klienter følger samme `LLMClient`-protokoll, så resten av pipelinen vet ikke
hvilken leverandør som brukes. Leverandør velges med `LLM_BACKEND`.
"""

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


class OpenAIClient:
    """OpenAI Responses API med Structured Outputs (strict JSON-skjema)."""

    def __init__(
        self, api_key: str | None, model: str, effort: str = "low", sdk_client: Any = None
    ) -> None:
        if sdk_client is None:
            import openai

            if not api_key:
                raise LLMError(
                    "OPENAI_API_KEY mangler", user_message="The AI service is not configured."
                )
            sdk_client = openai.OpenAI(api_key=api_key, max_retries=3, timeout=300)
        self.client = sdk_client
        self.model = model
        self.effort = effort

    def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        import openai

        kwargs: dict[str, Any] = {
            "model": self.model,
            "instructions": system,
            "input": [{"role": m["role"], "content": m["content"]} for m in messages],
            "max_output_tokens": max_tokens,
            "reasoning": {"effort": self.effort},
            "store": False,
        }
        if json_schema is not None:
            kwargs["text"] = {
                "format": {
                    "type": "json_schema",
                    "name": "clips",
                    "schema": json_schema,
                    "strict": True,
                }
            }
        try:
            resp = self.client.responses.create(**kwargs)
        except (
            openai.RateLimitError,
            openai.APIConnectionError,
            openai.InternalServerError,
        ) as exc:
            raise TransientLLMError(f"forbigående API-feil: {exc}") from exc
        except openai.APIStatusError as exc:
            if exc.status_code in (408, 409, 429) or exc.status_code >= 500:
                raise TransientLLMError(f"API-feil {exc.status_code}: {exc}") from exc
            raise LLMError(f"API-feil {exc.status_code}: {exc}") from exc
        for item in getattr(resp, "output", None) or []:
            for part in getattr(item, "content", None) or []:
                if getattr(part, "type", None) == "refusal":
                    raise LLMError("modellen avslo forespørselen")
        stop_reason: str | None = "end_turn"
        if getattr(resp, "status", None) == "incomplete":
            reason = getattr(getattr(resp, "incomplete_details", None), "reason", None)
            stop_reason = "max_tokens" if reason == "max_output_tokens" else str(reason)
        usage = resp.usage
        return LLMResponse(
            text=resp.output_text or "",
            input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
            model=str(getattr(resp, "model", self.model)),
            stop_reason=stop_reason,
        )


class GeminiClient:
    """Google Gemini via google-genai med JSON-skjema for svaret."""

    _BLOCKED: frozenset[str] = frozenset(
        {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "RECITATION"}
    )

    def __init__(
        self,
        api_key: str | None,
        model: str,
        thinking_level: str = "low",
        sdk_client: Any = None,
        media_parts: list[Any] | None = None,
    ) -> None:
        if sdk_client is None:
            from google import genai
            from google.genai import types

            if not api_key:
                raise LLMError(
                    "GEMINI_API_KEY mangler", user_message="The AI service is not configured."
                )
            sdk_client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=300_000, retry_options=types.HttpRetryOptions(attempts=3)
                ),
            )
        self.client = sdk_client
        self.model = model
        self.thinking_level = thinking_level
        # Video/bilder som legges foran den første brukermeldingen (visuell modus)
        self.media_parts = media_parts or []

    def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        from google.genai import errors, types

        contents = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[*(self.media_parts if i == 0 else []), types.Part(text=str(m["content"]))],
            )
            for i, m in enumerate(messages)
        ]
        config = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_tokens,
            thinking_config=types.ThinkingConfig(
                thinking_level=types.ThinkingLevel(self.thinking_level.upper())
            ),
        )
        if json_schema is not None:
            config.response_mime_type = "application/json"
            config.response_json_schema = json_schema
        if self.media_parts:
            config.media_resolution = types.MediaResolution.MEDIA_RESOLUTION_LOW
        try:
            resp = self.client.models.generate_content(
                model=self.model, contents=contents, config=config
            )
        except errors.ServerError as exc:
            raise TransientLLMError(f"forbigående API-feil: {exc}") from exc
        except errors.APIError as exc:
            if exc.code in (408, 429):
                raise TransientLLMError(f"API-feil {exc.code}: {exc}") from exc
            raise LLMError(f"API-feil {exc.code}: {exc}") from exc
        finish = None
        candidates = getattr(resp, "candidates", None) or []
        if candidates:
            fr = getattr(candidates[0], "finish_reason", None)
            finish = getattr(fr, "name", None) or (str(fr) if fr is not None else None)
        if finish in self._BLOCKED:
            raise LLMError(f"modellen avslo forespørselen ({finish})")
        usage = getattr(resp, "usage_metadata", None)
        output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0) + int(
            getattr(usage, "thoughts_token_count", 0) or 0
        )
        return LLMResponse(
            text=getattr(resp, "text", None) or "",
            input_tokens=int(getattr(usage, "prompt_token_count", 0) or 0),
            output_tokens=output_tokens,
            model=str(getattr(resp, "model_version", None) or self.model),
            stop_reason="max_tokens" if finish == "MAX_TOKENS" else "end_turn",
        )


class FallbackLLMClient:
    """Prøver hovedleverandøren først og bytter til reserven ved forbigående feil."""

    def __init__(self, primary: LLMClient, fallback: LLMClient) -> None:
        self.primary = primary
        self.fallback = fallback

    def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        max_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        try:
            return self.primary.complete(
                system=system, messages=messages, max_tokens=max_tokens, json_schema=json_schema
            )
        except TransientLLMError as exc:
            log.warning("primary llm failed, using fallback", extra={"error": str(exc)})
            return self.fallback.complete(
                system=system, messages=messages, max_tokens=max_tokens, json_schema=json_schema
            )


_LINE = re.compile(r"^\[L(\d+) (\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\]\s+(.*)$")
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
        if _CLIP_HEAD.match(prompt):
            text = json.dumps(_fake_enrichment(prompt), ensure_ascii=False)
            return LLMResponse(
                text=text,
                input_tokens=len(system + prompt) // 4,
                output_tokens=len(text) // 4,
                model="fake",
            )
        m = _LIMITS.search(prompt)
        lo, hi, count = (
            (float(m.group(1)), float(m.group(2)), int(m.group(3))) if m else (15.0, 60.0, 3)
        )
        lines = [
            (int(n), float(a), float(b), t)
            for n, a, b, t in (x.groups() for x in map(_LINE.match, prompt.splitlines()) if x)
        ]
        target = (lo + hi) / 2
        clips: list[dict[str, Any]] = []
        i = 0
        while i < len(lines) and len(clips) < count:
            start = lines[i][1]
            j = i
            while j + 1 < len(lines) and lines[j][2] - start < target:
                j += 1
            # Stopp gjerne på en setningsslutt
            k = j
            while (
                k > i
                and not lines[k][3].rstrip().endswith((".", "!", "?"))
                and lines[k - 1][2] - start >= lo
            ):
                k -= 1
            end = lines[k][2]
            if lo <= end - start <= hi:
                hook = lines[i][3]
                clips.append(
                    {
                        "start_line": lines[i][0],
                        "end_line": lines[k][0],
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


_CLIP_HEAD = re.compile(r"^Clip (\d+) \(", re.M)
_WORD = re.compile(r"\[(\d+)(?:@(\d+(?:\.\d+)?))?\]")


def _fake_enrichment(prompt: str) -> dict[str, Any]:
    """Deterministisk berikelse for demo/test: farger, én emoji, ett B-roll-forslag og et sitat."""
    colors = ["yellow", "green", "red", "cyan", "pink"]
    clips = []
    blocks = _CLIP_HEAD.split(prompt)[1:]
    for num, body in zip(blocks[0::2], blocks[1::2], strict=False):
        idx = [int(m.group(1)) for m in _WORD.finditer(body)]
        times = {int(m.group(1)): float(m.group(2)) for m in _WORD.finditer(body) if m.group(2)}
        n = len(idx)
        highlights = [{"word": i, "color": colors[(i // 7) % len(colors)]} for i in range(3, n, 7)]
        emoji_word = next((i for i, t in sorted(times.items()) if t >= 2.5), None)
        emojis = [{"word": emoji_word + 1, "emoji": "🔥"}] if emoji_word is not None else []
        broll_word = next((i for i, t in sorted(times.items()) if t >= 4), None)
        broll = (
            [{"start_word": broll_word, "end_word": broll_word + 6, "query": "city skyline"}]
            if broll_word is not None and broll_word + 6 < n - 8
            else []
        )
        quote = {"start_word": 0, "end_word": min(n, 14) - 1}
        clips.append(
            {
                "clip": int(num),
                "highlights": highlights,
                "emojis": emojis,
                "broll": broll,
                "quote": quote,
            }
        )
    return {"clips": clips}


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


def _secret(value: Any) -> str | None:
    return value.get_secret_value() if value else None


def build_client(settings: Settings, backend: str) -> LLMClient:
    """Lager klienten for én leverandør."""
    if backend == "fake":
        return FakeLLMClient()
    if backend == "anthropic":
        return AnthropicClient(
            api_key=_secret(settings.anthropic_api_key),
            model=settings.anthropic_model,
            effort=settings.anthropic_effort,
            fallbacks=settings.anthropic_fallbacks,
        )
    if backend == "openai":
        return OpenAIClient(
            api_key=_secret(settings.openai_api_key),
            model=settings.openai_model,
            effort=settings.openai_effort,
        )
    if backend == "gemini":
        return GeminiClient(
            api_key=_secret(settings.gemini_api_key),
            model=settings.gemini_model,
            thinking_level=settings.gemini_thinking_level,
        )
    raise ValueError(f"ukjent LLM-backend: {backend}")


def get_llm_client(settings: Settings) -> LLMClient:
    primary = build_client(settings, settings.llm_backend)
    if settings.llm_backend == "fake" or settings.llm_fallback_backend is None:
        return primary
    return FallbackLLMClient(primary, build_client(settings, settings.llm_fallback_backend))
