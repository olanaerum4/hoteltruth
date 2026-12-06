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
def settings(tmp_path: Path):  # type: ignore[no-untyped-def]
    s = Settings(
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
        render_concurrency=3,
        ffmpeg_preset="ultrafast",
        crop_mode="center",
        face_model_path=tmp_path / "models" / "face.tflite",
        output_width=1080,
        output_height=1920,
    )
    yield s
    from db.session import get_engine, get_sessionmaker

    if get_engine.cache_info().currsize:
        get_engine(s.database_url).dispose()
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """60 sekunders testvideo med syntetisk tale."""
    from tests.media import make_test_video

    return make_test_video(tmp_path_factory.mktemp("media") / "sample video.mp4", seconds=60)


@pytest.fixture(scope="session")
def short_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from tests.media import make_test_video

    return make_test_video(tmp_path_factory.mktemp("media") / "short.mp4", seconds=8, speech=False)


def migrate(database_url: str) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    cfg.attributes["skip_logging"] = True
    command.upgrade(cfg, "head")


class RecordingDispatcher:
    def __init__(self) -> None:
        self.jobs: list[str] = []
        self.rerenders: list[tuple[str, int, str]] = []

    def process_job(self, job_id: str) -> None:
        self.jobs.append(job_id)

    def rerender_clip(self, job_id: str, index: int, style: str) -> None:
        self.rerenders.append((job_id, index, style))


@pytest.fixture
def migrated_settings(settings: Settings) -> Settings:
    migrate(settings.database_url)
    return settings


@pytest.fixture
def dispatcher() -> RecordingDispatcher:
    return RecordingDispatcher()


@pytest.fixture
def client(migrated_settings: Settings, dispatcher: RecordingDispatcher):
    from fastapi.testclient import TestClient

    from api.main import create_app

    return TestClient(create_app(migrated_settings, dispatcher=dispatcher))
