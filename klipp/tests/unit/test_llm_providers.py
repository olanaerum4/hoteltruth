"""OpenAI- og Gemini-klientene, reserveoppsett, priser og blind modelltest."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from core.config import Settings
from core.errors import LLMError, TransientLLMError
from core.llm import compare
from core.llm.client import (
    AnthropicClient,
    FakeLLMClient,
    FallbackLLMClient,
    GeminiClient,
    LLMResponse,
    OpenAIClient,
    ScriptedLLMClient,
    build_client,
    get_llm_client,
)
from core.llm.pricing import cost_usd, price_for
from core.llm.validate import RESPONSE_SCHEMA
from core.transcribe.base import Segment, Transcript, Word

MSGS = [
    {"role": "user", "content": "hi"},
    {"role": "assistant", "content": "bad"},
    {"role": "user", "content": "fix"},
]


# ------------------------------------------------------------------ OpenAI


class FakeOpenAI:
    def __init__(self, response: Any = None, exc: Exception | None = None) -> None:
        self.kwargs: dict[str, Any] = {}
        self.responses = SimpleNamespace(create=self._create)
        self.response, self.exc = response, exc

    def _create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if self.exc:
            raise self.exc
        return self.response


def _oa_resp(text='{"clips": []}', status="completed", reason=None, refusal=False):
    content = [SimpleNamespace(type="refusal" if refusal else "output_text", text=text)]
    return SimpleNamespace(
        output=[
            SimpleNamespace(type="reasoning"),
            SimpleNamespace(type="message", content=content),
        ],
        output_text=text,
        status=status,
        incomplete_details=SimpleNamespace(reason=reason) if reason else None,
        usage=SimpleNamespace(input_tokens=120, output_tokens=30),
        model="gpt-6-luna-2026-09-22",
    )


def test_openai_request_shape():
    sdk = FakeOpenAI(_oa_resp())
    c = OpenAIClient(api_key=None, model="gpt-6-luna", effort="low", sdk_client=sdk)
    r = c.complete(system="sys", messages=MSGS, max_tokens=500, json_schema=RESPONSE_SCHEMA)
    assert r.text == '{"clips": []}' and r.input_tokens == 120 and r.output_tokens == 30
    assert r.stop_reason == "end_turn" and r.model.startswith("gpt-6-luna")
    k = sdk.kwargs
    assert k["model"] == "gpt-6-luna" and k["instructions"] == "sys"
    assert k["input"] == MSGS and k["max_output_tokens"] == 500
    assert k["reasoning"] == {"effort": "low"} and k["store"] is False
    assert k["text"]["format"] == {
        "type": "json_schema",
        "name": "clips",
        "schema": RESPONSE_SCHEMA,
        "strict": True,
    }
    sdk2 = FakeOpenAI(_oa_resp())
    OpenAIClient(api_key=None, model="m", sdk_client=sdk2).complete(
        system="s", messages=[], max_tokens=1
    )
    assert "text" not in sdk2.kwargs


def test_openai_incomplete_and_refusal():
    c = OpenAIClient(
        api_key=None,
        model="m",
        sdk_client=FakeOpenAI(_oa_resp(status="incomplete", reason="max_output_tokens")),
    )
    assert c.complete(system="s", messages=[], max_tokens=1).stop_reason == "max_tokens"
    c = OpenAIClient(api_key=None, model="m", sdk_client=FakeOpenAI(_oa_resp(refusal=True)))
    with pytest.raises(LLMError, match="avslo"):
        c.complete(system="s", messages=[], max_tokens=1)


def test_openai_error_mapping():
    import httpx2
    import openai

    req = httpx2.Request("POST", "https://api.openai.com/v1/responses")

    def status(cls: type, code: int) -> Exception:
        return cls("err", response=httpx2.Response(code, request=req), body=None)

    cases = [
        (status(openai.RateLimitError, 429), TransientLLMError),
        (openai.APIConnectionError(request=req), TransientLLMError),
        (status(openai.InternalServerError, 500), TransientLLMError),
        (status(openai.APIStatusError, 503), TransientLLMError),
        (status(openai.BadRequestError, 400), LLMError),
    ]
    for exc, expected in cases:
        c = OpenAIClient(api_key=None, model="m", sdk_client=FakeOpenAI(exc=exc))
        with pytest.raises(expected) as ei:
            c.complete(system="s", messages=[], max_tokens=1)
        assert type(ei.value) is expected


# ------------------------------------------------------------------ Gemini


class FakeGemini:
    def __init__(self, response: Any = None, exc: Exception | None = None) -> None:
        self.kwargs: dict[str, Any] = {}
        self.models = SimpleNamespace(generate_content=self._gen)
        self.response, self.exc = response, exc

    def _gen(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if self.exc:
            raise self.exc
        return self.response


def _gm_resp(text: str | None = '{"clips": []}', finish: str = "STOP"):
    from google.genai import types

    return SimpleNamespace(
        text=text,
        candidates=[SimpleNamespace(finish_reason=types.FinishReason(finish))],
        usage_metadata=SimpleNamespace(
            prompt_token_count=200, candidates_token_count=40, thoughts_token_count=10
        ),
        model_version="gemini-3.5-flash-lite",
    )


def test_gemini_request_shape():
    sdk = FakeGemini(_gm_resp())
    c = GeminiClient(api_key=None, model="gemini-3.5-flash-lite", sdk_client=sdk)
    r = c.complete(system="sys", messages=MSGS, max_tokens=500, json_schema=RESPONSE_SCHEMA)
    assert r.text == '{"clips": []}' and r.input_tokens == 200 and r.output_tokens == 50
    assert r.stop_reason == "end_turn"
    k = sdk.kwargs
    assert k["model"] == "gemini-3.5-flash-lite"
    assert [c.role for c in k["contents"]] == ["user", "model", "user"]
    assert k["contents"][1].parts[0].text == "bad"
    cfg = k["config"]
    assert cfg.system_instruction == "sys" and cfg.max_output_tokens == 500
    assert cfg.response_mime_type == "application/json"
    assert cfg.response_json_schema == RESPONSE_SCHEMA
    assert cfg.thinking_config.thinking_level.name == "LOW"

    sdk2 = FakeGemini(_gm_resp())
    GeminiClient(api_key=None, model="m", sdk_client=sdk2).complete(
        system="s", messages=[], max_tokens=1
    )
    assert sdk2.kwargs["config"].response_json_schema is None


def test_gemini_finish_reasons():
    c = GeminiClient(api_key=None, model="m", sdk_client=FakeGemini(_gm_resp(finish="MAX_TOKENS")))
    assert c.complete(system="s", messages=[], max_tokens=1).stop_reason == "max_tokens"
    c = GeminiClient(api_key=None, model="m", sdk_client=FakeGemini(_gm_resp(None, "SAFETY")))
    with pytest.raises(LLMError, match="avslo"):
        c.complete(system="s", messages=[], max_tokens=1)
    empty = SimpleNamespace(text=None, candidates=[], usage_metadata=None)
    r = GeminiClient(api_key=None, model="m", sdk_client=FakeGemini(empty)).complete(
        system="s", messages=[], max_tokens=1
    )
    assert r.text == "" and r.input_tokens == 0 and r.model == "m"


def test_gemini_error_mapping():
    from google.genai import errors

    body = {"error": {"message": "x", "status": "X"}}
    cases = [
        (errors.ServerError(503, body), TransientLLMError),
        (errors.ClientError(429, body), TransientLLMError),
        (errors.ClientError(400, body), LLMError),
    ]
    for exc, expected in cases:
        c = GeminiClient(api_key=None, model="m", sdk_client=FakeGemini(exc=exc))
        with pytest.raises(expected) as ei:
            c.complete(system="s", messages=[], max_tokens=1)
        assert type(ei.value) is expected


# ------------------------------------------------------------------ fabrikk og reserve


def test_build_client_per_backend():
    s = Settings(
        _env_file=None,
        anthropic_api_key="a",
        openai_api_key="o",
        gemini_api_key="g",
        openai_model="gpt-6-luna",
    )
    assert isinstance(build_client(s, "anthropic"), AnthropicClient)
    oa = build_client(s, "openai")
    assert isinstance(oa, OpenAIClient) and oa.model == "gpt-6-luna"
    assert isinstance(build_client(s, "gemini"), GeminiClient)
    assert isinstance(build_client(s, "fake"), FakeLLMClient)
    with pytest.raises(ValueError):
        build_client(s, "nope")


def test_missing_keys_give_clear_errors():
    s = Settings(_env_file=None)
    with pytest.raises(LLMError, match="OPENAI_API_KEY"):
        build_client(s, "openai")
    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        build_client(s, "gemini")


def test_get_llm_client_with_fallback():
    s = Settings(
        _env_file=None,
        llm_backend="openai",
        llm_fallback_backend="anthropic",
        openai_api_key="o",
        anthropic_api_key="a",
    )
    c = get_llm_client(s)
    assert isinstance(c, FallbackLLMClient)
    assert isinstance(c.primary, OpenAIClient) and isinstance(c.fallback, AnthropicClient)
    assert isinstance(get_llm_client(Settings(_env_file=None, llm_backend="fake")), FakeLLMClient)


def test_fallback_backend_validation():
    with pytest.raises(ValueError, match="LLM_FALLBACK_BACKEND"):
        Settings(_env_file=None, llm_backend="openai", llm_fallback_backend="openai")
    assert Settings(_env_file=None, llm_fallback_backend="").llm_fallback_backend is None


def test_fallback_client_switches_only_on_transient_errors():
    ok = '{"clips": []}'
    c = FallbackLLMClient(ScriptedLLMClient([TransientLLMError("503")]), ScriptedLLMClient([ok]))
    assert c.complete(system="s", messages=MSGS, max_tokens=1).text == ok

    primary = ScriptedLLMClient([ok])
    backup = ScriptedLLMClient([])
    assert FallbackLLMClient(primary, backup).complete(system="s", messages=[], max_tokens=1)
    assert backup.calls == []

    c = FallbackLLMClient(ScriptedLLMClient([LLMError("400")]), ScriptedLLMClient([ok]))
    with pytest.raises(LLMError):
        c.complete(system="s", messages=[], max_tokens=1)


# ------------------------------------------------------------------ priser


def test_pricing():
    assert price_for("claude-haiku-5-5") == (0.10, 0.50)
    assert price_for("gpt-6-luna-2026-09-22") == (0.10, 0.50)
    assert price_for("gemini-3.5-flash-lite") == (0.30, 2.50)
    assert price_for("ukjent") is None and cost_usd("ukjent", 1, 1) is None
    assert cost_usd("gpt-6-luna", 1_000_000, 1_000_000) == pytest.approx(0.60)
    assert cost_usd("gemini-3.5-flash-lite", 10_000, 2_000) == pytest.approx(0.008)


# ------------------------------------------------------------------ blind modelltest


def _transcript(n: int = 40) -> Transcript:
    words, t = [], 0.0
    for i in range(n):
        for w in f"This is sentence number {i} about cooking.".split():
            words.append(Word(w, t, t + 0.4))
            t += 0.45
    return Transcript("en", t, [Segment(0, t, "", words)])


def _settings() -> Settings:
    return Settings(
        _env_file=None, llm_backend="fake", clip_min_seconds=10, clip_max_seconds=25, clip_count=2
    )


def test_parse_backend():
    s = _settings()
    name, s2 = compare.parse_backend("anthropic:claude-sonnet-5-5", s)
    assert name == "anthropic" and s2.anthropic_model == "claude-sonnet-5-5"
    assert s.anthropic_model == "claude-haiku-5-5"
    assert compare.parse_backend("openai", s)[1].openai_model == "gpt-6-luna"
    assert compare.model_name("gemini", s) == "gemini-3.5-flash-lite"
    with pytest.raises(ValueError):
        compare.parse_backend("nope", s)


def test_compare_and_blind_report(tmp_path):
    def factory(settings: Settings, backend: str) -> Any:
        if backend == "gemini":
            return ScriptedLLMClient([LLMError("nede")])
        return FakeLLMClient()

    videos = [("video1", _transcript()), ("video2", _transcript(30))]
    runs = compare.compare(
        videos,
        ["openai", "anthropic:claude-sonnet-5-5", "gemini"],
        _settings(),
        client_factory=factory,
    )
    assert len(runs) == 6
    ok = [r for r in runs if r.backend == "openai"]
    assert all(r.clips and r.calls == 1 and r.cost_usd is not None for r in ok)
    assert "sentence" in ok[0].clips[0]["text"]
    assert all(r.error for r in runs if r.backend == "gemini")
    sonnet = next(r for r in runs if r.backend == "anthropic")
    assert sonnet.model == "claude-sonnet-5-5"

    report = compare.write_report(runs, tmp_path / "out", seed=1)
    doc = report.read_text()
    assert "Modell A" in doc and "Modell C" in doc and "Vis fasit" in doc
    # Modellnavnene står bare i den kodede fasiten, ikke synlig i teksten
    visible = doc.split("<body", 1)[1].split(">", 1)[1]
    assert "gpt-6-luna" not in visible and "claude-sonnet" not in visible
    key = json.loads((tmp_path / "out" / "key.json").read_text())
    assert set(key["video1"].values()) == {
        "openai:gpt-6-luna",
        "anthropic:claude-sonnet-5-5",
        "gemini:gemini-3.5-flash-lite",
    }
    results = json.loads((tmp_path / "out" / "results.json").read_text())
    assert len(results) == 6
    lines = compare.summary_lines(runs)
    assert any(line.startswith("gemini:") and "2 feilet" in line for line in lines)


def test_compare_main(tmp_path, monkeypatch, capsys):
    p = tmp_path / "job1" / "transcript.json"
    p.parent.mkdir()
    p.write_text(_transcript().to_json())
    for k, v in {
        "CLIP_MIN_SECONDS": "10",
        "CLIP_MAX_SECONDS": "25",
        "CLIP_COUNT": "2",
    }.items():
        monkeypatch.setenv(k, v)
    assert (
        compare.main([str(p), "--backends", "fake", "--out", str(tmp_path / "r"), "--seed", "3"])
        == 0
    )
    out = capsys.readouterr().out
    assert "fake:fake: 1 videoer, 0 feilet" in out and "ukjent pris" in out
    assert (tmp_path / "r" / "report.html").exists()


def test_llm_response_dataclass_still_compatible():
    r = LLMResponse(text="x", input_tokens=1, output_tokens=2, model="m")
    assert r.stop_reason is None
