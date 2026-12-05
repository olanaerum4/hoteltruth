# Fremdrift

## M1 – Repo-oppsett ✅
- `pyproject.toml` med uv-låsefil, ruff, mypy (strict) og pytest-konfigurasjon.
- `core/config.py` (pydantic-settings, validering av grenser, hemmeligheter som `SecretStr`), dokumentert i `.env.example`.
- JSON-logging med `job_id` og `step` på hver linje (fanges når loggposten opprettes) og varighet per steg.
- Prometheus-metrikker på `/metrics`, helsesjekk på `/healthz`.
- Dockerfile + docker-compose (Postgres, Redis, migrering, API, worker, beat). `make dev`, `make test`, `make check`.
- CI-workflow i `.github/workflows/klipp-ci.yml` (i repo-roten).
- Tester: 13 grønne.
