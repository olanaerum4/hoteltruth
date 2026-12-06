# Lansering – steg for steg

Denne guiden tar Snipt fra repoet til en kjørende tjeneste på eget domene med HTTPS. Regn med en time første gang.

## 1. Skaff API-nøklene

Du trenger minst én LLM-nøkkel. Resten er valgfritt, og funksjonen slås bare av når nøkkelen mangler.

| Nøkkel | Hva den gir | Hvor | Pris |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | Valg av øyeblikk, emojier, farger og B-roll-søk med Claude Haiku 5.5 | <https://console.anthropic.com/settings/keys> | $0.10 / $0.50 per M tokens |
| `OPENAI_API_KEY` | Samme jobb med GPT-6 Luna (alternativ eller reserve) | <https://platform.openai.com/api-keys> | $0.10 / $0.50 per M tokens |
| `GEMINI_API_KEY` | Visuell modus (Gemini ser videoen), eller som tekstmodell | <https://aistudio.google.com/apikey> | $0.30 / $2.50 per M tokens |
| `PEXELS_API_KEY` | B-roll fra stockvideo | <https://www.pexels.com/api/> | Gratis |
| `PIXABAY_API_KEY` | B-roll (alternativ til Pexels) | <https://pixabay.com/api/docs/> | Gratis |

**Tips:** Sett en månedlig brukergrense i dashbordet hos hver LLM-leverandør før lansering. Snipt har egne grenser per jobb (`LLM_MAX_*`), men en grense hos leverandøren er en ekstra sikring.

Med to LLM-nøkler blir den første hovedleverandør og den andre reserve ved nedetid (`LLM_FALLBACK_BACKEND`). Usikker på hvilken som gir best klipp? Kjør blindtesten (`make compare`, se README).

## 2. Lag `.env`

```bash
make setup
```

Skriptet spør om nøklene. Nøklene vises ikke mens du skriver dem inn, og Enter hopper over en nøkkel. Svar `j` på spørsmålet om produksjon og oppgi domene og e-post. Skriptet gjør resten:

- velger LLM-leverandør ut fra hvilke nøkler du la inn
- genererer `SECRET_KEY` og databasepassord
- skriver `.env` med tilgang bare for deg (`chmod 600`)

Du kan kjøre `make setup` på nytt når som helst. Verdiene som står der fra før, beholdes.

Sjekk at nøklene virker:

```bash
make doctor
```

Sjekken bruker gratis kall (modellister og et søk) og bruker ingen tokens.

## 3. Server og domene

- **Server:** en VPS med Docker, for eksempel 4 vCPU og 8 GB RAM. Transkribering og rendering skjer på CPU, så flere kjerner gir raskere jobber. Hetzner, DigitalOcean og lignende fungerer fint.
- **DNS:** lag en A-post (og eventuelt AAAA) for domenet som peker til serverens IP.
- **Brannmur:** åpne port 80 og 443. Caddy trenger port 80 for å hente sertifikatet.

## 4. Start

```bash
git clone <repo> && cd hoteltruth/klipp
make setup        # eller kopier .env fra maskinen din
make prod         # bygger og starter alt i bakgrunnen
make prod-logs    # følg loggene
```

Caddy henter HTTPS-sertifikat fra Let's Encrypt automatisk. Etter et halvt minutt eller så skal `https://<domene>` virke.

**Sjekk at alt fungerer:**

1. `https://<domene>/healthz` svarer `{"status":"ok"}`.
2. Last opp en kort video. Første jobb laster ned whisper-modellen (~480 MB) og ansiktsmodellen (~230 kB), så den tar et par minutter ekstra.
3. Klippene har farget tekst, emojier og eventuelt B-roll, og ansiktet holdes i bildet.

## 5. Drift

- **Sikkerhetskopi:** `make backup` lagrer databasen i `backups/`. Legg det i cron, for eksempel hver natt:
  `0 3 * * * cd /sti/til/klipp && make backup`
  Videofilene slettes uansett etter `RETENTION_HOURS` (48 t), så de trenger ingen backup.
- **Overvåking:** sett opp en gratis oppetidssjekk (UptimeRobot, Better Stack) mot `https://<domene>/healthz`. `/metrics` er bare tilgjengelig internt; Caddy blokkerer den utenfra.
- **Oppdatering:** `git pull && make prod`. Migreringer kjøres automatisk.
- **Kapasitet:** `CELERY_CONCURRENCY` styrer hvor mange jobber som går samtidig, og `RENDER_CONCURRENCY` hvor mange klipp hver jobb renderer parallelt. Start med 2 og 2 på 4 vCPU.

## 6. Før du åpner for publikum

- [ ] Fyll ut `web/terms.html` og `web/privacy.html`. Alt i [KLAMMER] må erstattes, og malene bør leses av en jurist.
- [ ] Sjekk databehandleravtalene hos LLM-leverandørene du bruker. Transkripsjonen sendes dit, og i visuell modus også en lavoppløst kopi av videoen.
- [ ] Ta stilling til nedlasting fra YouTube og andre plattformer. Det kan bryte plattformens vilkår, også for offentlige videoer. Opplasting av egne filer er alltid trygt.
- [ ] Sett brukergrenser hos LLM-leverandørene (se steg 1).
- [ ] Vurder `RATE_LIMIT_JOBS_PER_WINDOW` (5 jobber per time per IP som standard).
- [ ] Kjør en håndfull ekte videoer og se på klippene. Juster eventuelt `CLIP_COUNT`, `CLIP_MAX_SECONDS` og tekststil.

## 7. Naturlige neste steg

Ikke nødvendig for å lansere, men aktuelt når det kommer brukere:

1. **Kontoer og betaling** (for eksempel Stripe) med kvoter per bruker. I dag er tjenesten åpen og begrenses bare per IP.
2. **Rate limiter i Redis**, slik at grensen deles mellom flere API-prosesser og servere.
3. **Objektlagring** (S3/R2) i stedet for lokal disk når du trenger mer enn én server.
4. **Raskere transkribering:** GPU (`WHISPER_DEVICE=cuda`) eller en betalt tjeneste som Deepgram (ca. $0.0043–0.0052 per minutt). Transkribering er i dag det tregeste steget på CPU.
