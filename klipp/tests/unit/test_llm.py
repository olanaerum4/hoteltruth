import itertools
import json
from types import SimpleNamespace

import pytest

from core.config import Settings
from core.errors import LLMBudgetExceeded, LLMError, TransientLLMError
from core.llm.budget import LLMBudget, estimate_tokens
from core.llm.chunking import build_lines, chunk_lines
from core.llm.client import (
    AnthropicClient,
    FakeLLMClient,
    LLMResponse,
    ScriptedLLMClient,
    get_llm_client,
)
from core.llm.select import (
    candidates_per_chunk,
    load_prompt,
    render_system,
    render_user,
    select_moments,
)
from core.llm.validate import (
    Moment,
    WordIndex,
    dedupe_and_rank,
    extract_json,
    snap_moment,
    validate_response,
)
from core.transcribe.base import Segment, Transcript, Word
from core.transcribe.fake import fake_transcript


def words_from(text, start=0.0, step=0.5):
    out = []
    t = start
    for tok in text.split():
        out.append(Word(tok, round(t, 3), round(t + 0.4, 3)))
        t += step
    return out


def transcript_from(words, lang="en"):
    return Transcript(
        lang,
        words[-1].end + 1,
        [Segment(words[0].start, words[-1].end, " ".join(w.text for w in words), words)],
    )


# --- chunking -------------------------------------------------------------------------


def test_build_lines_breaks_on_sentences_gaps_and_length():
    ws = words_from("One two three. Four five")
    ws += [Word("Six", 10.0, 10.3), Word("seven.", 10.4, 10.8)]  # pause > 1s
    ws += words_from(" ".join(["w"] * 30), start=11)
    lines = build_lines(transcript_from(ws), max_words=14)
    assert lines[0].text == "One two three."
    assert lines[1].text == "Four five"
    assert lines[2].text == "Six seven."
    assert all(len(line.words) <= 14 for line in lines)
    assert lines[0].render() == "[L1 0.00-1.40] One two three."
    assert [line.id for line in lines] == list(range(1, len(lines) + 1))
    for line in lines:
        assert line.start == line.words[0].start and line.end == line.words[-1].end


def test_chunk_lines_single_and_overlapping():
    t = fake_transcript(600)
    lines = build_lines(t)
    assert len(chunk_lines(lines, chunk_seconds=1200, overlap_seconds=60)) == 1
    chunks = chunk_lines(lines, chunk_seconds=200, overlap_seconds=30)
    assert len(chunks) >= 3
    assert chunks[0].start == lines[0].start and chunks[-1].end == lines[-1].end
    for a, b in itertools.pairwise(chunks):
        assert b.start < a.end  # overlapp
        assert b.start > a.start  # fremdrift
        assert a.end - a.start <= 200
    assert chunk_lines([], chunk_seconds=100, overlap_seconds=10) == []


def test_chunk_lines_zero_overlap_covers_all():
    lines = build_lines(fake_transcript(300))
    chunks = chunk_lines(lines, chunk_seconds=100, overlap_seconds=0)
    covered = [line for c in chunks for line in c.lines]
    assert set(covered) == set(lines)


# --- snapping ---------------------------------------------------------------------


@pytest.fixture
def index():
    # 60 ord, 0.5 s per ord, setningsslutt hvert 10. ord
    toks = [f"w{i}." if i % 10 == 9 else f"w{i}" for i in range(60)]
    return WordIndex(words_from(" ".join(toks)))


def test_snap_to_nearest_word_boundaries(index):
    s, e = snap_moment(1.1, 9.85, index, min_seconds=5, max_seconds=20)
    assert s == 1.0 and e == 9.9


def test_snap_rejects_far_timestamps(index):
    assert "does not match" in snap_moment(100, 110, index, min_seconds=1, max_seconds=60)
    assert "does not match" in snap_moment(0, 200, index, min_seconds=1, max_seconds=60)


def test_snap_trims_too_long_to_sentence_end(index):
    s, e = snap_moment(0.0, 29.9, index, min_seconds=5, max_seconds=12)
    assert s == 0.0
    assert e == 9.9  # siste setningsslutt (w19 slutter på 9.9) innenfor 12 s


def test_snap_trims_without_sentence_end(index):
    s, e = snap_moment(0.5, 29.9, index, min_seconds=2, max_seconds=3)
    assert e - s <= 3 and e - s >= 2


