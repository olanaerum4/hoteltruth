#!/usr/bin/env python3
"""Interaktivt oppsett av .env: lim inn API-nøkler, resten fylles ut automatisk.

    python3 scripts/setup.py            # spør om nøkler og skriver .env
    python3 scripts/setup.py --check    # tester nøklene i .env mot leverandørene

Bare standardbiblioteket, så skriptet kjører også før `uv sync`.
Nøkler skrives kun til .env (som er i .gitignore), aldri til skjermen eller logger.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / ".env.example"
ENV = ROOT / ".env"

KEYS = [
    ("ANTHROPIC_API_KEY", "Anthropic (Claude)", "https://console.anthropic.com/settings/keys"),
    ("OPENAI_API_KEY", "OpenAI (GPT-6 Luna)", "https://platform.openai.com/api-keys"),
    ("GEMINI_API_KEY", "Google Gemini (visual mode)", "https://aistudio.google.com/apikey"),
    ("PEXELS_API_KEY", "Pexels (B-roll, free)", "https://www.pexels.com/api/"),
    ("PIXABAY_API_KEY", "Pixabay (B-roll, free)", "https://pixabay.com/api/docs/"),
]
PROD_MANAGED = frozenset({"DATABASE_URL", "REDIS_URL", "STORAGE_ROOT"})
LINE = re.compile(r"^\s*([A-Z][A-Z0-9_]*)\s*=(.*)$")


def read_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if path.is_file():
        for raw in path.read_text().splitlines():
            m = LINE.match(raw)
            if m:
                out[m.group(1)] = unquote(m.group(2).strip())
    return out


def unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def quote(value: str) -> str:
    """Enkle anførselstegn rundt verdier med $, så Docker Compose ikke tolker dem som variabler."""
    if "$" in value or "#" in value:
        return "'" + value.replace("'", "") + "'"
    return value


def render(template: str, values: dict[str, str], *, disabled: frozenset[str] = frozenset()) -> str:
    """Fyller inn verdier i malen og beholder kommentarene. Ukjente nøkler legges til sist.

    Nøkler i `disabled` kommenteres ut (settes av compose-filen i stedet)."""
    seen: set[str] = set()
    lines = []
    for raw in template.splitlines():
        m = LINE.match(raw)
        if m and m.group(1) in disabled:
            seen.add(m.group(1))
            lines.append(f"# {raw.strip()}  (settes av docker-compose.prod.yml)")
        elif m and m.group(1) in values:
            seen.add(m.group(1))
            lines.append(f"{m.group(1)}={quote(values[m.group(1)])}")
        else:
            lines.append(raw)
    rest = [k for k in values if k not in seen]
    if rest:
        lines += ["", "# --- Lagt til av setup ---"] + [f"{k}={quote(values[k])}" for k in rest]
    return "\n".join(lines) + "\n"


def choose_backends(values: dict[str, str]) -> tuple[str, str]:
    """Hovedleverandør og reserve ut fra hvilke nøkler som finnes."""
    have = [
        name
        for name, key in (
            ("anthropic", "ANTHROPIC_API_KEY"),
            ("openai", "OPENAI_API_KEY"),
            ("gemini", "GEMINI_API_KEY"),
        )
        if values.get(key)
    ]
    if not have:
        return "fake", ""
    return have[0], (have[1] if len(have) > 1 else "")


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    return answer or default


def yes(answer: str) -> bool:
    return answer.strip().lower() in {"j", "ja", "y", "yes"}


def setup_accounts(values: dict[str, str]) -> None:
    """Kontoer, Stripe og e-post. Hemmeligheter leses uten å vises."""
    current = values.get("ACCOUNTS_ENABLED", "false").lower() == "true"
    if not yes(ask("Slå på kontoer, kvoter og betaling? (j/n)", "j" if current else "n")):
        values["ACCOUNTS_ENABLED"] = "false"
        return
    values["ACCOUNTS_ENABLED"] = "true"
    print(
        "\nStripe (https://dashboard.stripe.com/apikeys). Enter hopper over = ingen betaling ennå."
    )
    for key, label in (
        ("STRIPE_SECRET_KEY", "Stripe secret key (sk_live_… eller sk_test_…)"),
        ("STRIPE_WEBHOOK_SECRET", "Stripe webhook signing secret (whsec_…)"),
    ):
        state = "satt – Enter beholder" if values.get(key) else "tom"
        entered = getpass.getpass(f"{label} ({state}): ").strip()
        if entered:
            values[key] = entered
    values["STRIPE_PUBLISHABLE_KEY"] = ask(
        "Stripe publishable key (pk_live_… eller pk_test_…)",
        values.get("STRIPE_PUBLISHABLE_KEY", ""),
    )
    values["STRIPE_PRICE_PRO"] = ask(
        "Pris-ID for Pro (price_…)", values.get("STRIPE_PRICE_PRO", "")
    )
    values["PLAN_PRO_PRICE_LABEL"] = ask(
        "Pris slik den vises på siden", values.get("PLAN_PRO_PRICE_LABEL", "$9 / month")
    )
    values["STRIPE_PRICE_STUDIO"] = ask(
        "Pris-ID for Studio (Enter = hopp over)", values.get("STRIPE_PRICE_STUDIO", "")
    )
    values["STRIPE_PRICE_TOPUP"] = ask(
        "Pris-ID for ekstraminutter (engangspris, Enter = hopp over)",
        values.get("STRIPE_PRICE_TOPUP", ""),
    )
    print("\nE-post for «glemt passord» (SMTP fra Resend, Postmark, Mailgun e.l.).")
    values["SMTP_HOST"] = ask("SMTP-server (Enter = hopp over)", values.get("SMTP_HOST", ""))
    if values["SMTP_HOST"]:
        values["SMTP_PORT"] = ask("SMTP-port", values.get("SMTP_PORT", "587"))
        values["SMTP_USER"] = ask("SMTP-brukernavn", values.get("SMTP_USER", ""))
        state = "satt – Enter beholder" if values.get("SMTP_PASSWORD") else "tom"
        entered = getpass.getpass(f"SMTP-passord ({state}): ").strip()
        if entered:
            values["SMTP_PASSWORD"] = entered
        values["MAIL_FROM"] = ask("Avsender", values.get("MAIL_FROM", "Snipt <no-reply@localhost>"))


def setup(*, production: bool | None) -> int:
    if not EXAMPLE.is_file():
        print(".env.example mangler", file=sys.stderr)
        return 1
    current = read_env(ENV)
    values = dict(current) if current else read_env(EXAMPLE)
    print("Snipt-oppsett. Trykk Enter for å beholde verdien som står der eller hoppe over.\n")

    for key, label, url in KEYS:
        has = bool(values.get(key))
        state = "satt – Enter beholder" if has else f"hent her: {url}"
        entered = getpass.getpass(f"{label} ({state}): ").strip()
        if entered:
            values[key] = entered

    backend, fallback = choose_backends(values)
    values.setdefault("LLM_BACKEND", backend)
    if not values.get("LLM_BACKEND") or (
        values["LLM_BACKEND"] != "fake"
        and not values.get(f"{values['LLM_BACKEND'].upper()}_API_KEY")
    ):
        values["LLM_BACKEND"] = backend
    if fallback and not values.get("LLM_FALLBACK_BACKEND"):
        values["LLM_FALLBACK_BACKEND"] = fallback
    if values.get("LLM_FALLBACK_BACKEND") == values["LLM_BACKEND"]:
        values["LLM_FALLBACK_BACKEND"] = ""
    print(f"\nLLM: {values['LLM_BACKEND']}" + (f" (reserve: {fallback})" if fallback else ""))
    if values["LLM_BACKEND"] == "fake":
        print("  Ingen LLM-nøkkel: demo-modus med enkel, regelbasert utvelgelse.")

    if production is None:
        production = ask("Sette opp for produksjon på eget domene? (j/n)", "n").lower() in {
            "j",
            "ja",
            "y",
            "yes",
        }
    if production:
        values["ENVIRONMENT"] = "production"
        values["DOMAIN"] = ask("Domene (f.eks. snipt.no)", values.get("DOMAIN", ""))
        values["ACME_EMAIL"] = ask(
            "E-post for HTTPS-sertifikat (Let's Encrypt)", values.get("ACME_EMAIL", "")
        )
        if values["DOMAIN"]:
            values["PUBLIC_BASE_URL"] = f"https://{values['DOMAIN']}"
        if not values.get("POSTGRES_PASSWORD"):
            values["POSTGRES_PASSWORD"] = secrets.token_urlsafe(24)
        # Compose-filen for produksjon setter disse selv.
        for k in PROD_MANAGED:
            values.pop(k, None)

    print()
    setup_accounts(values)

    if values.get("SECRET_KEY", "") in {"", "dev-insecure-change-me"}:
        values["SECRET_KEY"] = secrets.token_urlsafe(48)

    disabled = PROD_MANAGED if production else frozenset()
    ENV.write_text(render(EXAMPLE.read_text(), values, disabled=disabled))
    os.chmod(ENV, 0o600)
    print(f"\nSkrev {ENV} (kun lesbar for deg).")
    print("Test nøklene:  make doctor")
    print(
        "Start:         "
        + ("docker compose -f docker-compose.prod.yml up -d --build" if production else "make dev")
    )
    return 0


# --- Sjekk av nøkler -------------------------------------------------------


def _get(url: str, headers: dict[str, str] | None = None) -> tuple[int, str]:
    if not url.startswith("https://"):
        raise ValueError("kun https")
    req = urllib.request.Request(url, headers={"User-Agent": "snipt-setup", **(headers or {})})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310
            return r.status, r.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(500).decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError) as e:
        return 0, str(e)


def check_key(key: str, value: str, values: dict[str, str]) -> tuple[bool, str]:
    """Gratis kall (modell-lister/søk) som bare bekrefter at nøkkelen virker."""
    q = urllib.parse.quote
    if key == "ANTHROPIC_API_KEY":
        status, body = _get(
            "https://api.anthropic.com/v1/models",
            {"x-api-key": value, "anthropic-version": "2023-06-01"},
        )
        model = values.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
    elif key == "OPENAI_API_KEY":
        status, body = _get(
            "https://api.openai.com/v1/models", {"Authorization": f"Bearer {value}"}
        )
        model = values.get("OPENAI_MODEL", "gpt-6-luna")
    elif key == "GEMINI_API_KEY":
        status, body = _get(
            "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
            {"x-goog-api-key": value},
        )
        model = values.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    elif key == "PEXELS_API_KEY":
        status, body = _get(
            "https://api.pexels.com/videos/search?query=city&per_page=1", {"Authorization": value}
        )
        model = ""
    elif key == "STRIPE_SECRET_KEY":
        price = values.get("STRIPE_PRICE_PRO", "")
        path = f"prices/{q(price)}" if price else "balance"
        status, body = _get(
            f"https://api.stripe.com/v1/{path}", {"Authorization": f"Bearer {value}"}
        )
        if status == 404 and price:
            return False, f"fant ikke prisen {price} – sjekk STRIPE_PRICE_PRO"
        model = ""
        if status == 200 and value.startswith("sk_test_"):
            return True, "OK (testmodus – bytt til sk_live_ før lansering)"
    elif key == "PIXABAY_API_KEY":
        status, body = _get(f"https://pixabay.com/api/videos/?key={q(value)}&q=city&per_page=3")
        model = ""
    else:
        return False, "ukjent nøkkel"
    if status == 200:
        if model and model not in body:
            return True, f"OK (fant ikke {model} i første side av modellisten – sjekk navnet)"
        return True, "OK"
    if status in (401, 403) or (status == 400 and "key" in body.lower()):
        return False, f"avvist ({status}) – feil nøkkel eller mangler tilgang"
    if status == 0:
        return False, f"ingen kontakt ({body})"
    try:
        detail = json.loads(body).get("error", body)
    except ValueError:
        detail = body[:120]
    return False, f"HTTP {status}: {str(detail)[:160]}"


def check() -> int:
    values = read_env(ENV)
    if not values:
        print(".env finnes ikke. Kjør først: make setup", file=sys.stderr)
        return 1
    ok = True
    print("Sjekker nøkler i .env …\n")
    for key, label, _ in KEYS:
        value = values.get(key, "")
        if not value:
            print(f"  –  {label}: ikke satt")
            continue
        good, msg = check_key(key, value, values)
        ok &= good
        print(f"  {'✓' if good else '✗'}  {label}: {msg}")

    if values.get("STRIPE_SECRET_KEY"):
        good, msg = check_key("STRIPE_SECRET_KEY", values["STRIPE_SECRET_KEY"], values)
        ok &= good
        print(f"  {'✓' if good else '✗'}  Stripe: {msg}")

    backend = values.get("LLM_BACKEND", "anthropic")
    problems = []
    if values.get("ACCOUNTS_ENABLED", "").lower() == "true":
        missing = [
            k
            for k in (
                "STRIPE_SECRET_KEY",
                "STRIPE_WEBHOOK_SECRET",
                "STRIPE_PUBLISHABLE_KEY",
                "STRIPE_PRICE_PRO",
            )
            if not values.get(k)
        ]
        if missing:
            print(f"  –  Betaling er av (mangler {', '.join(missing)}). Alle får gratisplanen.")
        if not values.get("SMTP_HOST"):
            print("  –  SMTP er ikke satt: lenker for «glemt passord» havner bare i loggen.")
    if backend != "fake" and not values.get(f"{backend.upper()}_API_KEY"):
        problems.append(f"LLM_BACKEND={backend}, men {backend.upper()}_API_KEY er tom")
    if values.get("ENVIRONMENT") == "production":
        if values.get("SECRET_KEY", "") in {"", "dev-insecure-change-me"}:
            problems.append("SECRET_KEY må settes (kjør make setup)")
        if not values.get("DOMAIN"):
            problems.append("DOMAIN mangler")
        if not values.get("POSTGRES_PASSWORD"):
            problems.append("POSTGRES_PASSWORD mangler")
        if backend == "fake":
            problems.append("LLM_BACKEND=fake i produksjon gir dårlige klipp")
    print()
    for p in problems:
        print(f"  ✗  {p}")
    if ok and not problems:
        print("Alt ser bra ut! 🚀")
        return 0
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="test nøklene i .env")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--production", action="store_true", default=None)
    group.add_argument("--local", dest="production", action="store_false")
    args = parser.parse_args(argv)
    return check() if args.check else setup(production=args.production)


if __name__ == "__main__":
    sys.exit(main())
