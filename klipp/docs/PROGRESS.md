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

## M4 – Lydekstraksjon og transkribering ✅
- `extract_audio`: 16 kHz mono PCM-WAV med ffmpeg (atomisk skriving).
- `Transcript`/`Segment`/`Word` med JSON-serialisering og normalisering (monotone, ikke-overlappende ordtider).
- `FasterWhisperTranscriber` (`word_timestamps=True`, VAD, modellen bufres per prosess) og `FakeTranscriber` for tester og demo.
- Testen mot ekte whisper (`--run-real-models`) kunne ikke kjøres i dette miljøet fordi huggingface.co er blokkert av nettverksproxyen. Den er klar til å kjøres lokalt.

## M5 – LLM-valg av øyeblikk ✅
- Prompten `core/llm/prompts/select_moments_v1.txt` har redaktørrolle, kriterier, regler, transkripsjonsformat og tre few-shot-eksempler (inkludert et norsk eksempel og et «ingen gode klipp»-eksempel).
- Transkripsjonen deles i fraselinjer `[START-END] tekst` der start og slutt er eksakte ordgrenser. Lange videoer chunkes i overlappende vinduer.
- Validering: JSON-uttrekk (tåler kodegjerder), Pydantic-skjema, grenser for vinduet, start < slutt og overlapp. Tidsstempler snappes til nærmeste ordgrense (toleranse 1,5 s), for lange klipp kuttes på siste setningsslutt og for korte avvises.
- Revisjon: ved feil sendes forrige svar og en punktliste med feil tilbake, opptil `LLM_MAX_REVISIONS` ganger. Beste delvise resultat beholdes.
- Kandidater fra alle chunks dedupliseres (overlapp > 30 %) og rangeres etter score.
- Kostnadskontroll: `LLMBudget` håndhever maks kall og tokens per jobb før hvert kall og logger tokenforbruket per kall.
- `AnthropicClient` med structured outputs (`output_config.format`), effort, server-side fallback og mapping av SDK-feil til `TransientLLMError`/`LLMError`. `FakeLLMClient` gjør det mulig å kjøre en demo uten API-nøkkel.