def test_snap_too_short(index):
    assert "at least" in snap_moment(0.0, 2.4, index, min_seconds=5, max_seconds=20)


def test_snap_end_before_start(index):
    assert "before" in snap_moment(10.0, 5.4, index, min_seconds=1, max_seconds=20)


def test_snap_impossible_trim(index):
    # min > maks oppnåelig innenfor vinduet
    assert "must last" in snap_moment(0.0, 29.9, index, min_seconds=25, max_seconds=0.5)


# --- validering -------------------------------------------------------------------


def _ws():
    toks = [f"w{i}." if i % 10 == 9 else f"w{i}" for i in range(80)]
    return words_from(" ".join(toks))  # 0 .. 39.9


def _clip(start_line, end_line, **kw):
    # _ws(): linje n dekker n*5-5 .. n*5-0.1 sekunder (10 ord à 0,5 s)
    base = {
        "start_line": start_line,
        "end_line": end_line,
        "title": "Tittel",
        "hook": "Krok",
        "score": 80,
        "reason": "r",
    }
    base.update(kw)
    return base


def _validate(payload, **kw):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    args = dict(lines=build_lines(transcript_from(_ws())), min_seconds=5, max_seconds=20)
    args.update(kw)
    return validate_response(text, **args)


def test_valid_response():
    moments, errors = _validate({"clips": [_clip(1, 2), _clip(3, 4, score=60)]})
    assert errors == []
    assert [(m.start, m.end) for m in moments] == [(0.0, 9.9), (10.0, 19.9)]


@pytest.mark.parametrize(
    "text",
    ["not json at all", '{"clips": [', '```json\n{"clips": 5}\n```', "[]"],
)
def test_invalid_json(text):
    moments, errors = _validate(text)
    assert moments == [] and errors


def test_json_extraction_variants():
    assert extract_json('```json\n{"clips": []}\n```') == {"clips": []}
    assert extract_json('Here you go: {"clips": []} hope it helps') == {"clips": []}
    with pytest.raises(ValueError):
        extract_json("nothing")


def test_out_of_bounds_and_bad_fields():
    payload = {
        "clips": [
            _clip(0, 2),  # L0 finnes ikke (ugyldig felt)
            _clip(7, 12),  # utenfor transkripsjonen
            _clip(5, 3),
            _clip(1, 2, score=150),
            {"start_line": "x"},
            _clip(1, 2),
            _clip(1, 2),  # overlapper
            _clip(5, 5),  # for kort
        ]
    }
    moments, errors = _validate(payload)
    assert len(moments) == 1
    joined = " ".join(errors)
    assert "not in the transcript (use L1-L8)" in joined
    assert "comes before start_line" in joined
    assert "invalid fields" in joined
    assert "overlaps" in joined
    assert "at least" in joined


def test_title_truncated_and_whitespace_normalized():
    moments, _ = _validate({"clips": [_clip(1, 2, title="  A   " + "x" * 100, hook=" hei \n du ")]})
    assert len(moments[0].title) == 80 and moments[0].title.endswith("…")
    assert moments[0].hook == "hei du"


def test_no_words():
    _, errors = _validate({"clips": [_clip(1, 2)]}, lines=[])
    assert errors


def test_dedupe_and_rank():
    ms = [
        Moment(0, 20, "a", "", 70, ""),
        Moment(5, 25, "b", "", 90, ""),
        Moment(30, 50, "c", "", 60, ""),
        Moment(60, 80, "d", "", 50, ""),
    ]
    out = dedupe_and_rank(ms, count=2)
    assert [m.title for m in out] == ["b", "c"]


# --- budsjett -----------------------------------------------------------------------


def test_budget():
    b = LLMBudget(max_calls=2, max_tokens=5000)
    b.check(1000, 1000)
    b.record(LLMResponse("x", 1500, 500, "m"), purpose="t")
    assert b.total_tokens == 2000
    with pytest.raises(LLMBudgetExceeded, match="token"):
        b.check(2000, 1500)
    b.record(LLMResponse("x", 10, 10, "m"), purpose="t")
    with pytest.raises(LLMBudgetExceeded, match="kall"):
        b.check(1, 1)
    assert estimate_tokens("a" * 35) == 11


# --- select ---------------------------------------------------------------------------


