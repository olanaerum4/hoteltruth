# Snipt på Railway – alt i nettleseren

Ingen server, ingen terminal, ingen SSH. Railway bygger og kjører Snipt rett fra GitHub og gir deg HTTPS og en adresse automatisk. Regn med 15 minutter, pluss rundt 10 minutter mens den første bygget går.

**Pris:** Hobby-planen koster 5 $ i måneden, og bruken trekkes fra det beløpet. Med litt trafikk havner de fleste på 5–20 $ i måneden. Du betaler bare for CPU og minne som faktisk brukes.

## 1. Lag prosjektet

1. Gå til <https://railway.com> og logg inn med GitHub.
2. Trykk **New Project** → **Deploy from GitHub repo** → velg **hoteltruth**. Hvis repoet ikke vises: trykk **Configure GitHub App** og gi Railway tilgang til det.
3. Railway starter et bygg med en gang. Det feiler, og det er helt i orden, for vi er ikke ferdige ennå.

## 2. Pek tjenesten til riktig mappe

Klikk på tjenesten (boksen som heter **hoteltruth**) → **Settings**:

- **Source → Root Directory:** `klipp`
- **Deploy → Custom Start Command:** `bash scripts/railway-start.sh`
- **Deploy → Healthcheck Path:** `/healthz`. Sett også **Healthcheck Timeout** til `300`.

Railway finner `Dockerfile` i mappen selv. (`railway.json` beskriver de samme innstillingene, men Railway leser ikke lenger slike filer automatisk.)

## 3. Legg til database og Redis

I prosjektoversikten: trykk **+ Create** (eller **New**) → **Database** → **PostgreSQL**. Gjør det samme en gang til og velg **Redis**.

## 4. Legg til lagring

Høyreklikk på **hoteltruth**-tjenesten → **Attach volume**. Sett **Mount path** til `/data`. Der lagres videoer, klipp og AI-modellene.

## 5. Lim inn innstillingene

Tjenesten → **Variables** → **Raw Editor**. Lim inn dette og bytt ut nøkkelen med din egen:

```
DATABASE_URL=${{Postgres.DATABASE_URL}}
REDIS_URL=${{Redis.REDIS_URL}}
RAILWAY_RUN_UID=0
ANTHROPIC_API_KEY=sk-ant-din-nøkkel-her
```

Trykk **Update Variables**. Linjene med `${{…}}` kobler Snipt til databasen og Redis automatisk. `RAILWAY_RUN_UID=0` sørger for at Snipt får skrive til volumet.

**Valgfritt:** du kan legge til flere linjer:

| Linje | Gir |
|---|---|
| `GEMINI_API_KEY=…` | Visuell modus |
| `PEXELS_API_KEY=…` | B-roll fra stockvideo (gratis) |
| `ACCOUNTS_ENABLED=true` | Innlogging, kvoter og gratisplan |
| `STRIPE_SECRET_KEY=…`, `STRIPE_WEBHOOK_SECRET=…`, `STRIPE_PRICE_PRO=…`, `STRIPE_PRICE_STUDIO=…`, `STRIPE_PRICE_TOPUP=…` | Betaling (se «2b» i `LAUNCH.md`) |
| `STRIPE_PUBLISHABLE_KEY=pk_…` | Betalingsskjemaet på `/checkout.html` (påkrevd for betaling) |
| `RESEND_API_KEY=re_…`, `MAIL_FROM='Snipt <noreply@ditt-domene>'` | E-post for glemt passord via Resends HTTP-API. Railway sperrer utgående SMTP på små planer, så bruk dette i stedet for SMTP (med `SMTP_HOST=smtp.resend.com` brukes HTTP-API-et automatisk). |
| `ANALYTICS_PROVIDER=plausible`, `ANALYTICS_SITE=sniptclips.com` | Besøkstall uten cookies (Plausible). For Umami: `ANALYTICS_PROVIDER=umami` og `ANALYTICS_SITE=<website-ID>`. Hendelser: Signup, Video submitted, Checkout opened, Upgraded, Minutes bought. |
| `MAIL_REPLY_TO=hello@ditt-domene` | Svar på e-post fra Snipt går hit |
| `GOOGLE_CLIENT_ID=…`, `GOOGLE_CLIENT_SECRET=…` | «Continue with Google» på innloggingssiden (se «Google-innlogging» i `LAUNCH.md`) |

## 6. Få en adresse

Tjenesten → **Settings → Networking → Generate Domain**. Du får en adresse som `hoteltruth-production.up.railway.app`.

## 7. Bygg

Trykk **Deploy** (eller vent, Railway bygger ofte av seg selv etter endringene). Første bygg tar 5–10 minutter. Når boksen blir grønn, åpner du adressen fra steg 6.

**Første video** tar et par minutter ekstra, fordi transkriberingsmodellen (~480 MB) lastes ned. Etter det ligger den i volumet.

## Hva skjer automatisk

- Databasen settes opp og oppdateres ved hver ny versjon.
- En hemmelig nøkkel lages første gang og lagres i volumet.
- HTTPS og adresse ordnes av Railway.
- Hver gang noe slås sammen inn i `main` på GitHub, bygger Railway en ny versjon.
- Gamle videoer slettes etter 48 timer.

## YouTube-lenker

