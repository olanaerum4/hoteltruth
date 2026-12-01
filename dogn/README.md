# døgn

Geografispill om Norge: skriv inn alle fylker og kommuner og se kartet fylles.

- `index.html` – hele spillet (ren HTML/CSS/JS, ingen byggesteg)
- `kart.json` – forenklede kommunegrenser (Kartverket, CC BY 4.0, via robhop/fylker-og-kommuner, 2024)
- `build_map.py` – lager `kart.json` fra TopoJSON: `python3 build_map.py Kommuner-M.topojson kart.json 3`

Kjør lokalt: `python3 -m http.server` i denne mappen og åpne http://localhost:8000.
