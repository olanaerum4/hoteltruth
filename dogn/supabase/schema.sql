-- døgn: database for accounts, synced progress and the daily leaderboard.
-- Paste into Supabase: SQL Editor -> New query -> Run. Safe to run again.

-- 1. Synced progress: one row per player (anonymous or permanent account)
create table if not exists public.progress (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  data       jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  constraint progress_size check (pg_column_size(data) < 200000)
);
alter table public.progress enable row level security;

drop policy if exists "les egen fremgang" on public.progress;
create policy "les egen fremgang" on public.progress
  for select to authenticated using (auth.uid() = user_id);
drop policy if exists "lag egen fremgang" on public.progress;
create policy "lag egen fremgang" on public.progress
  for insert to authenticated with check (auth.uid() = user_id);
drop policy if exists "oppdater egen fremgang" on public.progress;
create policy "oppdater egen fremgang" on public.progress
  for update to authenticated using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- 2. Daily leaderboard: everyone can read, writes only through submit_daily()
create table if not exists public.daily_scores (
  user_id    uuid not null references auth.users (id) on delete cascade,
  dato       date not null,
  nick       text not null check (char_length(nick) between 1 and 20),
  n          int  not null,
  total      int  not null,
  t          int  not null,
  updated_at timestamptz not null default now(),
  primary key (user_id, dato),
  check (n >= 0 and n <= total and total between 1 and 100 and t between 1000 and 86400000)
);
create index if not exists daily_scores_dato on public.daily_scores (dato, n desc, t asc);
alter table public.daily_scores enable row level security;

drop policy if exists "alle leser topplista" on public.daily_scores;
create policy "alle leser topplista" on public.daily_scores
  for select to anon, authenticated using (true);

-- Keeps each player's best result per day. Only today and yesterday (Norwegian time) are accepted.
create or replace function public.submit_daily(p_dato date, p_nick text, p_n int, p_total int, p_t int)
returns void language plpgsql security definer set search_path = public as $$
declare
  today date := (now() at time zone 'Europe/Oslo')::date;
  nick  text := left(coalesce(nullif(btrim(regexp_replace(p_nick, '[[:cntrl:]<>]', '', 'g')), ''), 'Anonym'), 20);
begin
  if auth.uid() is null then raise exception 'ikke innlogget'; end if;
  if p_dato not in (today, today - 1) then raise exception 'feil dato'; end if;
  insert into daily_scores (user_id, dato, nick, n, total, t)
  values (auth.uid(), p_dato, nick, p_n, p_total, p_t)
  on conflict (user_id, dato) do update set
    nick = excluded.nick,
    total = excluded.total,
    n = case when excluded.n > daily_scores.n or (excluded.n = daily_scores.n and excluded.t < daily_scores.t) then excluded.n else daily_scores.n end,
    t = case when excluded.n > daily_scores.n or (excluded.n = daily_scores.n and excluded.t < daily_scores.t) then excluded.t else daily_scores.t end,
    updated_at = now();
end $$;
revoke all on function public.submit_daily(date, text, int, int, int) from public, anon;
grant execute on function public.submit_daily(date, text, int, int, int) to authenticated;

-- 3. "Slett kontoen min": removes the auth user; progress and scores follow via on delete cascade
create or replace function public.delete_me()
returns void language sql security definer set search_path = public, auth as $$
  delete from auth.users where id = auth.uid();
$$;
revoke all on function public.delete_me() from public, anon;
grant execute on function public.delete_me() to authenticated;

-- 4. Housekeeping (optional): drop leaderboard rows older than 90 days
-- delete from public.daily_scores where dato < current_date - 90;

-- 5. Player profiles: name, username, home county, avatar colour and public stats
create table if not exists public.profiles (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  username   text not null unique check (username ~ '^[a-z0-9_æøå]{3,20}$'
               and username not in ('admin','administrator','dogn','døgn','support','moderator','hjelp','anonym','claude','system','spill','profil')),
  name       text not null check (char_length(btrim(name)) between 2 and 30 and name !~ '[<>[:cntrl:]]'),
  fylke      text check (fylke is null or fylke ~ '^[0-9]{2}$'),
  farge      text not null default 'gull' check (farge in ('gull','bla','rod','gronn','lilla','oransje','turkis','gra')),
  public     boolean not null default true,
  stats      jsonb not null default '{}'::jsonb check (pg_column_size(stats) < 20000),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.profiles enable row level security;
drop policy if exists "offentlige profiler og egen" on public.profiles;
create policy "offentlige profiler og egen" on public.profiles
  for select to anon, authenticated using (public or auth.uid() = user_id);
drop policy if exists "lag egen profil" on public.profiles;
create policy "lag egen profil" on public.profiles
  for insert to authenticated with check (auth.uid() = user_id);
drop policy if exists "oppdater egen profil" on public.profiles;
create policy "oppdater egen profil" on public.profiles
  for update to authenticated using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- Is a username free? Sees private profiles too, but only returns true/false.
create or replace function public.username_free(p_username text)
returns boolean language sql stable security definer set search_path = public as $$
  select not exists (select 1 from profiles where username = lower(btrim(p_username)) and user_id <> coalesce(auth.uid(), '00000000-0000-0000-0000-000000000000'::uuid));
$$;
revoke all on function public.username_free(text) from public;
grant execute on function public.username_free(text) to anon, authenticated;

-- The daily leaderboard uses the profile name when the player has one (replaces submit_daily above)
create or replace function public.submit_daily(p_dato date, p_nick text, p_n int, p_total int, p_t int)
returns void language plpgsql security definer set search_path = public as $$
declare
  today date := (now() at time zone 'Europe/Oslo')::date;
  pname text;
  nick  text;
begin
  if auth.uid() is null then raise exception 'ikke innlogget'; end if;
  if p_dato not in (today, today - 1) then raise exception 'feil dato'; end if;
  select name into pname from profiles where user_id = auth.uid();
  nick := left(coalesce(pname, nullif(btrim(regexp_replace(p_nick, '[[:cntrl:]<>]', '', 'g')), ''), 'Anonym'), 20);
  insert into daily_scores (user_id, dato, nick, n, total, t)
  values (auth.uid(), p_dato, nick, p_n, p_total, p_t)
  on conflict (user_id, dato) do update set
    nick = excluded.nick,
    total = excluded.total,
    n = case when excluded.n > daily_scores.n or (excluded.n = daily_scores.n and excluded.t < daily_scores.t) then excluded.n else daily_scores.n end,
    t = case when excluded.n > daily_scores.n or (excluded.n = daily_scores.n and excluded.t < daily_scores.t) then excluded.t else daily_scores.t end,
    updated_at = now();
end $$;
revoke all on function public.submit_daily(date, text, int, int, int) from public, anon;
grant execute on function public.submit_daily(date, text, int, int, int) to authenticated;

-- Keep today's leaderboard name in step when a player renames themselves
create or replace function public.profiles_sync_nick()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  if new.name is distinct from old.name then
    update daily_scores set nick = left(new.name, 20)
     where user_id = new.user_id and dato >= (now() at time zone 'Europe/Oslo')::date - 1;
  end if;
  return new;
end $$;
drop trigger if exists profiles_sync_nick on public.profiles;
create trigger profiles_sync_nick after update on public.profiles for each row execute function public.profiles_sync_nick();
