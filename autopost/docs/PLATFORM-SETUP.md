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

## Instagram — `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`
Bruker «Instagram API with Instagram Login» – **ingen Facebook-side nødvendig**.
1. Instagram-appen: *Innstillinger → Kontotype og verktøy → Bytt til profesjonell konto* (Business eller Creator, gratis).
2. [developers.facebook.com/apps](https://developers.facebook.com/apps) → **Create app** → use case
   **«Manage messaging & content on Instagram»** → gi appen navnet *Postkite* → opprett.
3. I use casen → **API setup with Instagram login**. Her står **Instagram app ID** og **Instagram app secret** (de er
   *forskjellige* fra Meta-appens App ID).
4. Samme side → **Set up Instagram business login** → *Business login settings* → OAuth redirect URI:
   `{APP_URL}/api/oauth/instagram/callback`
5. **App roles → Roles → Add people → Instagram Tester** → ditt Instagram-brukernavn. Godta invitasjonen i
   Instagram: *Innstillinger → Nettstedtillatelser → Apper og nettsteder → Testerinvitasjoner*.
6. Mens appen er i *Development*-modus fungerer den for deg (og andre testere) – perfekt for eget bruk.
7. Bilder må være **JPEG**. Videoer publiseres som **Reels**.

## Facebook-side (Meta) — `META_APP_ID`, `META_APP_SECRET`
1. [developers.facebook.com](https://developers.facebook.com/apps) → **Create app** → use case «Manage everything on your Page».
2. Legg til **Facebook Login for Business** → Valid OAuth Redirect URIs: `{APP_URL}/api/oauth/facebook/callback`.
3. Tillatelser: `pages_show_list`, `pages_manage_posts`, `pages_read_engagement`. Har du flere sider: sett `FACEBOOK_PAGE_ID`.

## YouTube (Google) — `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
1. [console.cloud.google.com](https://console.cloud.google.com) → nytt prosjekt → **APIs & Services** → aktiver **YouTube Data API v3**.
2. **OAuth consent screen** → External → legg deg selv til som *Test user*.
3. **Credentials** → *Create OAuth client ID* → Web application → redirect: `…/api/oauth/youtube/callback`.
4. Uverifiserte prosjekter laster opp som **private**. Søk verifisering/audit for offentlige videoer. Vertikale videoer < 60 s blir Shorts.

## TikTok — `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`
1. [developers.tiktok.com](https://developers.tiktok.com) → logg inn med TikTok → **Manage apps → Connect an app**.
2. App-detaljer:
   - **App icon:** `public/icon.png` i dette repoet (1024×1024)
   - **Category:** *Productivity* (eller lignende) · **Platform:** *Web* → Website URL: `{APP_URL}`
   - **Terms of Service URL:** `{APP_URL}/terms` · **Privacy Policy URL:** `{APP_URL}/privacy`
3. **Add products:** *Login Kit* og *Content Posting API* (slå på **Direct Post**).
4. Login Kit → **Redirect URI:** `{APP_URL}/api/oauth/tiktok/callback`
5. **Scopes:** `user.info.basic`, `video.upload`, `video.publish`.
6. **Test med en gang uten godkjenning:** slå på **Sandbox** øverst, legg til TikTok-kontoen din under
   *Sandbox settings → Target users*, og bruk sandbox-appens *Client key/secret*.
7. Før appen er godkjent (audit) publiseres alt som **privat (SELF_ONLY)**. Send inn til review (*Submit for review*)
   og sett deretter `TIKTOK_PRIVACY_LEVEL=PUBLIC_TO_EVERYONE`.
8. TikTok-*bilder* hentes fra en URL som må verifiseres (*URL properties*). Videoer lastes opp direkte og fungerer uten dette.
9. Merk: TikTok-reviewere må kunne åpne `/terms` og `/privacy`. Er Vercel Authentication på, må den slås av før innsending.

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
