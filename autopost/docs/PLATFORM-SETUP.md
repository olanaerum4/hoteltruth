# Oppsett av plattformer

Alle OAuth-plattformer bruker samme mønster for redirect-URI:

```
{APP_URL}/api/oauth/{plattform}/callback
```

f.eks. `https://autopost.vercel.app/api/oauth/youtube/callback`. Kontosiden i appen viser riktig URI for hver plattform.

Når nøklene er satt som miljøvariabler og appen er redeployet, får plattformen en «Logg inn med …»-knapp under **Kontoer**.

---

## Discord (1 minutt)
Kanalinnstillinger → **Integrasjoner** → **Webhooks** → **Ny webhook** → kopier URL → lim inn i appen.

## Telegram (3 minutter)
1. Snakk med [@BotFather](https://t.me/BotFather) → `/newbot` → kopier token.
2. Legg boten til som **admin** i kanalen/gruppen din.
3. Chat-ID: `@kanalnavn` for offentlige kanaler, ellers den numeriske ID-en (`-100…`).

## Bluesky (2 minutter)
Innstillinger → **Personvern og sikkerhet** → **App-passord** → lag nytt. Bruk handle + app-passord.

## Mastodon (2 minutter)
Innstillinger → **Utvikling** → **Ny applikasjon** (scope `write`) → kopier *access token*.

---

## Facebook + Instagram (Meta) — `META_APP_ID`, `META_APP_SECRET`
1. [developers.facebook.com](https://developers.facebook.com/apps) → **Create app** → *Other* → *Business*.
2. Legg til **Facebook Login for Business** → *Settings* → Valid OAuth Redirect URIs:
   `…/api/oauth/facebook/callback` og `…/api/oauth/instagram/callback`.
3. Tillatelser som brukes: `pages_show_list`, `pages_manage_posts`, `pages_read_engagement`,
   `instagram_basic`, `instagram_content_publish`, `business_management`.
4. Mens appen er i *Development*-modus fungerer den for deg og testbrukere med rolle i appen — perfekt for eget bruk.
   For andre brukere kreves *App Review*.
5. Instagram må være en **Business/Creator-konto koblet til en Facebook-side**. Krever Vercel Blob (Instagram henter filen fra en offentlig URL) og JPEG for bilder.
6. Har du flere sider: sett `FACEBOOK_PAGE_ID` for å velge hvilken.

## YouTube (Google) — `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
1. [console.cloud.google.com](https://console.cloud.google.com) → nytt prosjekt → **APIs & Services** → aktiver **YouTube Data API v3**.
2. **OAuth consent screen** → External → legg deg selv til som *Test user*.
3. **Credentials** → *Create OAuth client ID* → Web application → redirect: `…/api/oauth/youtube/callback`.
4. Uverifiserte prosjekter laster opp som **private**. Søk verifisering/audit for offentlige videoer. Vertikale videoer < 60 s blir Shorts.

## TikTok — `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`
1. [developers.tiktok.com](https://developers.tiktok.com) → **Manage apps** → Create app.
2. Legg til produktene **Login Kit** og **Content Posting API** (skru på *Direct Post*).
3. Scopes: `user.info.basic`, `video.publish`, `video.upload`. Redirect: `…/api/oauth/tiktok/callback`.
4. Før appen er godkjent (audit) kan den kun poste **SELF_ONLY** (privat). Etter godkjenning: sett `TIKTOK_PRIVACY_LEVEL=PUBLIC_TO_EVERYONE`.
5. Bildeposter: TikTok henter bildet fra URL → verifiser Blob-domenet ditt under *URL properties* i TikTok-portalen.

## X — `X_CLIENT_ID`, `X_CLIENT_SECRET`
1. [developer.x.com](https://developer.x.com) → Project + App → **User authentication settings**:
   OAuth 2.0, *Web App (confidential client)*, permissions **Read and write**.
2. Callback: `…/api/oauth/x/callback`. Kopier *OAuth 2.0 Client ID / Secret*.
3. Merk: gratisnivået har svært lave grenser; media-opplasting og volum krever betalt nivå.

## LinkedIn — `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET`
1. [linkedin.com/developers](https://www.linkedin.com/developers/apps) → Create app (krever en LinkedIn-side, kan være din egen).
2. **Products**: legg til *Share on LinkedIn* og *Sign In with LinkedIn using OpenID Connect*.
3. **Auth** → Authorized redirect URLs: `…/api/oauth/linkedin/callback`.
4. Tokens varer 60 dager; logg inn på nytt når posting begynner å feile med 401.
