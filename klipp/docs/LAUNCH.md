# Lansering – steg for steg

Denne guiden tar Snipt fra repoet til en kjørende tjeneste på eget domene med HTTPS. Regn med en time første gang.

> **Vil du slippe server og terminal?** Følg [RAILWAY.md](RAILWAY.md) i stedet. Der klikker du alt sammen i nettleseren på rundt 15 minutter. Resten av denne guiden gjelder egen server.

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

## 2b. Kontoer og betaling (valgfritt)

Med `ACCOUNTS_ENABLED=true` må brukerne logge inn. De får en gratisplan med et visst antall minutter video per måned og kan oppgradere til Pro via Stripe. `make setup` spør om alt dette.

**Google-innlogging (valgfritt), én gang:**

1. Gå til <https://console.cloud.google.com>, lag et prosjekt (for eksempel «Snipt»).
2. **APIs & Services → OAuth consent screen** (Google Auth Platform → Branding): appnavn «Snipt», support-e-post, logo hvis du vil, og lenker til `/privacy.html` og `/terms.html`. Brukertype **External**. Under **Audience** trykker du **Publish app**, ellers kan bare testbrukere logge inn. Med bare `openid` og `email` trengs ingen gjennomgang fra Google.
3. **Clients → Create client → Web application**:
   - Authorized JavaScript origins: `https://www.sniptclips.com`
   - Authorized redirect URIs: `https://www.sniptclips.com/api/auth/google/callback`
4. Kopier Client ID til `GOOGLE_CLIENT_ID` og Client secret til `GOOGLE_CLIENT_SECRET`.

Knappen «Continue with Google» vises bare når begge er satt. Finnes det allerede en konto med samme e-post, logges brukeren inn på den. Nye Google-kontoer har ikke passord, men kan lage et med «Forgot password?».

**Stripe, én gang:**

1. Lag en konto på <https://dashboard.stripe.com>. Start i **testmodus** (`sk_test_…`), så du kan prøve med testkortet `4242 4242 4242 4242`.
2. **Produkter og priser:**
   - Product catalog → Add product → «Snipt Pro», månedlig pris (for eksempel 9 $ som lanseringstilbud). Kopier pris-ID-en (`price_…`) til `STRIPE_PRICE_PRO`.
   - Gjør det samme for «Snipt Studio» (for eksempel 34,90 $) og kopier pris-ID-en til `STRIPE_PRICE_STUDIO`.
   - **Når tilbudet er over:** lag en ny Pro-pris på 15 $ og sett `STRIPE_PRICE_PRO=price_ny,price_gammel`. Nye kunder betaler 15 $, mens de som kjøpte på tilbud beholder 9 $ og fortsatt får Pro. Fjern `PLAN_PRO_REGULAR_PRICE_LABEL` og sett `PLAN_PRO_PRICE_LABEL='$15 / month'`.
   **Ekstraminutter (valgfritt):** Add product → «100 ekstra minutter», **engangspris** (One-off, for eksempel 3 $). Kopier pris-ID-en til `STRIPE_PRICE_TOPUP`. Pro-brukere får da en knapp på kontosiden.
3. **API-nøkler:** Developers → API keys → Secret key → `STRIPE_SECRET_KEY`, og Publishable key (`pk_…`) → `STRIPE_PUBLISHABLE_KEY`. Betalingsskjemaet på `/checkout.html` trenger begge.
4. **Webhook:** Developers → Webhooks → Add endpoint
   - URL: `https://<domene>/api/billing/webhook`
   - Hendelser: `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`
   - Kopier «Signing secret» (`whsec_…`) til `STRIPE_WEBHOOK_SECRET`.
5. **Kundeportal:** Settings → Billing → Customer portal → aktiver. Der kan kundene si opp, bytte kort og laste ned kvitteringer. Slå også på **«Customers can switch plans»** og legg til Pro og Studio, så kundene kan bytte mellom dem.
6. Når alt virker: gjenta trinn 2–5 i **live**-modus og bytt til `sk_live_…`-nøklene.

Lokalt kan du teste webhooks med Stripe CLI: `stripe listen --forward-to localhost:8000/api/billing/webhook`.

**Planene** styres i `.env`: `PLAN_FREE_MINUTES` (30), `PLAN_PRO_MINUTES` (300), maks videolengde per plan og pristeksten `PLAN_PRO_PRICE_LABEL`. Mislykkede jobber teller ikke, og kvoten nullstilles den 1. hver måned. Kjøpte ekstraminutter (`TOPUP_MINUTES`, 100) legges oppå kvoten og gjelder ut måneden de kjøpes i. Visuell modus er bare for Pro.

**E-post:** «Glemt passord» sender en lenke via SMTP. Alle vanlige tjenester fungerer (Resend, Postmark, Mailgun, SendGrid). Uten SMTP skrives lenken til loggen, noe som er greit under testing.

