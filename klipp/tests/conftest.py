from __future__ import annotations

from pathlib import Path

import pytest

from core.config import Settings


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-real-models",
        action="store_true",
        default=False,
        help="Bruk ekte faster-whisper og Anthropic i stedet for mocks.",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--run-real-models"):
        return
    skip = pytest.mark.skip(reason="krever --run-real-models")
    for item in items:
        if "real_models" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def run_real_models(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--run-real-models"))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
        celery_always_eager=True,
        llm_backend="fake",
        transcriber_backend="fake",
        clip_min_seconds=5,
        clip_max_seconds=30,
        clip_count=3,
        min_video_seconds=5,
        render_concurrency=2,
        output_width=1080,
        output_height=1920,
    )
