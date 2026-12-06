# 🗂️ Prosjekter

En privat oversikt over egne prosjekter. Selve siden ligger i `app/public/prosjekter/` og publiseres med hoteltruth-prosjektet på Vercel under **/prosjekter**. Supabase er database og innlogging.

**Funksjoner**

- 🏠 **I dag:** hilsen, oppgaver som haster (forfalt, i dag, i morgen, neste 7 dager), ukemål og streak, fokusprosjekter og hva som kommer de neste 30 dagene.
- ✨ **Smart hurtiglegging:** skriv «Ringe regnskapsfører #hoteltruth fredag», så kobles oppgaven til prosjektet og får frist automatisk (`i dag`, `i morgen`, `neste uke`, `om 3 dager`, `12.12` …).
- 🔍 **Kommandopalett (Ctrl/⌘ K):** søk i alt og kjør handlinger. Ingen treff? Trykk Enter for å lage en oppgave.
- ⏱️ **Stoppeklokke:** start fra toppen, et prosjektkort eller med `T`. Ved stopp foreslås tiden avrundet til nærmeste kvarter. Klokka overlever at du lukker fanen.
- 🗂️ **Prosjekter:** som kort eller som Kanban-tavle med dra og slipp. Status, prioritet, frist, neste steg, notater, lenker, tagger, farge, fremdrift, kostnad og timer.
- ✅ **Har gjort:** logg over det du har fått gjort på hvert prosjekt. Oppgaver du huker av dukker opp her automatisk, og du kan logge ting manuelt. Vises også på «I dag».
- ✅ **To do:** alle oppgaver samlet og gruppert etter frist. Oppgaver på prosjekter dukker opp automatisk.
- 💰 **Kostnader** og 🌐 **domener** med totalsum per måned, fordeling og varsel før domener går ut.
- 📊 **Timer:** aktivitetskart for de siste 26 ukene, ukemål, sammenligning med uka før og hurtigvalg.
- ↩️ **Angre** når du sletter eller flytter noe, og 🎉 konfetti når du blir ferdig med ting.
- 🌓 Lys, mørk eller automatisk tema, hurtigtaster (`?`), sikkerhetskopi som JSON, mobilvennlig fanelinje nederst, og kan legges på hjemskjermen som en app.

## Kun du har tilgang

- Row level security i `supabase/schema.sql` slipper bare inn e-postadresser som står i tabellen `eiere`.
- Alle andre som eventuelt lager en konto ser bare «Ingen tilgang» og kan verken lese eller skrive noe.
- Siden har `noindex`, så søkemotorer ikke lister den.

## Oppsett

1. Kjør `supabase/schema.sql` i SQL-editoren i Supabase.
2. Legg til deg selv: `insert into public.eiere (epost) values ('din@epost.no');`
3. Fyll inn `supabaseUrl` og `supabaseAnonKey` i `app/public/prosjekter/config.js` (der ligger også valutakursene som brukes i totalsummene).
4. Push til `main`, så publiseres siden på https://hoteltruth.vercel.app/prosjekter/.
5. Åpne siden, trykk «Første gang? Opprett konto», bekreft e-posten og logg inn.
6. Slå av nye registreringer i Supabase: *Authentication → Sign In / Providers → Allow new users to sign up*.
