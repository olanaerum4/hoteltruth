# Snipt

> **Long videos in, shorts that get watched out.** Paste a link or upload a video; Snipt finds the moments with the strongest hook, crops them to 9:16 and burns in word-by-word captions – ready for TikTok, Reels and Shorts.

*(Kodenavnet i repoet er fortsatt `klipp`. Resten av denne README-en er på norsk.)*

Snipt gjør en lang video om til 3–5 vertikale kortklipp (1080×1920) med innbrente undertekster. Du limer inn en offentlig lenke eller laster opp en fil, og Snipt gjør resten:

1. **Henter** videoen (yt-dlp eller opplasting) og validerer den med ffprobe.
2. **Transkriberer** talen lokalt med faster-whisper, med tidsstempel for hvert ord.
3. **Velger øyeblikk** med Claude, som opptrer som redaktør for kortformatvideo. Svaret valideres og snappes til ordgrenser, og modellen får beskjed om å rette feil.
4. **Renderer** hvert klipp: kutt, 9:16 senterbeskjæring, ASS-undertekster med ordvis utheving og miniatyrbilde.

## Hurtigstart

```bash
cp .env.example .env        # legg inn ANTHROPIC_API_KEY (eller sett LLM_BACKEND=fake for en demo)
make dev                    # Postgres, Redis, migrering, API, worker og beat i Docker
```

Åpne <http://localhost:8000>. API-dokumentasjonen ligger på <http://localhost:8000/api/docs>.

Første jobb laster ned whisper-modellen (`small` ≈ 480 MB) til volumet `klipp-data`. Senere jobber bruker den lagrede modellen.

### Uten Docker

