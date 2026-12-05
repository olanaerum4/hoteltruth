# AutoPost 🚀

Last opp video/bilde + caption én gang, velg plattformer, sett tidspunkt – AutoPost publiserer automatisk til
**TikTok, Instagram, YouTube, Facebook, X, LinkedIn, Discord, Telegram, Bluesky og Mastodon**.

**Stack:** Next.js 16 (App Router) · TypeScript · Tailwind v4 · shadcn/ui · NextAuth · Prisma + Postgres · Vercel Blob

## Funksjoner

- **Ny post** – dra-og-slipp bilde/video (opptil 500 MB, direkte til skylagring), caption med tegnteller mot strengeste plattform, kompatibilitetssjekk per plattform, «Publiser nå» / «Planlegg» / «Utkast»
- **Dashboard** – planlagt / publisert / feilet / utkast, oppdateres live
- **Postdetaljer** – status per plattform, lenke til publisert post, feilmeldinger, «Prøv igjen»
- **Kontoer** – «Logg inn med …» (OAuth) for de store plattformene, lim inn nøkkel for Discord/Telegram/Bluesky/Mastodon
- **Automatisk publisering** – scheduler med retry (1/2/4 min), atomisk «claim» (ingen dobbeltposting), gjenoppretting av hengende jobber
- **Sikkerhet** – innlogging (NextAuth), tokens kryptert med AES-256-GCM i databasen, signert OAuth-state + PKCE
- **Demo-modus** – plattformer uten koblet konto simuleres, så hele flyten kan testes uten nøkler (`DEMO_MODE=off` i produksjon)

## Plattformer

| Plattform | Kobles via | Tekst | Bilde | Video | Merk |
|---|---|:-:|:-:|:-:|---|
| TikTok | OAuth | – | ✅ | ✅ | Private poster til appen er godkjent (audit) |
| Instagram | OAuth (Meta) | – | ✅ JPEG | ✅ Reels | Business/Creator-konto koblet til FB-side, krever Blob |
| YouTube | OAuth (Google) | – | – | ✅ | Private videoer til Google-prosjektet er verifisert |
| Facebook | OAuth (Meta) | ✅ | ✅ | ✅ | Facebook-side (Page) |
| X | OAuth 2.0 + PKCE | ✅ | ✅ | ✅ | Betalt API-nivå for volum/media |
| LinkedIn | OAuth | ✅ | ✅ | ✅ | Personlig profil |
| Discord | Webhook-URL | ✅ | ✅ | ✅ | Klar på 1 minutt |
| Telegram | Bot-token | ✅ | ✅ | ✅ | |
| Bluesky | App-passord | ✅ | ✅ | – | |
| Mastodon | Access token | ✅ | ✅ | ✅ | |

👉 **Slik lager du app-nøkler for hver plattform: [docs/PLATFORM-SETUP.md](docs/PLATFORM-SETUP.md)**

## Kjør lokalt

```bash
docker run -d --name autopost-db -p 5432:5432 -e POSTGRES_USER=autopost -e POSTGRES_PASSWORD=autopost postgres:16
npm install
npm run setup     # lager .env, kjører migreringer og seeder en demo-bruker
npm run dev
```

Åpne http://localhost:3000 og logg inn med **demo@autopost.dev / demo1234**.

## Produksjon (Vercel + Supabase)

1. **Database:** lag et Supabase-prosjekt. Under *Connect* finner du:
   - `DATABASE_URL` = «Transaction pooler» (port 6543) + `?pgbouncer=true&connection_limit=1`
   - `DIRECT_URL` = «Session pooler» / direct (port 5432)
2. **Vercel:** importer repoet, sett *Root Directory* = `autopost`. Under *Storage* → lag en **Blob**-store og koble den til prosjektet (gir `BLOB_READ_WRITE_TOKEN`).
3. **Miljøvariabler** (se `.env.example`): `DATABASE_URL`, `DIRECT_URL`, `NEXTAUTH_SECRET`, `NEXTAUTH_URL` + `APP_URL` (= din URL), `CRON_SECRET`, `SCHEDULER=off`, `DEMO_MODE=off`, `ALLOW_SIGNUP=first` (kun første bruker kan registrere seg – deg), og OAuth-nøklene du vil bruke.
4. Deploy. `vercel-build` kjører migreringene automatisk.
5. **Publisering hvert minutt:** Vercel Hobby kjører cron bare én gang i døgnet, så la Supabase ringe appen. Kjør i Supabase SQL Editor:

```sql
create extension if not exists pg_cron;
create extension if not exists pg_net;
select cron.schedule(
  'autopost-publish', '* * * * *',
  $$ select net.http_get(
       url := 'https://DIN-APP.vercel.app/api/cron/publish',
       headers := jsonb_build_object('Authorization', 'Bearer DIN_CRON_SECRET')
     ) $$
);
```

(Alternativt: cron-job.org eller en egen server – alt som kan kalle URL-en hvert minutt.)

## Utvikling

```bash
npm test          # røyktester alle plattformintegrasjoner + OAuth mot mockede API-er
npm run typecheck
npm run lint
```

### Legge til en ny plattform

1. Lag `src/lib/platforms/<id>.ts` som eksporterer en `PlatformDefinition` (se `types.ts`):
   `supports`, `maxCaptionLength`, `publish()`, og enten `credentialFields` (+ `verify()`) eller `oauth`.
2. Registrer den i `src/lib/platforms/index.ts` og legg til en mock i `scripts/test-platforms.ts`.

UI (kontoside, plattformvalg, validering), OAuth-ruter og publisering plukker den opp automatisk.

## Struktur

```
prisma/schema.prisma           User, PlatformAccount (krypterte tokens), Post, PostTarget
src/lib/platforms/             én fil per plattform + registry + typer + Meta-hjelpere
src/lib/oauth.ts               generisk OAuth 2.0 (state, PKCE, token-utveksling, auto-refresh)
src/lib/publisher.ts           publiseringsmotor (claim → publiser → status/retry)
src/lib/scheduler.ts           in-process scheduler (lokalt / egen server)
src/lib/storage.ts             Vercel Blob eller lokal disk
src/lib/crypto.ts              AES-256-GCM for tokens
src/app/api/                   posts, upload, oauth/[platform], publish, media, cron, auth
src/app/(app)/                 dashboard, posts/new, posts/[id], accounts
scripts/                       røyktester for integrasjoner
```
