# AutoPost 🚀

Last opp video/bilde + caption én gang, velg plattformer, sett tidspunkt – AutoPost publiserer automatisk.

**Stack:** Next.js 16 (App Router) · TypeScript · Tailwind v4 · shadcn/ui · NextAuth · Prisma + SQLite

## Kom i gang

```bash
npm install
npm run setup     # lager .env, oppretter SQLite-databasen og seeder en demo-bruker
npm run dev
```

Åpne http://localhost:3000 og logg inn med **demo@autopost.dev / demo1234** (eller registrer deg).
Demo-brukeren har en post som publiseres automatisk ~2 min etter seeding, så du ser scheduleren jobbe.

## Hva fungerer

- **Auth** – registrering + innlogging (NextAuth Credentials, bcrypt, JWT-sesjoner)
- **Dashboard** – statistikk + faner for planlagt / publisert / feilet / utkast, oppdateres automatisk
- **Ny post** – dra-og-slipp opplasting (bilde/video) med forhåndsvisning og fremdriftsindikator, caption med tegnteller mot strengeste plattform, plattformvalg med kompatibilitetssjekk, «Publiser nå» / «Planlegg» / «Utkast», hurtigvalg for tid
- **Postdetaljer** – status per plattform, lenke til publisert post, feilmeldinger, «Prøv igjen»
- **Kontoer** – koble til plattformer med verifisering av credentials
- **Scheduler** – publiserer forfalte poster automatisk, med automatisk retry (backoff 1/2/4 min) og gjenoppretting av poster som ble hengende

## Plattformer

| Plattform | Status | Hva trengs |
|---|---|---|
| Discord | ✅ Live | Webhook-URL |
| Telegram | ✅ Live | Bot-token + chat-ID |
| Bluesky | ✅ Live (tekst + bilde) | Handle + app-passord |
| Mastodon | ✅ Live (tekst + bilde + video) | Instans-URL + access token |
| TikTok, Instagram, YouTube, Facebook, X, LinkedIn | 🧪 Simulert | API-flyten er dokumentert i hver fil |

Live-plattformer uten koblet konto kjører i **demo-modus** (simulert), så hele flyten kan testes uten noen nøkler.
Sett `SIMULATE_FAILURE_RATE=0.3` i `.env` for å teste feilhåndtering og retry.

### Legge til / gjøre en plattform ekte

1. Lag/rediger `src/lib/platforms/<id>.ts` og eksporter en `PlatformDefinition` (se `types.ts`):
   `supports`, `maxCaptionLength`, `credentialFields`, `publish()` og valgfri `verify()`.
2. Registrer den i `src/lib/platforms/index.ts`.
3. Sett `integration: "live"`.

UI (kontoside, plattformvalg, validering) og publisering plukker den opp automatisk.

## Scheduling

- **Lokalt / egen server (`next dev`, `next start`)**: en bakgrunnsjobb starter via `src/instrumentation.ts` og sjekker hvert 30. sekund (`SCHEDULER_INTERVAL_MS`).
- **Serverless (Vercel o.l.)**: sett `SCHEDULER=off` og kall `GET /api/cron/publish` med `Authorization: Bearer $CRON_SECRET` hvert minutt. `vercel.json` gjør dette automatisk på Vercel.

Publiseringen er trygg mot dobbeltkjøring: en post «claimes» atomisk før den publiseres.

## Struktur

```
prisma/schema.prisma          User, PlatformAccount, Post, PostTarget
src/lib/platforms/            én fil per plattform + registry + felles typer
src/lib/publisher.ts          publiseringsmotor (claim → publiser per plattform → status/retry)
src/lib/scheduler.ts          in-process scheduler
src/lib/storage.ts            lokal medialagring (bytt til S3/R2/Blob her)
src/app/api/                  posts, publish, media, cron, auth
src/app/(app)/                dashboard, posts/new, posts/[id], accounts
src/components/ui/            shadcn/ui-komponenter
```

## Neste steg mot produksjon

- Postgres i stedet for SQLite (bytt `provider` i `schema.prisma`) og S3/R2 for media
- OAuth-flyter for TikTok/Meta/Google/X/LinkedIn (credentials lagres allerede per bruker i `PlatformAccount`)
- Krypter `PlatformAccount.credentials` i databasen
- Per-plattform caption-overstyring og flere medier per post (karuseller)
