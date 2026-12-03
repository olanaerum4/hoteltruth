# 🗂️ Prosjekter

En privat oversikt over egne prosjekter. Selve siden ligger i `app/public/prosjekter/` og publiseres med hoteltruth-prosjektet på Vercel under **/prosjekter**. Supabase er database og innlogging.

**Funksjoner:** prosjektkort med status (idé / aktiv / pause / ferdig / arkivert), prioritet, frist, neste steg, notater, lenker til nettside og repo, tagger, egen farge, oppgavelister med fremdriftslinje, søk (trykk `/`), filtrering, sortering og statistikk. Lys og mørk modus følger systemet.

## Kun du har tilgang

- Row level security i `supabase/schema.sql` slipper bare inn e-postadresser som står i tabellen `eiere`.
- Alle andre som eventuelt lager en konto ser bare «Ingen tilgang» og kan verken lese eller skrive noe.
- Siden har `noindex`, så søkemotorer ikke lister den.

## Oppsett

1. Kjør `supabase/schema.sql` i SQL-editoren i Supabase.
2. Legg til deg selv: `insert into public.eiere (epost) values ('din@epost.no');`
3. Fyll inn `supabaseUrl` og `supabaseAnonKey` i `app/public/prosjekter/config.js`.
4. Push til `main`, så publiseres siden på https://hoteltruth.vercel.app/prosjekter/.
5. Åpne siden, trykk «Første gang? Opprett konto», bekreft e-posten og logg inn.
6. Slå av nye registreringer i Supabase: *Authentication → Sign In / Providers → Allow new users to sign up*.
