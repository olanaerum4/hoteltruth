// døgn configuration. Empty values run the game without accounts (progress stays in the browser).
// On Vercel, SUPABASE_URL, SUPABASE_ANON_KEY and DOGN_PROVIDERS override these values when set.
// The anon key is public by design: row level security in supabase/schema.sql protects the data.
window.DOGN = {
  supabaseUrl: "https://spozdmonhvreawyucdjn.supabase.co",
  supabaseAnonKey: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InNwb3pkbW9uaHZyZWF3eXVjZGpuIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTYyOTk2NjksImV4cCI6MjExMTg3NTY2OX0.5UwnhtPhkAa_NPua9TMXjHhtM0mS1lUIjKJEE-NWmZE",
  providers: []          // optional: login buttons also appear automatically for providers enabled in Supabase (Auth -> Providers)
};
