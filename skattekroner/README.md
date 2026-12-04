# Kronereisen

Folkeopplysningsside om skatt og statsbudsjettet.

1. **Kronereisen**: følg 100 kr i lønn fra arbeidsgiveren, gjennom skattetrekket, momsen og avgiftene i butikken, og helt til butikkeieren og leverandørene. Du velger lønn og vare (ost, øl, bensin, genser, kino).
2. **Hvor går skatten din?**: din årlige skatt fordelt på postene i statsbudsjettet for 2027.
3. **Skatte-AI-en**: chat som svarer om skatt og budsjett (Claude Opus 5.5, politisk nøytral, strømmer svaret).

## Filer
- `index.html`: hele siden (ren HTML/CSS/JS). Satser og budsjettandeler ligger øverst i `<script>` (`TRINN`, `VARER`, `BUTIKK`, `POSTER`).
- `api/spor.js`: Vercel-funksjon som snakker med Claude. Systemprompten med fakta ligger øverst i filen.

## Publisere (Vercel)
1. Nytt Vercel-prosjekt med rotmappe `skattekroner/`.
2. Miljøvariabel: `ANTHROPIC_API_KEY` (fra console.anthropic.com).
3. Koble på et domene.

## Oppdatere tallene
Når nye skattesatser og et nytt statsbudsjett kommer (oktober), oppdaterer du konstantene i `index.html` og faktaene i `SYSTEM` i `api/spor.js`.
