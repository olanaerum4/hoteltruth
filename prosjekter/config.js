// Prosjektoversikt configuration.
// The anon key is public by design: row level security in supabase/schema.sql
// makes sure only e-mail addresses listed in the "eiere" table can see or change data.
window.PROSJEKTER = {
  supabaseUrl: "",
  supabaseAnonKey: ""
};
