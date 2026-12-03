// døgn configuration. Leave empty to run without accounts (progress stays in the browser).
// On Vercel, build_pages.py fills this from SUPABASE_URL, SUPABASE_ANON_KEY and DOGN_PROVIDERS.
window.DOGN = {
  supabaseUrl: "",      // e.g. https://abcdefgh.supabase.co
  supabaseAnonKey: "",  // the public "anon" key (safe to publish, protected by row level security)
  providers: ["google"] // add "apple" once Sign in with Apple is set up in Supabase
};