Uten Stripe-nøkler fungerer kontoer og kvoter fortsatt, men alle får gratisplanen og oppgraderingsknappen vises ikke.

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
4. Med kontoer: lag en konto, se at minuttene telles på kontosiden, og oppgrader med testkortet `4242 4242 4242 4242`. Planen skal bli Pro i løpet av noen sekunder (det er webhooken som gjør dette).

## 4b. Frontend på Vercel (valgfritt)

Vercel-prosjektet **snipt** publiserer `klipp/web` (forsiden, priser, innlogging og jobbsider) automatisk ved hver push. Videobehandlingen kan ikke kjøre på Vercel, så den trenger serveren fra steg 3–4. Uten backend viser siden «Snipt is opening soon».

Når serveren kjører på for eksempel `https://api.snipt.no`:

1. Legg dette i `klipp/web/vercel.json`, slik at Vercel sender `/api/*` videre til serveren. Da ser nettleseren alt som ett nettsted, og innloggings-cookien fungerer:
   ```json
   "rewrites": [{ "source": "/api/:path*", "destination": "https://api.snipt.no/api/:path*" }]
   ```
2. Sett `ALLOWED_ORIGINS=https://<vercel-domenet>` (og eget domene, hvis du kobler det til Vercel) i serverens `.env`, og kjør `make prod`.
3. Sett `PUBLIC_BASE_URL` til adressen brukerne ser (Vercel-domenet), slik at lenker i e-post og Stripe peker riktig.

Enklest er likevel å la serveren servere alt (steg 4). Da trengs ikke Vercel.

## 4c. Eksempelklipp på forsiden (valgfritt)

Legg opptil tre korte, stumme klipp (9:16, helst under 3 MB hver) i `web/examples/`
som `.mp4`. De vises i telefonene på forsiden, i alfabetisk rekkefølge, og spilles av i
loop. Bruk bare klipp du har rettighetene til (eget opptak eller stock fra f.eks. Pexels).
Uten filer vises de tegnede telefonene som før.

Klippene som ligger der nå er fra Pexels (fri lisens, kreditering ikke påkrevd), kuttet til
9:16 og med Snipt-teksting brent inn: pexels.com/video/4540101 (podkast),
pexels.com/video/7914829 (gamer) og pexels.com/video/6617461 (vlogger).

## 5. Drift

- **Sikkerhetskopi:** `make backup` lagrer databasen i `backups/`. Legg det i cron, for eksempel hver natt:
  `0 3 * * * cd /sti/til/klipp && make backup`
  Videofilene slettes uansett etter `RETENTION_HOURS` (48 t), så de trenger ingen backup.
- **Overvåking:** sett opp en gratis oppetidssjekk (UptimeRobot, Better Stack) mot `https://<domene>/healthz`. `/metrics` er bare tilgjengelig internt; Caddy blokkerer den utenfra.
- **Oppdatering:** `git pull && make prod`. Migreringer kjøres automatisk.
- **Kapasitet:** `CELERY_CONCURRENCY` styrer hvor mange jobber som går samtidig, og `RENDER_CONCURRENCY` hvor mange klipp hver jobb renderer parallelt. Start med 2 og 2 på 4 vCPU.

## 6. Før du åpner for publikum

- [x] `web/terms.html` og `web/privacy.html` er fylt ut (SniptClips, hello@sniptclips.com). Legg til org.nr. når et ENK er registrert, og la gjerne en jurist lese dem.
- [ ] Sjekk databehandleravtalene hos LLM-leverandørene du bruker. Transkripsjonen sendes dit, og i visuell modus også en lavoppløst kopi av videoen.
- [ ] Ta stilling til nedlasting fra YouTube og andre plattformer. Det kan bryte plattformens vilkår, også for offentlige videoer. Opplasting av egne filer er alltid trygt.
- [ ] Sett brukergrenser hos LLM-leverandørene (se steg 1).
- [ ] Vurder `RATE_LIMIT_JOBS_PER_WINDOW` (5 jobber per time per IP som standard).
- [ ] Med betaling: test hele kjøpet i Stripe-testmodus, og bytt så til live-nøkler. Skriv inn angrerett og refusjon i vilkårene.
- [ ] Kjør en håndfull ekte videoer og se på klippene. Juster eventuelt `CLIP_COUNT`, `CLIP_MAX_SECONDS` og tekststil.

## 7. Naturlige neste steg

Ikke nødvendig for å lansere, men aktuelt når det kommer brukere:

1. **Vannmerke eller lavere oppløsning på gratisplanen** for å gjøre Pro mer attraktivt, og **årsabonnement** med rabatt (en ekstra pris i Stripe).
2. **Rate limiter i Redis**, slik at grensen deles mellom flere API-prosesser og servere.
3. **Objektlagring** (S3/R2) i stedet for lokal disk når du trenger mer enn én server.
4. **Raskere transkribering:** GPU (`WHISPER_DEVICE=cuda`) eller en betalt tjeneste som Deepgram (ca. $0.0043–0.0052 per minutt). Transkribering er i dag det tregeste steget på CPU.
