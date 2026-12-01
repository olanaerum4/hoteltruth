# døgn

Geografispill om Norge: skriv inn alle fylker og kommuner og se kartet fylles. Ny utfordring hvert døgn.

## Filer
- `index.html` – hele spillet (ren HTML/CSS/JS, ingen rammeverk)
- `kart.json` – forenklede kommunegrenser med areal og nabokommuner (Kartverket, CC BY 4.0, via robhop/fylker-og-kommuner, 2024)
- `build_map.py` – lager `kart.json`: `python3 build_map.py Kommuner-M.topojson kart.json 3`
- `build_pages.py` – bygger nettstedet til `dist/`: spillet, én side per kommune (`/lom`), `sitemap.xml` og `robots.txt`
- `api/toppliste.js` – Vercel-funksjon for dagens toppliste (Upstash Redis)
- `vercel.json` – byggeoppsett for Vercel

## Kjøre lokalt
```
python3 build_pages.py && cd dist && python3 -m http.server
```

## Publisere på døgn.no (Vercel)
1. Nytt Vercel-prosjekt med rotmappe `dogn/`.
2. Legg til en Upstash Redis-database (Vercel Marketplace) og sett `UPSTASH_REDIS_REST_URL` og `UPSTASH_REDIS_REST_TOKEN`.
3. Koble domenet `døgn.no` (punycode `xn--dgn-0na.no`) og gjerne `dogn.no` som videresending.