def _select(client, transcript=None, budget=None, **kw):
    args = dict(
        count=3,
        min_seconds=5,
        max_seconds=20,
        max_revisions=2,
        max_output_tokens=2000,
        chunk_seconds=1200,
        overlap_seconds=60,
    )
    args.update(kw)
    t = transcript or transcript_from(_ws())
    return select_moments(t, client, budget or LLMBudget(10, 10**6), **args)


def test_prompt_renders():
    t = load_prompt()
    lines = build_lines(transcript_from(_ws()))
    chunk = chunk_lines(lines, chunk_seconds=1000, overlap_seconds=0)[0]
    system = render_system(t, chunk=chunk, count=4, min_seconds=15, max_seconds=60)
    assert "between 15 and 60 seconds" in system
    assert "$" not in system
    assert "Up to 4" in system or "up to 4 clips" in system
    user = render_user(chunk, count=4, min_seconds=15, max_seconds=60, language="no")
    assert "[L1 0.00-" in user and "Transcript language: no" in user
    assert "between L1 and L8" in system


def test_select_happy_path_with_revision():
    bad = json.dumps({"clips": [_clip(1, 2), _clip(3, 99)]})
    good = json.dumps({"clips": [_clip(1, 2, score=70), _clip(3, 4, score=95)]})
    client = ScriptedLLMClient([bad, good])
    budget = LLMBudget(10, 10**6)
    moments = _select(client, budget=budget)
    assert [m.score for m in moments] == [95, 70]
    assert budget.calls == 2
    # revisjonen inneholder forrige svar og feilene
    second = client.calls[1]
    assert second[1]["role"] == "assistant" and second[1]["content"] == bad
    assert "L99 is not in the transcript" in second[2]["content"]
    assert "line IDs" in second[2]["content"]


def test_select_keeps_best_partial_after_revisions():
    partial = json.dumps({"clips": [_clip(1, 2), _clip(11, 12)]})
    client = ScriptedLLMClient([partial, "garbage", "garbage"])
    moments = _select(client)
    assert len(moments) == 1 and moments[0].start == 0


def test_select_all_invalid_raises_user_friendly():
    client = ScriptedLLMClient(["nope", "nope", "nope"])
    with pytest.raises(LLMError) as ei:
        _select(client)
    assert "couldn't find any moments" in ei.value.user_message
    assert len(client.calls) == 3


def test_select_budget_enforced():
    client = ScriptedLLMClient(["nope"] * 5)
    with pytest.raises(LLMBudgetExceeded):
        _select(client, budget=LLMBudget(max_calls=2, max_tokens=10**6))
    assert len(client.calls) == 2


def test_select_propagates_llm_errors():
    client = ScriptedLLMClient([TransientLLMError("429")])
    with pytest.raises(TransientLLMError):
        _select(client)


def test_select_too_little_speech():
    with pytest.raises(LLMError, match="for lite tale"):
        _select(ScriptedLLMClient([]), transcript=transcript_from(words_from("hi there.")))


def test_select_empty_transcript():
    with pytest.raises(LLMError):
        _select(ScriptedLLMClient([]), transcript=Transcript("en", 10, []))


def test_select_max_tokens_hint():
    class Cut(ScriptedLLMClient):
        def complete(self, **kw):
            r = super().complete(**kw)
            r.stop_reason = "max_tokens"
            return r

    client = Cut(['{"clips": [', json.dumps({"clips": [_clip(1, 2)]})])
    _select(client)
    assert "cut off" in client.calls[1][2]["content"]


def test_select_multiple_chunks_with_fake_client():
    t = fake_transcript(900)
    moments = _select(
        FakeLLMClient(),
        transcript=t,
        chunk_seconds=300,
        overlap_seconds=30,
        min_seconds=15,
        max_seconds=40,
    )
    assert 1 <= len(moments) <= 3
    for m in moments:
        assert 15 <= m.duration <= 40
    assert candidates_per_chunk(4, 1) == 6
    assert candidates_per_chunk(4, 4) == 3


def test_fake_client_output_is_valid():
    t = fake_transcript(60)
    moments = _select(FakeLLMClient(), transcript=t, min_seconds=10, max_seconds=25)
    assert moments and all(10 <= m.duration <= 25 for m in moments)


# --- Anthropic-klient (mocket SDK) -------------------------------------------------


class FakeSDK:
    def __init__(self, response=None, exc=None):
        self.response = response
        self.exc = exc
        self.kwargs = None
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.kwargs = kwargs
        if self.exc:
            raise self.exc
        return self.response


