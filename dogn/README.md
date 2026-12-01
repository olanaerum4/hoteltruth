# døgn

Geografispill om Norge: skriv inn alle fylker og kommuner og se kartet fylles. Ny utfordring hvert døgn.

## Filer
- `index.html` – hele spillet (ren HTML/CSS/JS, ingen rammeverk)
- `kart.json` – forenklede kommunegrenser med areal og nabokommuner (Kartverket, CC BY 4.0, via robhop/fylker-og-kommuner, 2024)
- `build_map.py` – lager `kart.json`: `python3 build_map.py Kommuner-M.topojson kart.json 3`
- `build_pages.py` – bygger nettstedet til `dist/`: spillet, én side per kommune (`/lom`), `sitemap.xml` og `robots.txt`
- `config.js` – Supabase-oppsett (tomt = ingen kontoer, fremgang lagres bare i nettleseren)
- `supabase/schema.sql` – tabeller, tilgangsregler og funksjoner for kontoer, fremgang og toppliste
- `api/toppliste.js` – reserveløsning for topplista (Upstash Redis), brukes bare når Supabase ikke er satt opp
- `vercel.json` – byggeoppsett for Vercel

## Kjøre lokalt
```
python3 build_pages.py && cd dist && python3 -m http.server
```

## Kontoer med Supabase
Spillere får automatisk en anonym konto (ingen innlogging). Fremgang og toppliste lagres i skyen. Når de vil, kan de «Lagre fremgangen» med Google, Apple eller e-postlenke, og den anonyme kontoen blir en ekte konto med all fremgang.

1. Lag et gratis prosjekt på supabase.com.
2. SQL Editor: lim inn og kjør `supabase/schema.sql`.
3. Authentication → Sign In / Providers:
   - slå på **Anonymous sign-ins**
   - slå på **Allow manual linking** (trengs for å koble Google/Apple til den anonyme kontoen)
   - **Email**: på (innloggingslenke)
   - **Google**: legg inn Client ID og Secret fra Google Cloud Console
   - **Apple** (valgfritt, krever Apple Developer-konto)
4. Authentication → URL Configuration: Site URL `https://døgn.no`, og legg til `https://døgn.no/**`, `https://xn--dgn-0na.no/**` og Vercel-forhåndsvisningene dine under Redirect URLs.
5. Project Settings → API: kopier **Project URL** og **anon public key**.

## Publisere på døgn.no (Vercel)
1. Nytt Vercel-prosjekt med rotmappe `dogn/`.
2. Miljøvariabler: `SUPABASE_URL`, `SUPABASE_ANON_KEY` og eventuelt `DOGN_PROVIDERS=google,apple`. Byggeskriptet skriver dem inn i `config.js`.
3. Koble domenet `døgn.no` (punycode `xn--dgn-0na.no`) og gjerne `dogn.no` som videresending.
