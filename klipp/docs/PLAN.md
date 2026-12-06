# Klipp – plan

Klipp gjør en lang video (offentlig URL eller opplastet fil) om til 3–5 vertikale kortklipp (1080×1920) med innbrente undertekster. Pipelinen går slik: nedlasting → ffprobe-validering → lydekstraksjon → transkribering med ordtidsstempler (faster-whisper) → valg av øyeblikk med Claude → rendering (klipp, 9:16-beskjæring, ASS-undertekster, miniatyrbilder).

> Merk: Oppdraget jeg fikk startet midt i spesifikasjonen (ved «Konfigurasjon»). Produktbeskrivelse, stack og pipeline-detaljer er derfor utledet fra resten av teksten. Antakelsene står under «Beslutninger» og er lette å endre.

## Beslutninger (standardvalg)

| Område | Valg | Begrunnelse |
|---|---|---|
| Plassering | Egen mappe `klipp/` i dette repoet | Repoet er en samling sideprosjekter; prosjektet blir selvstendig |
| Språk/runtime | Python 3.12+ (testet på 3.13), `uv` for avhengigheter | Raskt, med låsefil |
| API | FastAPI + Uvicorn | Asynkront, typet, OpenAPI gratis |
| Kø | Celery + Redis, Celery beat for opprydding | Kravet nevner Celery |
| DB | PostgreSQL i Docker, SQLite i tester. SQLAlchemy 2 + Alembic | Kravet nevner migreringer |
| Transkribering | `faster-whisper` med `word_timestamps=True`, `small` som standard | Raskt på CPU, ordtidsstempler |
| LLM | Anthropic Python SDK, standardmodell `claude-opus-5-5` (konfigurerbar), effort `low` og server-side fallback | Gode valg til lav pris per jobb; modellen byttes med `ANTHROPIC_MODEL` |
| LLM-output | Ren JSON etter et skjema i prompten, validert med Pydantic og egen revisjonsløkke (feil sendes tilbake til modellen) | Kravet ber eksplisitt om validering og revisjon |
| Rendering | ffmpeg via `subprocess` med argumentlister, `ThreadPoolExecutor` med `RENDER_CONCURRENCY` | Parallelt og trygt |
| Undertekster | Egen ASS-generator med ordvis utheving og tre stiler (`bold`, `clean`, `karaoke`) | Full kontroll og testbart |
| Lagring | `Storage`-grensesnitt med `LocalStorage`; nedlastinger via HMAC-signerte lenker | Aldri rå filstier ut |
| Frontend | Statisk HTML/CSS/vanilla JS servert av FastAPI (`web/`) | Ingen byggesteg, så `make dev` blir enkelt |
| Logging | Egen JSON-formatter med `contextvars` (job_id, step) | Ingen ekstra avhengighet |
| Metrikker | `prometheus_client`, `/metrics` | Enkelt |
| Rate limiting | Minnebasert glidende vindu per IP på `POST /api/jobs` | Kravet tillater dette i v1 |
| MIME-sjekk | `filetype` (magiske bytes) + ffprobe | Ikke bare filendelse |
| Lint/type | `ruff` + `mypy` | `make check` |

## Pakkestruktur

```
klipp/
  core/          domenelogikk uten web/DB-avhengigheter (≥80 % dekning)
    config.py errors.py logging.py metrics.py security.py storage.py
    ffmpeg.py probe.py ingest.py audio.py pipeline.py
    transcribe/  base.py whisper.py fake.py
    llm/         client.py budget.py chunking.py validate.py select.py prompts/select_moments_v1.txt
    subtitles/   ass.py styles.py
    render/      crop.py render.py
  db/            SQLAlchemy-modeller, session, repository
  migrations/    Alembic
  api/           FastAPI-app, ruter, skjemaer, rate limiter
  worker/        Celery-app og oppgaver
  web/           statisk frontend
  tests/         unit/ integration/ e2e/
```

## Milepæler

- **M1** Repo-oppsett, konfigurasjon (`pydantic-settings`, `.env.example`), JSON-logging, Dockerfile + docker-compose, `/healthz`, Makefile (`dev`, `test`, `check`, `lint`, `fmt`), CI-workflow
- **M2** DB-modeller (Job, Clip), Alembic-migrering, lagringsbackend, `POST/GET /api/jobs`, rate limit, signerte lenker
- **M3** Nedlasting med yt-dlp, strømmet opplasting med størrelsesgrense, MIME- og ffprobe-validering, maks lengde
- **M4** Lydekstraksjon (16 kHz mono WAV) og transkribering med ordtidsstempler, lagret som `transcript.json`
- **M5** LLM-valg: chunking, prompt, JSON-validering, revisjon, snapping til ordgrenser, dedup og rangering, token- og kallbudsjett
- **M6** Rendering: klipp, senterbeskjæring til 9:16, ASS-undertekster, innbrenning, miniatyrbilder, parallellitet
- **M7** Celery-orkestrering (kjede av steg), retry for forbigående feil, status-API, ny rendering, opprydningsjobb (beat)
- **M8** Frontend: landingsside, jobbside med polling og steg, resultat-rutenett med forhåndsvisning og stilbytte
- **M9** E2E-test, README, ARCHITECTURE, PROMPTS, finpuss

## Idempotens

Hver jobb har sin egen mappe `jobs/<job_id>/`. Hvert steg skriver til en midlertidig fil og gjør `os.replace` til endelig navn. Et steg hoppes over hvis utdataene allerede finnes (`source.mp4`, `audio.wav`, `transcript.json`, `moments.json`). Klipp lagres med en unik nøkkel `(job_id, index)` og upsertes, så en ny kjøring overskriver i stedet for å duplisere.

## Åpne spørsmål (ikke blokkerende – standardvalg er tatt)

1. Starten av spesifikasjonen manglet. Hvis den beskrev en annen stack (for eksempel React/Next for frontend eller en annen kø), er lagene skilt slik at det kan byttes.
2. Lagring i S3 er ikke implementert i v1. `STORAGE_BACKEND=local` er eneste backend, men grensesnittet er klart for S3.
3. Brukerkontoer og autentisering er utenfor v1. Jobb-ID-er er tilfeldige UUID-er og fungerer som tilgangsnøkkel.
