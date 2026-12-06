# Prompter

## `select_moments_v1`

Fil: `core/llm/prompts/select_moments_v1.txt` (systemprompt, `string.Template` med `$min_seconds`, `$max_seconds`, `$window_start`, `$window_end` og `$count`).

### Oppbygning

1. **Rolle:** redaktør for kortformatvideo som optimaliserer for at seerne ser klippet til slutten og for engasjement.
2. **Hva som gjør et godt klipp:** selvstendig, en tydelig krok i de første 3 sekundene, en overraskende innsikt, følelse, historie eller et praktisk tips, og en avsluttet tanke.
3. **Hva som skal unngås:** avhengighet av tidligere kontekst, fyll, lange oppbygginger og sponsorsegmenter.
4. **Regler:** varighetsgrenser, tidsstempler kopiert nøyaktig fra linjegrensene, bare tider innenfor vinduet, ingen overlapp, maks antall, ærlig score og språket i transkripsjonen for tittel og krok.
5. **Transkripsjonsformat:** `[START-END] tekst` per frase. Tidene er eksakte ordgrenser.
6. **Output:** kun JSON etter et skjema.
7. **Tre eksempler (few-shot):**
   - hopper over hilsen og sponsor, starter på kroken og slutter rett etter poenget,
   - norsk transkripsjon: unngår linjen som er avhengig av kontekst, og tittel og krok er på norsk,
   - ingen gode øyeblikk → `{"clips": []}`.

Brukermeldingen inneholder grensene, ønsket antall, språket fra whisper, vinduet og selve linjene.

Prompten er skrevet på engelsk fordi den fungerer best på tvers av språk. Tittel og krok skrives på språket i transkripsjonen.

### Hvorfor fraselinjer?

Ordene grupperes i korte linjer (setningsslutt, pause over 1 s, maks 14 ord eller 7 s). Hver linje starter på et ords start og slutter på et ords slutt. Modellen kan dermed kopiere gyldige ordgrenser direkte, med langt færre tokens enn tidsstempel per ord (~25 tokens per linje). En 10-minutters video gir ~150 linjer, altså ~4 k tokens.

### Structured outputs

Med `LLM_BACKEND=anthropic` sendes også `output_config.format` med JSON-skjemaet (`core/llm/validate.py: RESPONSE_SCHEMA`), så svaret er garantert parsebar JSON. Skjemaet støtter ikke numeriske grenser, så varighet, vindu og score valideres uansett i koden.

### Validering, snapping og revisjon

`core/llm/validate.py`:

1. Henter ut JSON (tåler kodegjerder og tekst rundt).
2. Validerer hvert klipp med Pydantic (felt, typer og score 0–100).
3. Sjekker at `start < end` og at klippet ligger innenfor vinduet (±0,5 s).
4. **Snapping:** `start` → nærmeste ord-start og `end` → nærmeste ord-slutt (avvises hvis avstanden er over 1,5 s). For lange klipp kuttes på siste setningsslutt innenfor maks lengde, og for korte klipp avvises.
5. Avviser klipp som overlapper mer enn 50 % med et annet klipp i samme svar.

Ved feil får modellen forrige svar tilbake sammen med en punktliste over feilene (på engelsk, med konkrete tall som «closest is 12.40») og bes om å sende hele svaret på nytt. Dette skjer inntil `LLM_MAX_REVISIONS` ganger. Det beste delvise resultatet beholdes hvis revisjonene ikke hjelper. Ble svaret kuttet (`stop_reason=max_tokens`), får modellen beskjed om å skrive kortere.

### Lange videoer

Transkripsjoner lengre enn `LLM_CHUNK_SECONDS` (20 min) deles i vinduer med `LLM_CHUNK_OVERLAP_SECONDS` overlapp. Hvert vindu ber om noen flere kandidater enn det som trengs. Til slutt dedupliseres kandidatene (overlapp over 30 % → beholder høyeste score) og rangeres globalt.

### Kostnadskontroll

`LLMBudget` sjekker før hvert kall at antall kall og estimerte tokens (input + `max_tokens`) holder seg innenfor `LLM_MAX_CALLS_PER_JOB` og `LLM_MAX_TOKENS_PER_JOB`. Hvert kall logges med modell, input- og output-tokens og løpende sum for jobben.

### Endre eller versjonere prompten

Lag en ny fil (`select_moments_v2.txt`) i stedet for å endre v1, og bytt `PROMPT_VERSION` i `core/llm/select.py`. Testene i `tests/unit/test_llm.py` sjekker at alle plassholdere fylles ut. Kjør `make test-real` med en API-nøkkel for å se hvordan modellen faktisk svarer.