Krever Python 3.11+, [uv](https://docs.astral.sh/uv/), ffmpeg (med libass) og en Redis-server på `localhost:6379`.

```bash
make dev-local              # SQLite + lokal Redis, worker i bakgrunnen, API på :8000
```

### Demo uten API-nøkkel og modell

Sett `LLM_BACKEND=fake` og `TRANSCRIBER_BACKEND=fake` i `.env`. Da kjøres hele pipelinen, inkludert ekte rendering, med deterministiske erstatninger for Claude og whisper. Det er nyttig for å prøve grensesnittet, men undertekstene blir et fast demomanus.

## Tester og kvalitet

```bash
make test        # alle tester (whisper og LLM mockes) + dekningskrav ≥ 80 % på core/
make check       # ruff (lint + format) og mypy --strict
make test-real   # i tillegg ekte faster-whisper (tiny) og Anthropic (krever nett og ANTHROPIC_API_KEY)
```

| Nivå | Hva | Hvor |
|---|---|---|
| Enhet | config, ASS-timing/escaping/linjeskift, chunking og snapping, LLM-validering (ugyldig JSON, tider utenfor grensene, revisjon, budsjett), ffprobe-parsing, lagring, signering, rate limiting, API | `tests/unit` |
| Integrasjon | ekte ffmpeg: lydekstraksjon, rendering (også i en sti med mellomrom og apostrof), hele pipelinen på en generert 60 s video med espeak-ng-tale, retry, idempotens, opprydding, Celery i eager-modus | `tests/integration` |
| E2E | last opp via API-et → poll → last ned → verifiser 1080×1920 og varighet → bytt undertekststil | `tests/e2e` |

Testvideoen lages med ffmpeg (`testsrc2`) og syntetisk tale fra `espeak-ng` hvis den finnes, ellers en sinustone.

## Konfigurasjon

Alle innstillinger leses fra miljøvariabler (se `.env.example`, som dokumenterer hver av dem). De viktigste:

| Variabel | Standard | Beskrivelse |
|---|---|---|
| `LLM_BACKEND` | `anthropic` | Leverandør for valg av øyeblikk: `anthropic`, `openai`, `gemini` eller `fake` |
| `LLM_FALLBACK_BACKEND` | – | Valgfri reserveleverandør ved nedetid eller rate limit |
| `ANTHROPIC_API_KEY` | – | Nøkkel til Claude. Påkrevd når `LLM_BACKEND=anthropic` |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | – / `gpt-6-luna` | OpenAI. Samme pris som Haiku ($0.10/$0.50 per M tokens) |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | – / `gemini-3.5-flash-lite` | Google Gemini ($0.30/$2.50 per M tokens). Trengs også for visuell modus |
| `ANTHROPIC_MODEL` | `claude-haiku-5-5` | Modell for valg av øyeblikk. Haiku er billigst. `claude-sonnet-5-5` eller `claude-opus-5-5` gir trolig bedre utvalg, men koster 20–40 ganger mer |
| `ANTHROPIC_EFFORT` | `low` | Hvor grundig modellen tenker (`low` … `max`). Høyere gir dyrere og tregere kall |
| `LLM_MAX_CALLS_PER_JOB` / `LLM_MAX_TOKENS_PER_JOB` | 8 / 200 000 | Hard grense per jobb. Jobben stoppes med en tydelig feil hvis den nås |
| `WHISPER_MODEL` / `WHISPER_DEVICE` | `small` / `auto` | Modellstørrelse og enhet (`cpu`/`cuda`) |
| `CLIP_COUNT`, `CLIP_MIN_SECONDS`, `CLIP_MAX_SECONDS` | 4, 15, 60 | Antall klipp og grenser for klipplengde |
| `OUTPUT_WIDTH` × `OUTPUT_HEIGHT` | 1080 × 1920 | Utdataoppløsning |
| `DEFAULT_SUBTITLE_STYLE` | `bold` | `bold`, `clean` eller `karaoke` |
| `MAX_UPLOAD_MB`, `MAX_VIDEO_SECONDS` | 2048, 10 800 | Grenser for inndata |
| `RETENTION_HOURS` | 48 | Filer slettes automatisk etter dette (Celery beat, hver time) |
| `RENDER_CONCURRENCY`, `CELERY_CONCURRENCY`, `FFMPEG_THREADS` | 2, 2, 0 | Ytelse |
| `RATE_LIMIT_JOBS_PER_WINDOW` / `RATE_LIMIT_WINDOW_SECONDS` | 5 / 3600 | Nye jobber per IP |
| `SECRET_KEY` | – | Signerer nedlastingslenker. **Må** settes i produksjon (appen nekter å starte uten) |

## Omtrentlig kostnad og tid per jobb

Anslagene gjelder en video på 10 minutter (~1 500 ord) med standardinnstillinger.

| Del | Kostnad | Tid (vanlig bærbar, CPU) |
|---|---|---|
| Transkribering (whisper `small`, lokalt) | 0 kr (egen CPU) | ca. 3–8 min |
| Claude: ~6–7 k input-tokens + ~1–3 k output-tokens (inkludert tenking) | ca. **$0.002** (≈ 2 øre) med Haiku 5.5 ($0.10/$0.50 per M tokens). Sonnet 5.5 ($2/$10): ~$0.03–0.05. Opus 5.5 ($4/$20): ~$0.05–0.10 | 5–30 s |
| Rendering av 4 klipp à 30–60 s | 0 kr | ca. 1–4 min |
| **Totalt** | **under 5 øre med Haiku** | **ca. 5–12 min** |

### Kostnadseksempel i praksis

Tallene er målt på den faktiske prompten: en video på 10 minutter gir ~1 400 ord, 160 linjer og ett LLM-kall på ~4 000–5 000 input-tokens. 30 minutter gir to kall (~12 k tokens) og 60 minutter fire kall (~24 k tokens). Output er JSON-svaret pluss tenking, typisk 1 000–2 500 tokens per kall. «Verst» betyr én revisjonsrunde.

| Per video | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 |
|---|---|---|---|
| 10 min, typisk | $0.001 | $0.02 | $0.05 |
| 10 min, verst | $0.003 | $0.06 | $0.12 |
| 60 min, typisk | $0.006 | $0.13 | $0.27 |

**Eksempel – en skaper med 100 videoer à 30 min i måneden:** Haiku ≈ $0.40 (~4 kr), Sonnet ≈ $7 (~75 kr), Opus ≈ $15 (~160 kr) per måned. Whisper og rendering kjører på egen maskin og koster bare strøm. På en skyserver betaler du for serveren (fast månedspris), ikke per video.

Det faktiske forbruket logges per kall (`llm call` med `input_tokens`/`output_tokens`) og summeres på jobben (`llm_calls`, `llm_input_tokens`, `llm_output_tokens` i databasen). Prometheus-tellerne `klipp_llm_tokens_total` og `klipp_llm_calls_total` ligger på `/metrics`. Lange videoer deles i vinduer på 20 minutter, så kostnaden vokser omtrent lineært med lengden. Grensene i `LLM_MAX_*` stopper løpske jobber.

### Velg modell med blindtest

Haiku 5.5 og GPT-6 Luna koster det samme, og det finnes ingen nøytrale tall for hvem som velger best klipp for akkurat dine videoer. Test det selv:

```bash
make compare BACKENDS="anthropic openai gemini"   # bruker transkripsjonene fra ferdige jobber
open compare-report/report.html
```

Rapporten viser klippene fra hver modell som «Modell A/B/C» i tilfeldig rekkefølge. Gi hvert klipp 1–5, og trykk «Vis fasit» for å se hvilken modell som var hvem, med snittkarakter, kostnad og tid. En backend kan få en annen modell, for eksempel `anthropic:claude-sonnet-5-5`.

## Drift og observerbarhet

- **Logger:** én JSON-linje per hendelse med `job_id` og `step`. Hvert steg logger `step started`/`step finished` med `duration_s`.
- **Metrikker:** `/metrics` (Prometheus): jobber opprettet og ferdige, varighet per steg, LLM-kall og -tokens og renderte klipp.
- **Helsesjekk:** `/healthz`.
- **Feil:** API-et svarer alltid `{"error": {"code", "message"}}` med en forståelig melding. Stack traces logges, men vises aldri.

## Sikkerhet

- ffmpeg og ffprobe kjøres med argumentlister, aldri via shell. Filnavn renses, og stien til undertekstfilen escapes for filtergrafen (testet med mellomrom og apostrof).
- Opplastinger valideres på innhold (magiske bytes), ikke filendelse, og deretter med ffprobe (videostrøm, lydspor og varighet). Forespørselsstørrelsen er begrenset, både med og uten Content-Length.
- URL-er må være http(s) og peke til offentlige IP-adresser (vern mot SSRF). Direktesendinger og for lange videoer avvises før nedlasting.
- Filer serveres bare gjennom API-et via HMAC-signerte, tidsbegrensede lenker til klipp og miniatyrbilder. Filsystemstier eksponeres aldri.
- Opprettelse av jobber er rate-limitet per IP (minnebasert i v1, så grensen gjelder per API-prosess).

## Juridisk ansvar

- **Du er ansvarlig for innholdet.** Brukeren må bekrefte at hen eier videoen eller har tillatelse til å bruke og redigere den. Bekreftelsen lagres på jobben (`rights_confirmed`).
- **Nedlasting fra tredjepartsplattformer** (for eksempel YouTube) kan bryte plattformens vilkår, selv om videoen er offentlig. Driv tjenesten bare for innhold du har rett til å laste ned, og vurder å begrense hvilke domener som tillates.
- **Personopplysninger:** videoer og transkripsjoner kan inneholde personopplysninger. Transkripsjonen sendes til Anthropic for valg av øyeblikk, så sjekk databehandleravtale og retningslinjer for oppbevaring hos leverandøren. Lokale filer slettes etter `RETENTION_HOURS`.
- **Lisenser:** ffmpeg (LGPL/GPL avhengig av bygget), yt-dlp (Unlicense), faster-whisper (MIT) og Whisper-modellene (MIT). Bruken av Claude reguleres av Anthropics vilkår.

## Mer dokumentasjon

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) – komponenter, dataflyt, idempotens og feilhåndtering
- [docs/PROMPTS.md](docs/PROMPTS.md) – prompten for valg av øyeblikk, validering og revisjon
- [docs/PLAN.md](docs/PLAN.md) og [docs/PROGRESS.md](docs/PROGRESS.md) – plan og fremdrift per milepæl