## M6 – Rendering ✅
- ASS-generator: grupperer ord i korte undertekstbiter (setningsslutt, pauser, maks tegn og varighet), balansert linjeskift med dynamisk programmering, tider relative til klippstart og avgrenset til klippet, og escaping av `{ } \`.
- Tre stiler (`bold` med gul utheving av aktivt ord, `clean` med boks bak teksten, `karaoke` med grønn «pop»-utheving). Størrelsene er relative til videohøyden.
- 9:16 senterbeskjæring med partallsdimensjoner, deretter skalering til `OUTPUT_WIDTH×OUTPUT_HEIGHT` (1080×1920).
- `subtitles`-filteret får stien escapet i to nivåer (opsjon + filtergraf). Integrasjonstesten renderer i en mappe med mellomrom og apostrof.
- Miniatyrbilde (540 px bredt) hentes fra det ferdige klippet, slik at underteksten synes.
- Parallell rendering med `ThreadPoolExecutor(RENDER_CONCURRENCY)`. Loggkonteksten følger med inn i trådene. Jobben feiler bare hvis alle klippene feiler.
- Testene verifiserer oppløsning, varighet, codec, at undertekstene faktisk er brent inn (pikselsammenligning) og at ny rendering er idempotent.

## M7 – Orkestrering, retry, status og opprydding ✅
- `core/pipeline.py` kjører stegene download → probe → extract_audio → transcribe → select → render. Hvert steg logges med varighet og hopper over arbeid som allerede er gjort (`source.*`, `audio.wav`, `transcript.json`, `moments.json`, ferdige klipp).
- `worker/tasks.py`:
  - `klipp.process_job` gjør inntil 3 nye forsøk med eksponentiell ventetid for forbigående feil (nedlasting, LLM 429/5xx). Permanente feil gir `failed` med en brukervennlig melding, og ukjente feil gir `internal_error` uten detaljer.
  - `klipp.rerender_clip` renderer ett klipp på nytt med en ny undertekststil.
  - `klipp.cleanup_expired` (Celery beat, hver time) sletter filer etter `RETENTION_HOURS`, markerer jobber som `expired` og fjerner foreldreløse mapper.
- Tokenforbruket akkumuleres per jobb (også på tvers av forsøk) og vises i databasen.
- Integrasjonstester: hele pipelinen på en 60 s video med espeak-ng-tale, idempotent ny kjøring (ingen nye LLM-/whisper-kall), retry-stien, opprydding og Celery i eager-modus.

## M8 – Frontend ✅
- Statisk HTML/CSS/JS (`web/`) servert av FastAPI. Ingen byggesteg.
- Landingsside: ett felt for lenke eller fil (dra-og-slipp eller «Velg fil»), valg av undertekststil, avkrysning for rettigheter, validering på klientsiden og opplastingsfremdrift (XHR).
- Jobbside: polling (2–3 s, eksponentiell backoff ved nettverksfeil, roligere i bakgrunnsfane), fremdriftslinje, stegindikator med `aria-current`, tydelig feiltilstand, «ikke funnet»-tilstand og advarsel ved delvis rendering.
- Resultat: rutenett med forhåndsvisning (video med miniatyrbilde som poster), tittel, score, krok, varighet, nedlastingsknapp og bytte av undertekststil med ny rendering. Videokilden byttes bare når klippet faktisk endres, så avspillingen ikke avbrytes.
- Tilgjengelighet: skip-lenke, synlig fokusmarkering, `aria-live` på status, etiketter på alle kontroller, god kontrast i lyst og mørkt tema og `prefers-reduced-motion`.
- Verifisert manuelt med Playwright mot en ekte stack (uvicorn + Celery-worker + Redis): opplasting → fremdrift → 3 klipp → ny rendering. Ingen feil i konsollen, og visningen er sjekket på mobil.

## M9 – E2E, dokumentasjon og finpuss ✅
- E2E-test: laster opp via API-et, poller til jobben er ferdig, laster ned hvert klipp via signert lenke og verifiserer 1080×1920, varighet innenfor grensene, lydspor og miniatyrbilde. Deretter byttes undertekststil og testen venter på ny rendering. En egen test viser at mislykkede jobber gir en forståelig feilmelding.
- README (oppsett, konfigurasjon, kostnader, sikkerhet og juridisk ansvar), ARCHITECTURE og PROMPTS.
- Testene rydder opp i databaseforbindelser (ingen ResourceWarnings).
- Status: `make check` er grønn og `make test` gir 180 tester bestått og 2 hoppet over (krever `--run-real-models`). Dekningen på `core/` er 99 %.

### Ikke verifisert i dette miljøet
- `docker compose up` / `make dev`: Docker-daemonen er ikke tilgjengelig her. `docker compose config` validerer, men imaget er ikke bygget.
- Ekte whisper og Anthropic (`make test-real`): huggingface.co er blokkert av nettverksproxyen, og ingen API-nøkkel er satt. Hele stacken er kjørt lokalt (uvicorn + Celery + Redis) med fake-backends.

## M10 – Flere leverandører og blindtest ✅
- `LLM_BACKEND` = `anthropic` | `openai` | `gemini` | `fake`, med valgfri reserveleverandør ved nedetid.
- `make compare`: blind sammenligning av modeller på ferdige jobber (rapport med skjulte navn, karakterer og kostnad).

## M11 – Bedre klipp ✅
- Prompt v2: modellen peker på linje-ID-er, ikke tidsstempler, så klippene treffer eksakte ordgrenser.
- Ansiktsfølgende 9:16-beskjæring med MediaPipe, med glatting og minimum skuddlengde.
- Pynting: fargede nøkkelord, emojier (fargerendret med Noto Color Emoji) og B-roll fra Pexels/Pixabay.
- Visuell modus: Gemini ser en lavoppløst video (1 bilde/s) i tillegg til transkripsjonen.
- Tekstredigering: klikk bort ord, så kuttes de ut av videoen, og tekstingen følger med.

## M12 – Klar for lansering ✅
- `make setup` (nøkler → `.env`, genererer hemmeligheter) og `make doctor` (tester nøklene med gratis kall).
- `docker-compose.prod.yml` + `Caddyfile`: automatisk HTTPS, restart-policyer, databasepassord fra `.env`, Redis med persistens, loggrotasjon og `/metrics` sperret utenfra.
- Sikkerhetshoder (CSP, HSTS m.m.), maler for vilkår og personvern, `make backup`.
- CI bygger Docker-imaget og røyktester det.
- [docs/LAUNCH.md](LAUNCH.md): steg for steg, sjekkliste og neste steg.

### Ikke verifisert i dette miljøet
- Docker-bygget: daemonen kjører her, men debian-pakkebrønnen er blokkert av nettverksproxyen. CI-jobben `docker` bygger og røyktester imaget på GitHub. `docker compose -f docker-compose.prod.yml config` validerer.
- Ekte kall til OpenAI, Gemini, Pexels og Pixabay: ingen nøkler her. Klientene er testet mot mockede SDK-er og svarformater. `make doctor` gir ekte svar så snart nøklene er lagt inn.

## M13 – Kontoer, kvoter og betaling ✅
- `ACCOUNTS_ENABLED`: registrering og innlogging med e-post og passord (scrypt), økter i HttpOnly-cookie, «glemt passord» via SMTP og sletting av konto.
- Planer: Free og Pro med minutter per måned, maks videolengde, visuell modus for Pro og grense for samtidige jobber. Sjekkes ved opplasting og på nytt i workeren når lengden på en URL-video er kjent.
- Stripe Checkout, kundeportal og signerte webhooks via REST-API-et (ingen SDK).
- Frontend: innlogging/registrering, kontoside med forbruk og videoliste, prisseksjon, kvotelinje i skjemaet. Verifisert i nettleser (desktop og mobil) med ekte jobb.
- `make setup` spør om Stripe og SMTP, og `make doctor` sjekker Stripe-nøkkelen og pris-ID-en.

### Ikke verifisert i dette miljøet
- Ekte Stripe-kall og -webhooks (ingen nøkler her). Formatene er testet med mockede svar og signaturer laget etter Stripes oppskrift. Test kjøpet i Stripe-testmodus før lansering (se LAUNCH.md).
- Ekte SMTP-utsending.
