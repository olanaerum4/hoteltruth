import pytest
from pydantic import ValidationError

from core.config import Settings, get_settings


def test_defaults_load_without_env(monkeypatch):
    s = Settings(_env_file=None)
    assert s.whisper_model == "small"
    assert s.output_width == 1080 and s.output_height == 1920
    assert s.max_upload_bytes == 2048 * 1024 * 1024
    assert s.max_request_bytes == 2049 * 1024 * 1024


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("CLIP_COUNT", "5")
    monkeypatch.setenv("WHISPER_MODEL", "tiny")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("WHISPER_LANGUAGE", "")
    monkeypatch.setenv("MAX_REQUEST_MB", "")
    s = Settings(_env_file=None)
    assert s.clip_count == 5
    assert s.whisper_model == "tiny"
    assert s.log_level == "DEBUG"
    assert s.anthropic_api_key is not None
    assert s.anthropic_api_key.get_secret_value() == "sk-test"
    assert "sk-test" not in repr(s)
    assert s.whisper_language is None
    assert s.max_request_mb is None


def test_env_file(tmp_path):
    f = tmp_path / ".env"
    f.write_text("CLIP_MAX_SECONDS=45\nMAX_REQUEST_MB=10\n")
    s = Settings(_env_file=f)
    assert s.clip_max_seconds == 45
    assert s.max_request_bytes == 10 * 1024 * 1024


def test_invalid_clip_bounds():
    with pytest.raises(ValidationError, match="CLIP_MIN_SECONDS"):
        Settings(_env_file=None, clip_min_seconds=40, clip_max_seconds=30)


def test_odd_resolution_rejected():
    with pytest.raises(ValidationError, match="partall"):
        Settings(_env_file=None, output_width=1081)


def test_production_requires_secret():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, environment="production")
    Settings(_env_file=None, environment="production", secret_key="x" * 40)


def test_invalid_enum(monkeypatch):
    monkeypatch.setenv("WHISPER_DEVICE", "tpu")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_get_settings_cached():
    get_settings.cache_clear()
    assert get_settings() is get_settings()
    get_settings.cache_clear()


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@h:5432/d", "postgresql+psycopg://u:p@h:5432/d"),
        ("postgresql://u:p@h:5432/d", "postgresql+psycopg://u:p@h:5432/d"),
        ("postgresql+psycopg://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
        ("sqlite:///./data/klipp.db", "sqlite:///./data/klipp.db"),
    ],
)
def test_database_url_gets_psycopg_driver(monkeypatch, given, expected):
    # Railway og lignende plattformer gir adressen uten driver.
    monkeypatch.setenv("DATABASE_URL", given)
    assert Settings(_env_file=None).database_url == expected


def test_railway_files_are_consistent():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    cfg = json.loads((root / "railway.json").read_text())
    start = cfg["deploy"]["startCommand"]
    assert start == "bash scripts/railway-start.sh"
    assert cfg["deploy"]["healthcheckPath"] == "/healthz"
    script = (root / "scripts" / "railway-start.sh").read_text()
    for needed in (
        "alembic upgrade head",
        "celery -A worker.celery_app worker",
        "--beat",
        "uvicorn",
        "${PORT",
    ):
        assert needed in script
