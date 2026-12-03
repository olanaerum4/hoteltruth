# døgn

Geografispill om Norge: skriv inn alle fylker og kommuner og se kartet fylles. Ny utfordring hvert døgn.

## Filer
- `index.html` – hele spillet (ren HTML/CSS/JS, ingen rammeverk)
- `kart.json` – forenklede kommunegrenser med areal og nabokommuner (Kartverket, CC BY 4.0, via robhop/fylker-og-kommuner, 2024)
- `build_map.py` – lager `kart.json`: `python3 build_map.py Kommuner-M.topojson kart.json 3`
- `build_pages.py` – bygger nettstedet til `dist/`: spillet, én side per kommune (`/lom`), oversikten `/kommuner`, `sitemap.xml` og `robots.txt`
- `fakta.json` – fakta og funfacts for alle kommuner, brukt av kommunesidene og spillet
- `steder.json` – kategoriene i «Norge på kartet»: de 60 største tettstedene (SSB), 50 kjente fjell, de 50 største innsjøene og de 50 største øyene (Wikidata)
- `fetch_steder.py` – lager `steder.json` på nytt: `python3 fetch_steder.py` (bruker samme kartprojeksjon som `kart.json`)
- `landing.py` – landingssiden på `/`. Spillet ligger på `/spill`
- `fetch_facts.py` – lager `fakta.json` på nytt. Kjør den én gang i året, etter at SSB har publisert nye folketall (februar): `python3 fetch_facts.py --year 2027`

### Kilder for kommunefakta
- Folketall og areal: SSB, tabell 11342 (NLOD)
- Administrasjonssenter, høyeste punkt, opprettet, nettside, vennskapsbyer og bilder: Wikidata (CC0)
- Ingress om kommunen: Wikipedia på bokmål (CC BY-SA 4.0). Lenke og lisens vises på siden.
- Foto og kommunevåpen: Wikimedia Commons. Fotograf og lisens vises under hvert bilde. Bildene lastes direkte fra Wikimedia.
- Funfacts regnes ut fra tallene over og kartet, så alt kan spores tilbake til en kilde.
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
