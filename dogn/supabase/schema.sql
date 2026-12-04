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

-- 6. Newsletter opt-in (never pre-ticked; consent time stored) and all leaderboards in one call
alter table public.profiles add column if not exists newsletter boolean not null default false;
alter table public.profiles add column if not exists newsletter_at timestamptz;
create or replace function public.profiles_newsletter_stamp()
returns trigger language plpgsql as $$
begin
  if new.newsletter and (tg_op = 'INSERT' or not coalesce(old.newsletter, false)) then new.newsletter_at := now(); end if;
  if not new.newsletter then new.newsletter_at := null; end if;
  return new;
end $$;
drop trigger if exists profiles_newsletter_stamp on public.profiles;
create trigger profiles_newsletter_stamp before insert or update on public.profiles for each row execute function public.profiles_newsletter_stamp();

-- Names and links only for public profiles; private ones are counted in the fylke battle only.
create or replace function public.toplists()
returns jsonb language sql stable security definer set search_path = public as $$
  with d as (select (now() at time zone 'Europe/Oslo')::date as today),
  w as (select date_trunc('week', today)::date as start, today from d),
  week as (
    select coalesce(p.name, max(s.nick)) as name, p.username, p.farge, sum(s.n)::int as n, sum(s.t)::bigint as t, count(*)::int as days
    from daily_scores s cross join w left join profiles p on p.user_id = s.user_id and p.public
    where s.dato between w.start and w.today
    group by s.user_id, p.name, p.username, p.farge
    order by n desc, t asc limit 25),
  known as (
    select name, username, farge, coalesce((stats->>'kn')::int, 0) as kn
    from profiles where public order by kn desc, created_at limit 25),
  streak as (
    select name, username, farge, coalesce((stats->>'st')::int, 0) as st
    from profiles where public and updated_at > now() - interval '2 days' and coalesce((stats->>'st')::int, 0) > 0
    order by st desc, updated_at desc limit 25),
  fylker as (
    select fylke, count(*)::int as players, round(avg(coalesce((stats->>'kn')::int, 0)))::int as avg_kn, sum(coalesce((stats->>'kn')::int, 0))::int as total
    from profiles where fylke is not null group by fylke order by avg_kn desc, players desc)
  select jsonb_build_object(
    'today', (select today from d),
    'players_today', (select count(*) from daily_scores where dato = (select today from d)),
    'players_week', (select count(distinct user_id) from daily_scores, w where dato between w.start and w.today),
    'profiles', (select count(*) from profiles),
    'week', coalesce((select jsonb_agg(to_jsonb(week)) from week), '[]'::jsonb),
    'known', coalesce((select jsonb_agg(to_jsonb(known)) from known), '[]'::jsonb),
    'streak', coalesce((select jsonb_agg(to_jsonb(streak)) from streak), '[]'::jsonb),
    'fylker', coalesce((select jsonb_agg(to_jsonb(fylker)) from fylker), '[]'::jsonb));
$$;
revoke all on function public.toplists() from public;
grant execute on function public.toplists() to anon, authenticated;

-- Newsletter list for sending (run in the SQL editor; service role only):
-- select p.name, u.email, p.newsletter_at from profiles p join auth.users u on u.id = p.user_id
-- where p.newsletter and u.email is not null order by p.newsletter_at;

-- 7. Points: rarer kommuner give more (1-5, stored in kart.json as "pt"). Leaderboards rank by points, then time.
alter table public.daily_scores add column if not exists p int not null default 0;
update public.daily_scores set p = n where p = 0 and n > 0;
alter table public.daily_scores drop constraint if exists daily_scores_points_check;
alter table public.daily_scores add constraint daily_scores_points_check check (p between n and n * 5);
drop index if exists daily_scores_dato;
create index if not exists daily_scores_dato_p on public.daily_scores (dato, p desc, t asc);
-- submit_daily(p_dato, p_nick, p_n, p_total, p_t, p_p) keeps the best result by points, then time,
-- and rejects points outside n..5n. The 5-argument version stays for cached pages (1 point each).
-- toplists() ranks the week by summed points. See the "dogn_points" migration in Supabase for the full bodies.

-- ---------- Hardening (advisor fixes) ----------
alter function public.profiles_newsletter_stamp() set search_path = public;
revoke execute on function public.profiles_sync_nick() from public, anon, authenticated;
revoke execute on function public.profiles_newsletter_stamp() from public, anon, authenticated;
-- (select auth.uid()) is evaluated once per query instead of once per row
alter policy "lag egen profil" on public.profiles with check ((select auth.uid()) = user_id);
alter policy "offentlige profiler og egen" on public.profiles using (public or (select auth.uid()) = user_id);
alter policy "oppdater egen profil" on public.profiles using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
alter policy "lag egen fremgang" on public.progress with check ((select auth.uid()) = user_id);
alter policy "les egen fremgang" on public.progress using ((select auth.uid()) = user_id);
alter policy "oppdater egen fremgang" on public.progress using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
