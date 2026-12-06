"""Visuell modus: proxy-video, opplasting til Gemini (mocket) og valg med video."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from core import visual
from core.errors import LLMError, TransientLLMError
from core.llm.budget import LLMBudget
from core.probe import probe
from core.transcribe.fake import fake_transcript

pytestmark = pytest.mark.integration


class FakeFiles:
    def __init__(self, states: list[str]) -> None:
        self.states = states
        self.deleted: list[str] = []
        self.uploaded: list[str] = []

    def upload(self, *, file: str, config: Any) -> Any:
        self.uploaded.append(file)
        assert config.mime_type == "video/mp4"
        return SimpleNamespace(
            name="files/abc",
            uri="https://gemini/files/abc",
            state=SimpleNamespace(name=self.states.pop(0)),
        )

    def get(self, *, name: str) -> Any:
        return SimpleNamespace(
            name=name,
            uri="https://gemini/files/abc",
            state=SimpleNamespace(name=self.states.pop(0)),
        )

    def delete(self, *, name: str) -> None:
        self.deleted.append(name)


class FakeSDK:
    def __init__(self, states: list[str], answer: str) -> None:
        self.files = FakeFiles(states)
        self.calls: list[dict[str, Any]] = []
        self.answer = answer
        self.models = SimpleNamespace(generate_content=self._gen)

    def _gen(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return SimpleNamespace(
            text=self.answer,
            candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name="STOP"))],
            usage_metadata=SimpleNamespace(
                prompt_token_count=50_000, candidates_token_count=300, thoughts_token_count=0
            ),
            model_version="gemini-3.5-flash-lite",
        )


def test_make_proxy_is_small_and_silent(sample_video, tmp_path):
    out = visual.make_proxy(sample_video, tmp_path / "v" / "proxy.mp4")
    info = probe(out)
    assert info.height == 360 and not info.has_audio
    assert out.stat().st_size < sample_video.stat().st_size
    assert visual.make_proxy(sample_video, out) == out  # gjenbrukes


def test_upload_waits_until_active(tmp_path):
    sdk = FakeSDK(["PROCESSING", "PROCESSING", "ACTIVE"], "")
    slept: list[float] = []
    f = visual.upload_video(sdk, tmp_path / "p.mp4", sleep=slept.append)
    assert f.state.name == "ACTIVE" and len(slept) == 2

    with pytest.raises(LLMError, match="FAILED"):
        visual.upload_video(
            FakeSDK(["PROCESSING", "FAILED"], ""), tmp_path / "p.mp4", sleep=lambda s: None
        )
    with pytest.raises(TransientLLMError):
        visual.upload_video(
            FakeSDK(["PROCESSING"] * 10, ""),
            tmp_path / "p.mp4",
            timeout=6,
            poll=3,
            sleep=lambda s: None,
        )


def test_select_moments_visual(sample_video, tmp_path, settings):
    answer = json.dumps(
        {
            "clips": [
                {
                    "start_line": 2,
                    "end_line": 4,
                    "title": "On screen",
                    "hook": "h",
                    "score": 77,
                    "reason": "A visual reveal.",
                }
            ]
        }
    )
    sdk = FakeSDK(["ACTIVE"], answer)
    budget = LLMBudget(5, 10**6)
    moments = visual.select_moments_visual(
        fake_transcript(60), sample_video, tmp_path, settings, budget, sdk=sdk, sleep=lambda s: None
    )
    assert len(moments) == 1 and moments[0].title == "On screen"
    call = sdk.calls[0]
    first = call["contents"][0]
    assert first.parts[0].file_data.file_uri == "https://gemini/files/abc"
    assert first.parts[0].video_metadata.fps == 1
    assert "Visual mode" in call["config"].system_instruction
    assert call["config"].media_resolution.name == "MEDIA_RESOLUTION_LOW"
    assert sdk.files.deleted == ["files/abc"]
    assert budget.input_tokens == 50_000


def test_select_moments_visual_cleans_up_on_error(sample_video, tmp_path, settings):
    sdk = FakeSDK(["ACTIVE"], "garbage")
    with pytest.raises(LLMError):
        visual.select_moments_visual(
            fake_transcript(60), sample_video, tmp_path, settings, LLMBudget(5, 10**6), sdk=sdk
        )
    assert sdk.files.deleted == ["files/abc"]


def test_visual_requires_key(settings):
    with pytest.raises(LLMError):
        visual._sdk(settings)
