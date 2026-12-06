# Arkitektur

```
 Nettleser ──► FastAPI (api/) ──► Postgres (jobber, klipp)
   ▲  │            │  ▲
   │  │ polling    │  └── signerte lenker ◄── LocalStorage (jobs/<id>/…)
   │  ▼            ▼                               ▲
   └── web/      Redis ──► Celery-worker (worker/) ─┘
                              │
                              ▼
                     core/pipeline.py
   download → probe → extract_audio → transcribe → select → render
   (yt-dlp)  (ffprobe) (ffmpeg)       (whisper)   (Claude)  (ffmpeg+libass)
```

## Lag

| Lag | Ansvar | Avhengigheter |
|---|---|---|
| `core/` | All domenelogikk: konfigurasjon, ffmpeg-kall, probe, inndata, transkribering, LLM-valg, undertekster, rendering, lagring og pipeline | Ingen web, DB eller kø (testes isolert, ≥ 80 % dekning) |
| `db/` | SQLAlchemy-modeller (`Job`, `Clip`), sesjoner og repository-funksjoner | SQLAlchemy |
| `migrations/` | Alembic-migreringer | – |
| `api/` | FastAPI: oppretting av jobber, status, ny rendering, signerte filer, konfigurasjon, helse og metrikker. Rate limiting og grense for forespørselsstørrelse | `core`, `db` |
| `worker/` | Celery-oppgaver som binder `core.pipeline` til DB via `DbReporter`, retry og opprydding | `core`, `db` |
| `web/` | Statisk frontend (HTML/CSS/vanilla JS) | API-et |

**Kontoer (valgfritt):** `core/accounts.py` (passord, tilbakestillingstokens og planer), `core/billing.py` (Stripe via REST og webhook-signaturer), `core/mail.py` (SMTP), `api/auth.py` (innlogging, konto, betaling og CSRF-mellomvare) og `api/deps.py` (DB-økt og innlogget bruker). Tabellene `users` og `auth_sessions`, pluss `jobs.user_id`. Forbruk regnes som summen av `duration_seconds` for brukerens jobber denne måneden, minus mislykkede jobber.

`core.pipeline.Pipeline` vet ingenting om databasen. Den rapporterer gjennom `Reporter`-protokollen (`step`, `source_info`, `moments`, `clip_rendered`, `llm_usage`), og `worker.reporter.DbReporter` skriver dette til databasen.

## Dataflyt for en jobb

1. `POST /api/jobs` validerer inndata. Ved opplasting strømmes filen til `jobs/<id>/source.<ext>`, MIME sjekkes og ffprobe kjøres. Ved URL valideres skjema og offentlig IP. Deretter opprettes `Job(status=queued)` og `klipp.process_job` legges i køen.
2. Workeren kjører stegene og oppdaterer `step` og `progress` underveis:
   - **download:** yt-dlp → `source.<ext>` (hoppes over hvis filen finnes).
   - **probe:** ffprobe og validering → `meta.json`.
   - **extract_audio:** 16 kHz mono WAV → `audio.wav`.
   - **transcribe:** faster-whisper med `word_timestamps=True` → `transcript.json`.
   - **select:** fraselinjer med ID-er (`[L12 63.2-66.8] …`) → vinduer → LLM (`LLM_BACKEND`, med valgfri reserve) → validering, linje-ID-er oversatt til eksakte ordgrenser, og revisjon → dedup og rangering → `moments.json`. I visuell modus (`core/visual.py`) lastes en 360p-proxy med 1 bilde/s opp til Gemini, og hele videoen vurderes i ett kall. Klipp upsertes i DB.
   - **enrich:** ett kall for alle klipp gir fargede nøkkelord, emojier og B-roll-søk (`core/llm/enrich.py`). Reglene for avstand og plassering valideres i kode. B-roll hentes fra Pexels/Pixabay (`core/broll.py`) → `enrich.json` og `broll/`. Steget er best effort: feiler det, renderes klippene uten pynt.
   - **render:** parallelt per klipp. Ansiktssporing (MediaPipe, 2 bilder/s, glattet til nøkkelbilder) gir en beskjæring som følger ansiktet (`core/render/face.py`, `crop.py`). En `Timeline` holder rede på kutt fra tekstredigering og oversetter kildetid til klipptid. Alt rendres i én `filter_complex`: segmenter (trim + concat) → crop → scale → B-roll-overlegg → ASS-undertekster → emoji-PNG-er → `clips/clip_NN.mp4` og `thumbs/clip_NN.jpg`.
   - **tekstredigering:** `POST /api/jobs/{id}/clips/{n}/edit` med indeksene til fjernede ord → kuttlisten lagres på klippet (`Clip.cuts`) og klippet rendres på nytt med samme pynt.
3. Frontend poller `GET /api/jobs/{id}` og får signerte lenker når klippene er klare.

## Idempotens

- Hver jobb har sin egen mappe. Alle skrivinger går til en midlertidig fil i samme mappe, som så byttes inn atomisk med `os.replace`. Avbrutte steg etterlater derfor aldri halve filer.
- Hvert steg sjekker om resultatet allerede finnes og hopper over arbeidet. En ny kjøring etter krasj eller retry gjør ikke whisper- eller LLM-kallene på nytt.
- Klipp har en unik nøkkel `(job_id, index)` og upsertes. Klipp som allerede er `ready` rendres ikke på nytt. Ny rendering overskriver samme filnavn.
- En jobb i sluttstatus (`succeeded`, `failed` eller `expired`) kjøres ikke igjen.

## Feilhåndtering

Alle forventede feil er typede (`core/errors.py`). Hver har en `code`, en trygg `user_message` og et `retryable`-flagg:

| Unntak | Kode | Retry |
|---|---|---|
| `InputValidationError` | `invalid_input` | nei |
| `DownloadError` / `TransientDownloadError` | `download_failed` | nei / ja |
| `TranscriptionError` | `transcription_failed` | nei |
| `LLMError` / `TransientLLMError` / `LLMBudgetExceeded` | `llm_failed` / `llm_budget_exceeded` | nei / ja / nei |
| `RenderError` | `render_failed` | nei |

Forbigående feil prøves på nytt inntil 3 ganger med eksponentiell ventetid (15 s, 30 s, 60 s). Ukjente unntak logges med stack trace og vises som `internal_error` med en generell melding. Hvis bare noen av klippene feiler, blir jobben `succeeded` med en advarsel (`partial_render`).

## Samtidighet og ytelse

- API-et gjør bare lette operasjoner. Transkribering og rendering skjer i workeren (`CELERY_CONCURRENCY` prosesser).
- Whisper-modellen lastes én gang per worker-prosess og bufres.
- Rendering innen én jobb går parallelt med `RENDER_CONCURRENCY` ffmpeg-prosesser. Loggkonteksten (`job_id`, `step`) følger med inn i trådene.
- `task_acks_late` og `prefetch_multiplier=1` gjør at en jobb som var i gang når en worker dør, leveres på nytt. Idempotensen gjør dette trygt.

## Lagring og nedlasting

`LocalStorage` lagrer under `STORAGE_ROOT/jobs/<job_id>/`. Nøkler valideres mot path traversal. Bare nøkler som matcher `jobs/<32 hex>/(clips|thumbs)/<fil>` kan signeres, og `/api/files` verifiserer HMAC-SHA256 og utløpstid før filen serveres. Grensesnittet er laget slik at en S3-backend kan legges til uten endringer i pipelinen.
