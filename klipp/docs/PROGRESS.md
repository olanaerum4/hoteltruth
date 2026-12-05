# Fremdrift

## M1 – Repo-oppsett ✅
- `pyproject.toml` med uv-låsefil, ruff, mypy (strict) og pytest-konfigurasjon.
- `core/config.py` (pydantic-settings, validering av grenser, hemmeligheter som `SecretStr`), dokumentert i `.env.example`.
- JSON-logging med `job_id` og `step` på hver linje (fanges når loggposten opprettes) og varighet per steg.
- Prometheus-metrikker på `/metrics`, helsesjekk på `/healthz`.
- Dockerfile + docker-compose (Postgres, Redis, migrering, API, worker, beat). `make dev`, `make test`, `make check`.
- CI-workflow i `.github/workflows/klipp-ci.yml` (i repo-roten).
- Tester: 13 grønne.

## M2 – DB, migreringer, lagring og jobb-API ✅
- Modellene `Job` og `Clip` (unik `(job_id, index)` for idempotent upsert) og Alembic-migrering `0001`.
- `LocalStorage` med beskyttelse mot path traversal, jobbspesifikke mapper og atomiske skrivinger.
- HMAC-signerte nedlastingslenker (`/api/files?k=&e=&s=`) som bare godtar klipp- og miniatyrnøkler.
- `POST /api/jobs` (URL eller fil, krever bekreftede rettigheter), `GET /api/jobs/{id}`, `POST /api/jobs/{id}/clips/{n}/rerender`.
- Minnebasert rate limiter per IP (429 + `Retry-After`) og ASGI-grense for forespørselsstørrelse (413), både med og uten Content-Length.
- Feil vises som `{"error": {"code", "message"}}` – aldri stack traces.

## M3 – Nedlasting og validering ✅
- Opplasting strømmes til disk med størrelsesgrense. MIME sjekkes på magiske bytes (`filetype`), deretter med ffprobe (videostrøm, lydspor, min/maks varighet).
- `validate_url` tillater bare http(s) til offentlige IP-er (SSRF-vern).
- yt-dlp-nedlasting med `match_filter` (maks lengde, ingen direktesendinger), maks filstørrelse og klassifisering av forbigående feil (`TransientDownloadError` prøves på nytt).
- Parsing av ffprobe-output (rotasjon, cover-bilde, fps) med fixtures.
- Tester: 87 grønne.