def _resp(text='{"clips": []}', stop="end_turn"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="fallback"), SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(
            input_tokens=100,
            output_tokens=20,
            cache_read_input_tokens=5,
            cache_creation_input_tokens=None,
        ),
        stop_reason=stop,
        model="claude-opus-5-5",
    )


def test_anthropic_client_request_shape():
    sdk = FakeSDK(_resp())
    c = AnthropicClient(api_key=None, model="claude-opus-5-5", effort="low", sdk_client=sdk)
    r = c.complete(
        system="sys",
        messages=[{"role": "user", "content": "hi"}],
        max_tokens=100,
        json_schema={"type": "object"},
    )
    assert r.text == '{"clips": []}' and r.input_tokens == 105 and r.output_tokens == 20
    assert sdk.kwargs["output_config"] == {
        "effort": "low",
        "format": {"type": "json_schema", "schema": {"type": "object"}},
    }
    assert sdk.kwargs["fallbacks"] == "default"
    assert sdk.kwargs["betas"] == ["server-side-fallback-2026-07-01"]
    assert sdk.kwargs["system"] == "sys"

    sdk2 = FakeSDK(_resp())
    AnthropicClient(api_key=None, model="m", fallbacks=False, sdk_client=sdk2).complete(
        system="s", messages=[], max_tokens=1
    )
    assert "fallbacks" not in sdk2.kwargs and "format" not in sdk2.kwargs["output_config"]

    sdk3 = FakeSDK(_resp())
    AnthropicClient(
        api_key=None, model="claude-haiku-5-5", fallbacks=True, sdk_client=sdk3
    ).complete(system="s", messages=[], max_tokens=1)
    assert "fallbacks" not in sdk3.kwargs and "betas" not in sdk3.kwargs


def test_anthropic_client_refusal():
    c = AnthropicClient(api_key=None, model="m", sdk_client=FakeSDK(_resp(stop="refusal")))
    with pytest.raises(LLMError, match="avslo"):
        c.complete(system="s", messages=[], max_tokens=1)


def _status_error(cls, code):
    import httpx

    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("err", response=httpx.Response(code, request=req), body=None)


def test_anthropic_client_error_mapping():
    import anthropic
    import httpx

    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    cases = [
        (_status_error(anthropic.RateLimitError, 429), TransientLLMError),
        (anthropic.APIConnectionError(request=req), TransientLLMError),
        (_status_error(anthropic.InternalServerError, 500), TransientLLMError),
        (_status_error(anthropic.APIStatusError, 529), TransientLLMError),
        (_status_error(anthropic.BadRequestError, 400), LLMError),
    ]
    for exc, expected in cases:
        c = AnthropicClient(api_key=None, model="m", sdk_client=FakeSDK(exc=exc))
        with pytest.raises(expected) as ei:
            c.complete(system="s", messages=[], max_tokens=1)
        assert type(ei.value) is expected


def test_get_llm_client():
    assert isinstance(get_llm_client(Settings(_env_file=None, llm_backend="fake")), FakeLLMClient)
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
        get_llm_client(Settings(_env_file=None, llm_backend="anthropic"))
    c = get_llm_client(
        Settings(_env_file=None, anthropic_api_key="sk-x", anthropic_model="claude-sonnet-5-5")
    )
    assert isinstance(c, AnthropicClient) and c.model == "claude-sonnet-5-5"


def test_scripted_client_exhausted():
    with pytest.raises(AssertionError):
        ScriptedLLMClient([]).complete(system="", messages=[], max_tokens=1)


@pytest.mark.real_models
@pytest.mark.parametrize(
    ("backend", "env"),
    [
        ("anthropic", "ANTHROPIC_API_KEY"),
        ("openai", "OPENAI_API_KEY"),
        ("gemini", "GEMINI_API_KEY"),
    ],
)
def test_real_provider_selects_moments(backend, env):
    import os

    key = os.environ.get(env)
    if not key:
        pytest.skip(f"ingen {env}")
    client = get_llm_client(Settings(_env_file=None, llm_backend=backend, **{env.lower(): key}))
    moments = _select(
        client, transcript=fake_transcript(120), min_seconds=10, max_seconds=40, count=2
    )
    assert moments and all(10 <= m.duration <= 40 for m in moments)
