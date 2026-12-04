# Partikalkulatoren

Én enkel, statisk side (`index.html`) som regner ut hva du sitter igjen med etter skatt i 2027 med statsbudsjettet til hvert parti, sammenlignet med regjeringens forslag. Ingen server, ingen nøkler, ingen miljøvariabler.

## Publisere på Netlify
Gå til https://app.netlify.com/drop og dra mappen `skattekroner/` inn i vinduet. Ferdig.

## Oppdatere tallene
Alt ligger øverst i `<script>` i `index.html`:
- `R2026` / `R2027`: skattereglene (personfradrag, minstefradrag, trygdeavgift, trinnskatt).
- `PARTIER`: hvert partis endringer. `regler: null` betyr at partiet ikke har oppgitt nok tall til å regne på, og da vises bare hovedforslagene.
