# 🗂️ Prosjekter

En privat oversikt over egne prosjekter. Selve siden ligger i `app/public/prosjekter/` og publiseres med hoteltruth-prosjektet på Vercel under **/prosjekter**. Supabase er database og innlogging.

**Funksjoner**

- 🗂️ **Prosjekter:** kort med status, prioritet, frist, neste steg, notater, lenker, tagger, farge, fremdrift, kostnad per måned og timer denne uka. Søk med `/`.
- ✅ **To do:** én samlet liste med alle oppgaver. Oppgaver lagt inn på et prosjekt dukker opp her automatisk, og generelle oppgaver uten prosjekt kan legges til direkte. Frister, filtre per prosjekt og varsel om passerte frister.
- 💰 **Kostnader:** abonnementer, API-er og hosting per prosjekt, i NOK/USD/EUR, månedlig, årlig eller engangs. Totalsum per måned og år, fordelt per prosjekt og type. Domener regnes med automatisk.
- 🌐 **Domener:** utløpsdato, registrar, pris og auto-fornyelse, med varsel 30 dager før et domene går ut.
- ⏱️ **Timer:** logg tid raskt («2 t i dag»), med ukesoversikt per prosjekt og dag, sammenligning med uka før og sum for måneden.
- Varsler øverst på siden, og lys/mørk modus som følger systemet.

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
