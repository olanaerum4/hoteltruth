"""scripts/setup.py: skriver .env fra malen og sjekker nøkler (nettverk mockes)."""

from __future__ import annotations

import importlib.util
import stat
from pathlib import Path

import pytest

from core.config import Settings

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def setup_mod(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("snipt_setup", ROOT / "scripts" / "setup.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "ENV", tmp_path / ".env")
    return mod


def _answers(monkeypatch, secrets: list[str], inputs: list[str]) -> None:
    s, i = iter(secrets), iter(inputs)
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(s))
    monkeypatch.setattr("builtins.input", lambda prompt="": next(i))


def test_env_example_matches_settings(setup_mod):
    """Alle innstillinger i .env.example finnes i Settings (unntatt compose-variabler)."""
    known = {name.upper() for name in Settings.model_fields}
    compose_only = {"DOMAIN", "ACME_EMAIL", "POSTGRES_PASSWORD", "CELERY_CONCURRENCY"}
    unknown = set(setup_mod.read_env(ROOT / ".env.example")) - known - compose_only
    assert not unknown


def test_local_setup_writes_env(setup_mod, monkeypatch, capsys):
    _answers(monkeypatch, ["", "sk-openai", "", "px-key", ""], ["n"])
    assert setup_mod.setup(production=False) == 0
    env = setup_mod.read_env(setup_mod.ENV)
    assert env["OPENAI_API_KEY"] == "sk-openai" and env["PEXELS_API_KEY"] == "px-key"
    assert env["LLM_BACKEND"] == "openai" and env["LLM_FALLBACK_BACKEND"] == ""
    assert len(env["SECRET_KEY"]) > 40 and env["SECRET_KEY"] != "dev-insecure-change-me"
    assert stat.S_IMODE(setup_mod.ENV.stat().st_mode) == 0o600
    text = setup_mod.ENV.read_text()
    assert "# --- B-roll" in text  # kommentarene fra malen beholdes
    assert "sk-openai" not in capsys.readouterr().out  # nøkler skrives aldri ut
    # .env kan leses av appen
    s = Settings(_env_file=setup_mod.ENV)  # type: ignore[call-arg]
    assert s.llm_backend == "openai" and s.openai_api_key is not None


def test_rerun_keeps_existing_values(setup_mod, monkeypatch):
    _answers(monkeypatch, ["sk-ant", "", "", "", ""], ["n"])
    setup_mod.setup(production=False)
    first = setup_mod.read_env(setup_mod.ENV)
    _answers(monkeypatch, ["", "sk-oai", "", "", ""], ["n"])
    setup_mod.setup(production=False)
    env = setup_mod.read_env(setup_mod.ENV)
    assert env["ANTHROPIC_API_KEY"] == "sk-ant" and env["SECRET_KEY"] == first["SECRET_KEY"]
    assert env["LLM_BACKEND"] == "anthropic" and env["LLM_FALLBACK_BACKEND"] == "openai"


def test_production_setup(setup_mod, monkeypatch):
    _answers(monkeypatch, ["sk-ant", "", "", "", ""], ["snipt.no", "ops@snipt.no", "n"])
    setup_mod.setup(production=True)
    env = setup_mod.read_env(setup_mod.ENV)
    assert env["ENVIRONMENT"] == "production" and env["DOMAIN"] == "snipt.no"
    assert env["PUBLIC_BASE_URL"] == "https://snipt.no"
    assert len(env["POSTGRES_PASSWORD"]) >= 20
    assert "DATABASE_URL" not in env
    assert "# DATABASE_URL=" in setup_mod.ENV.read_text()


def test_no_keys_means_demo_mode(setup_mod, monkeypatch):
    _answers(monkeypatch, [""] * 5, ["n"])
    setup_mod.setup(production=False)
    assert setup_mod.read_env(setup_mod.ENV)["LLM_BACKEND"] == "fake"


def test_check_keys(setup_mod, monkeypatch, capsys):
    setup_mod.ENV.write_text(
        "LLM_BACKEND=anthropic\nANTHROPIC_API_KEY=good\nOPENAI_API_KEY=bad\nPEXELS_API_KEY=good\n"
    )
    calls: list[str] = []

    def fake_get(url, headers=None):
        calls.append(url)
        token = (headers or {}).get("x-api-key") or (headers or {}).get("Authorization", "")
        if "bad" in token:
            return 401, '{"error": "invalid"}'
        return 200, '{"data": [{"id": "claude-haiku-5-5"}]}'

    monkeypatch.setattr(setup_mod, "_get", fake_get)
    assert setup_mod.check() == 1
    out = capsys.readouterr().out
    assert "Anthropic (Claude): OK" in out and "avvist (401)" in out
    assert "Pexels (B-roll, free): OK" in out and "Gemini (visual mode): ikke satt" in out
    assert "good" not in out and "bad" not in out.replace("avvist", "")
    assert any("api.anthropic.com" in c for c in calls)


def test_check_production_problems(setup_mod, monkeypatch, capsys):
    setup_mod.ENV.write_text("ENVIRONMENT=production\nLLM_BACKEND=fake\n")
    assert setup_mod.check() == 1
    out = capsys.readouterr().out
    assert "SECRET_KEY" in out and "DOMAIN mangler" in out and "fake" in out


def test_invalid_key_400_is_reported_as_rejected(setup_mod, monkeypatch):
    monkeypatch.setattr(setup_mod, "_get", lambda url, headers=None: (400, "API key not valid"))
    ok, msg = setup_mod.check_key("GEMINI_API_KEY", "x", {})
    assert not ok and "avvist" in msg


def test_setup_with_accounts_and_stripe(setup_mod, monkeypatch, capsys):
    _answers(
        monkeypatch,
        ["sk-ant", "", "", "", "", "sk_test_123", "whsec_abc", "smtp-pass"],
        [
            "j",
            "pk_test_123",
            "price_pro",
            "",
            "price_studio",
            "price_topup",
            "smtp.resend.com",
            "465",
            "resend",
            "Snipt <hei@snipt.no>",
        ],
    )
    setup_mod.setup(production=False)
    env = setup_mod.read_env(setup_mod.ENV)
    assert env["ACCOUNTS_ENABLED"] == "true" and env["STRIPE_SECRET_KEY"] == "sk_test_123"
    assert env["STRIPE_WEBHOOK_SECRET"] == "whsec_abc" and env["STRIPE_PRICE_PRO"] == "price_pro"
    assert (
        env["PLAN_PRO_PRICE_LABEL"] == "$9 / month" and env["STRIPE_PRICE_TOPUP"] == "price_topup"
    )
    assert env["SMTP_HOST"] == "smtp.resend.com" and env["SMTP_PASSWORD"] == "smtp-pass"
    out = capsys.readouterr().out
    assert "sk_test_123" not in out and "smtp-pass" not in out
    assert "PLAN_PRO_PRICE_LABEL='$9 / month'" in setup_mod.ENV.read_text()
    s = Settings(_env_file=setup_mod.ENV)  # type: ignore[call-arg]
    assert s.billing_enabled and s.smtp_port == 465
    assert (
        s.topup_enabled
        and s.studio_enabled
        and s.plan_pro_price_label == "$9 / month"
        and s.mail_from == "Snipt <hei@snipt.no>"
    )


def test_check_stripe(setup_mod, monkeypatch, capsys):
    setup_mod.ENV.write_text(
        "LLM_BACKEND=fake\nACCOUNTS_ENABLED=true\nSTRIPE_SECRET_KEY=sk_test_1\n"
        "STRIPE_PRICE_PRO=price_missing\n"
    )
    monkeypatch.setattr(setup_mod, "_get", lambda url, headers=None: (404, "{}"))
    assert setup_mod.check() == 1
    out = capsys.readouterr().out
    assert "fant ikke prisen price_missing" in out and "SMTP er ikke satt" in out
    monkeypatch.setattr(setup_mod, "_get", lambda url, headers=None: (200, "{}"))
    ok, msg = setup_mod.check_key("STRIPE_SECRET_KEY", "sk_test_1", {"STRIPE_PRICE_PRO": "p"})
    assert ok and "testmodus" in msg