YouTube stopper ofte nedlastinger fra skyservere som Railway («Sign in to confirm you're not a bot»). Opplasting av filer virker alltid. For lenker finnes to løsninger, og begge kan brukes samtidig:

**YouTubes vilkår forbyr nedlasting uten tillatelse, uansett metode.** Brukerne bekrefter at de eier videoen eller har lov til å bruke den, men ansvaret for tjenesten er ditt.

### Anbefalt: VidFetch (API, 1 GB gratis hver måned)

VidFetch henter YouTube-videoer for Snipt og håndterer botsjekken selv. Mislykkede nedlastinger koster ingenting, og kopien hos VidFetch slettes så snart Snipt har hentet filen.

1. Lag en konto på <https://www.vidfetch.dev>. Gratisnivået gir 1 GB hver måned. Deretter betaler du per GB (omtrent 0,25–0,50 $), eller fra 25 $ i måneden.
2. Lag en API-nøkkel i dashbordet (den starter med `vf_live_sk_`) og legg den inn under **Variables** som `VIDFETCH_API_KEY`.

Med nøkkelen går YouTube-lenker først via VidFetch. Er kvoten brukt opp eller tjenesten opptatt, prøver Snipt Vid Kraken (hvis satt) og så yt-dlp. `YTDLP_MAX_HEIGHT=720` gir 720p og omtrent halv trafikk, som også halverer prisen.

### Alternativ: Vid Kraken (API, gratis prøve)

Vid Kraken henter YouTube-videoer for Snipt og håndterer botsjekken selv. Ingen cookies eller proxy.

1. Lag en konto på <https://vidkraken.com>. Gratisnivået gir 10 nedlastinger og 10 GB, én gang. Betalte planer starter på 99 $ i måneden.
2. Kopier API-nøkkelen fra dashbordet og legg den inn under **Variables** som `VIDKRAKEN_API_KEY`.

Med nøkkelen går YouTube-lenker først via Vid Kraken. Er kvoten brukt opp eller tjenesten nede, prøver Snipt cookies og proxy (A og B under), hvis de er satt opp. `YTDLP_MAX_HEIGHT=720` gir 720p og omtrent halv trafikk.

### A. Cookies fra en egen YouTube-konto (gratis)

1. Lag en **ny Google-konto** bare for dette. Bruk aldri din personlige konto, for YouTube kan stenge den.
2. Åpne et **privat vindu** i Chrome eller Firefox og logg inn på youtube.com med den nye kontoen.
3. Installer utvidelsen **«Get cookies.txt LOCALLY»** og eksporter cookies for youtube.com.
4. Lukk det private vinduet **uten å logge ut**. Utlogging gjør cookiene ugyldige.
5. Åpne filen, kopier alt innholdet og legg det inn i Railway under **Variables** som `YTDLP_COOKIES`.

Cookiene varer vanligvis i uker til måneder. Når YouTube-lenker slutter å virke, gjentar du stegene.

### B. Proxy (betalt, mest stabil)

1. Kjøp en proxy av typen «residential» eller «static residential/ISP». Du får en adresse på formen `http://bruker:passord@vert:port`.
2. Legg den inn under **Variables**: `YTDLP_PROXY=http://bruker:passord@vert:port`
3. Valgfritt: `YTDLP_MAX_HEIGHT=720` halverer trafikken. Klippene blir litt mindre skarpe.

**Pris:** per GB (en 10 minutters video i 1080p er ofte 200–400 MB, i 720p omtrent halvparten) eller fast pris per adresse per måned med fri trafikk.

## Eget domene (valgfritt)

**Settings → Networking → Custom Domain** → skriv inn for eksempel `snipt.no`. Railway viser en CNAME-post som du legger inn hos domeneleverandøren. Legg deretter til variabelen `PUBLIC_BASE_URL=https://snipt.no`, så e-poster og betalingslenker peker riktig.

## Og Vercel?

Railway viser hele nettsiden selv, så Vercel trengs ikke lenger. Du kan slette Vercel-prosjektet, eller la det stå.

## Prøveplan (1 GB minne, 500 MB lagring)

Prøveplanen gir maks 1 GB minne og 500 MB volum. Transkriberingsmodellen `small` trenger alene mer enn 1 GB, så legg til disse variablene:

```
WHISPER_MODEL=base
WHISPER_KEEP_LOADED=false
CELERY_CONCURRENCY=1
RENDER_CONCURRENCY=1
FFMPEG_THREADS=2
```

`WHISPER_KEEP_LOADED=false` slipper transkriberingsmodellen før klippingen starter, og `FFMPEG_THREADS=2` hindrer ffmpeg i å starte én tråd per kjerne på Railways store maskiner. Begge sparer mye minne. `base` gir litt dårligere transkripsjon, særlig på andre språk enn engelsk. Med Hobby-planen kan du gå tilbake til `small` (fjern variablene) og øke minnet under **Settings → Resources**. Railway sender `WHISPER_MODEL` videre til bygget, så det er riktig modell som bygges inn i bildet.

## Hvis noe går galt

- **Bygget feiler:** sjekk at Root Directory er `klipp` og at startkommandoen er satt (steg 2).
- **«Permission denied» på /data:** sjekk at `RAILWAY_RUN_UID=0` står under Variables.
- **Siden virker, men jobbene blir stående i kø:** sjekk at `REDIS_URL` står under Variables, og at Redis-boksen er grønn.
- **Transkriberingen eller klippingen feiler, og loggen viser `SIGKILL`:** minnet er brukt opp. Se «Prøveplan» over.
- **Klippene blir dårlige eller mangler titler:** sjekk at AI-nøkkelen er riktig.
- Loggene finner du under tjenesten → **Deployments** → **View logs**. Lim gjerne inn det som står der, så hjelper jeg deg.
