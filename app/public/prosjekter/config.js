// Prosjektoversikt configuration.
// The anon key is public by design: row level security in supabase/schema.sql
// makes sure only e-mail addresses listed in the "eiere" table can see or change data.
window.PROSJEKTER = {
  supabaseUrl: "https://fpyqjdmdjquppklkfyyu.supabase.co",
  supabaseAnonKey: "sb_publishable_-OTBu1rHWiqKqdVjlus_AQ_WDMFu4SO",
  // Omtrentlige valutakurser til NOK for totalsummer. Endre ved behov.
  kurs: { NOK: 1, USD: 10.5, EUR: 11.7 }
};
