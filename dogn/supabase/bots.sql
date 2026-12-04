-- døgn: robotspillere (🤖) som spiller døgnets utfordring, så topplistene har noen å måle seg mot.
-- They are clearly marked as bots in the UI, never counted as «spillere» and never in Fylkeskampen.
-- Run after schema.sql. Needs pg_cron.

create extension if not exists pg_cron;

alter table public.profiles add column if not exists bot boolean not null default false;

-- Signed-in users can never mark themselves (or anyone) as a bot
create or replace function public.profiles_guard_bot() returns trigger language plpgsql set search_path = public as $$
begin
  if (select auth.uid()) is not null then
    new.bot := case when tg_op = 'UPDATE' then old.bot else false end;
  end if;
  return new;
end $$;
drop trigger if exists profiles_guard_bot on public.profiles;
create trigger profiles_guard_bot before insert or update on public.profiles for each row execute function public.profiles_guard_bot();
revoke execute on function public.profiles_guard_bot() from public, anon, authenticated;

-- Bot players: skill 0..1, seconds per kommune, usual minute of the day, chance to skip a day
create table if not exists public.bots (
  user_id uuid primary key references auth.users on delete cascade,
  skill real not null check (skill between 0 and 1),
  speed real not null,
  minute_of_day int not null check (minute_of_day between 0 and 1439),
  skip real not null default 0.1);
alter table public.bots enable row level security;

-- Points of every kommune per fylke (pt in kart.json). Regenerate if kart.json points change.
create table if not exists public.fylke_pts (fylke text primary key, pts int[] not null);
alter table public.fylke_pts enable row level security;
insert into public.fylke_pts (fylke, pts) values
('11','{3,2,4,2,1,4,2,2,5,2,5,1,1,2,5,1,2,4,4,2,2,3,3}'),('15','{3,3,4,3,4,3,3,1,4,2,3,3,2,3,3,3,4,4,4,2,4,3,3,3,2,1,3}'),('18','{4,3,5,3,5,3,4,5,2,3,5,4,4,5,4,5,3,5,2,1,4,2,4,5,3,2,5,4,3,4,5,3,5,4,3,5,3,4,5,5,3}'),('31','{3,5,1,3,3,1,1,3,3,3,1,1}'),('32','{2,1,1,2,2,1,2,2,1,3,2,2,4,1,3,2,1,3,2,2,2}'),('33','{3,3,4,2,2,4,3,4,5,4,5,1,4,2,2,4,1,3}'),('34','{3,3,4,4,1,3,4,4,2,2,2,4,4,2,3,4,3,4,4,2,3,3,1,3,2,3,4,3,3,3,4,4,3,4,4,4,3,5,3,3,3,2,3,4,1,3}'),('39','{2,1,1,1,2,2}'),('40','{3,2,1,2,2,4,3,4,3,1,3,4,3,4,4,4,5}'),('42','{3,4,4,2,2,4,5,2,5,5,5,5,3,3,3,1,4,4,3,3,1,3,2,3,2}'),('46','{4,3,4,1,4,5,2,2,2,2,5,3,3,4,3,1,2,4,4,5,4,2,4,3,3,2,2,5,4,4,5,3,3,1,2,5,3,3,2,4,4,3,3}'),('50','{3,3,4,4,5,3,2,4,3,3,5,3,3,3,5,5,3,4,3,3,2,2,1,2,3,2,2,4,2,5,3,4,5,5,3,4,2,5}'),('55','{5,5,3,4,4,4,5,2,5,1,3,4,3,4,3,2,4,5,4,4,3}'),('56','{5,5,2,2,4,5,5,3,4,4,5,4,5,3,3,5,4,4}')
on conflict (fylke) do update set pts = excluded.pts;

-- Same rotation as dailyFylke() in index.html (verified identical for 1126 days). Keep the two in sync.
create or replace function public.daily_fylke(d date) returns text language plpgsql immutable set search_path = public as $$
declare
  c text[] := array['31','32','33','34','39','40','42','11','46','15','50','18','55','56'];
  len int := 14; n int := d - date '2026-12-01'; cyc int; s bigint; j int; tmp text;
begin
  cyc := floor(n::numeric / len);
  s := ((cyc + 1)::bigint * 9973) % 2147483647; if s = 0 then s := 1; end if;
  for i in reverse len - 1 .. 1 loop
    s := (s * 16807) % 2147483647;
    j := s % (i + 1);
    tmp := c[i + 1]; c[i + 1] := c[j + 1]; c[j + 1] := tmp;
  end loop;
  return c[((n % len) + len) % len + 1];
end $$;

-- One bot plays one date. Bigger kommuner (fewer points) are easier to know.
create or replace function public.bot_round(b public.bots, d date) returns void language plpgsql security definer set search_path = public as $$
declare
  pts int[] := (select fp.pts from fylke_pts fp where fp.fylke = daily_fylke(d));
  x int; n int := 0; p int := 0; t int; st int; kn int;
begin
  if pts is null or exists (select 1 from daily_scores s where s.user_id = b.user_id and s.dato = d) then return; end if;
  foreach x in array pts loop
    if random() < power(b.skill, 0.35 + x * 0.45) then n := n + 1; p := p + x; end if;
  end loop;
  t := least(86400000, greatest(1000, round((15 + n * b.speed * (0.7 + random() * 0.6) + (cardinality(pts) - n) * 2) * 1000)::int));
  insert into daily_scores (user_id, dato, nick, n, total, t, p)
  select b.user_id, d, left(pr.name, 20), n, cardinality(pts), t, p from profiles pr where pr.user_id = b.user_id;
  st := case when exists (select 1 from daily_scores s where s.user_id = b.user_id and s.dato = d - 1)
             then coalesce((select (stats->>'st')::int from profiles where user_id = b.user_id), 0) + 1 else 1 end;
  kn := least(round(357 * (0.15 + 0.85 * b.skill))::int,
              coalesce((select (stats->>'kn')::int from profiles where user_id = b.user_id), 0) + n / 3 + floor(random() * 3)::int);
  update profiles set stats = coalesce(stats, '{}'::jsonb) || jsonb_build_object('st', st, 'kn', kn), updated_at = now()
  where user_id = b.user_id;
end $$;

-- Every 15 min: each bot plays once a day around its usual time (± up to 90 min) and skips some days
create or replace function public.bots_play() returns int language plpgsql security definer set search_path = public as $$
declare
  now_oslo timestamp := now() at time zone 'Europe/Oslo';
  today date := now_oslo::date;
  mins int := extract(hour from now_oslo)::int * 60 + extract(minute from now_oslo)::int;
  b public.bots; c int := 0; h int;
begin
  for b in select * from bots loop
    h := abs(hashtext(b.user_id::text || today::text));
    continue when (h % 1000) / 1000.0 < b.skip;
    continue when mins < least(1430, b.minute_of_day + (h / 1000) % 91);
    if not exists (select 1 from daily_scores s where s.user_id = b.user_id and s.dato = today) then
      perform bot_round(b, today); c := c + 1;
    end if;
  end loop;
  return c;
end $$;
revoke execute on function public.daily_fylke(date) from public, anon, authenticated;
revoke execute on function public.bot_round(public.bots, date) from public, anon, authenticated;
revoke execute on function public.bots_play() from public, anon, authenticated;

-- The 12 bots (no email, no identities: nobody can log in as them)
do $$
declare r record; uid uuid;
begin
  for r in select * from (values
    ('Robo-Rita','robo_rita','gull',0.96,4.5,7*60+10,0.05), ('Robo-Ragnar','robo_ragnar','bla',0.9,5.5,21*60+5,0.08),
    ('Robo-Kari','robo_kari','rod',0.82,6.0,12*60+20,0.1),  ('Robo-Odd','robo_odd','gronn',0.74,7.0,18*60+40,0.12),
    ('Robo-Sigrid','robo_sigrid','lilla',0.66,6.5,8*60+15,0.15), ('Robo-Tor','robo_tor','oransje',0.58,8.0,16*60+30,0.15),
    ('Robo-Ingrid','robo_ingrid','turkis',0.5,7.5,20*60,0.2), ('Robo-Per','robo_per','gra',0.42,9.0,11*60+45,0.2),
    ('Robo-Solveig','robo_solveig','gull',0.35,9.5,19*60+20,0.25), ('Robo-Arne','robo_arne','bla',0.28,10.0,14*60,0.25),
    ('Robo-Liv','robo_liv','rod',0.2,11.0,9*60+30,0.3), ('Robo-Nils','robo_nils','gronn',0.12,12.0,22*60,0.35)
  ) as v(name, username, farge, skill, speed, mod, skip) loop
    select user_id into uid from public.profiles where username = r.username;
    if uid is null then
      uid := gen_random_uuid();
      insert into auth.users (id, instance_id, aud, role, is_anonymous, raw_app_meta_data, raw_user_meta_data, created_at, updated_at)
      values (uid, '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', true,
              '{"provider":"bot","providers":[],"bot":true}'::jsonb, '{}'::jsonb, now(), now());
      insert into public.profiles (user_id, username, name, fylke, farge, public, stats, bot, created_at, updated_at)
      values (uid, r.username, r.name, null, r.farge, true, '{"kn":0,"st":0}'::jsonb, true, now(), now());
    end if;
    insert into public.bots (user_id, skill, speed, minute_of_day, skip) values (uid, r.skill, r.speed, r.mod, r.skip)
    on conflict (user_id) do update set skill = excluded.skill, speed = excluded.speed, minute_of_day = excluded.minute_of_day, skip = excluded.skip;
  end loop;
end $$;

select cron.unschedule(jobid) from cron.job where jobname = 'dogn-bots';
select cron.schedule('dogn-bots', '*/15 * * * *', $$select public.bots_play()$$);

-- toplists(): bots carry a `bot` flag; players_today / players_week / profiles / fylker count people only.
-- Replaces the version in schema.sql.
create or replace function public.toplists() returns jsonb language sql stable security definer set search_path = public as $function$
  with d as (select (now() at time zone 'Europe/Oslo')::date as today),
  w as (select date_trunc('week', today)::date as start, today from d),
  bots as (select user_id from profiles where bot),
  week as (
    select coalesce(p.name, max(s.nick)) as name, p.username, p.farge, coalesce(p.bot, false) as bot, sum(s.p)::int as p, sum(s.n)::int as n, sum(s.t)::bigint as t, count(*)::int as days
    from daily_scores s cross join w left join profiles p on p.user_id = s.user_id and p.public
    where s.dato between w.start and w.today
    group by s.user_id, p.name, p.username, p.farge, p.bot
    order by p desc, t asc limit 25),
  known as (
    select name, username, farge, bot, coalesce((stats->>'kn')::int, 0) as kn
    from profiles where public order by kn desc, created_at limit 25),
  streak as (
    select name, username, farge, bot, coalesce((stats->>'st')::int, 0) as st
    from profiles where public and updated_at > now() - interval '2 days' and coalesce((stats->>'st')::int, 0) > 0
    order by st desc, updated_at desc limit 25),
  fylker as (
    select fylke, count(*)::int as players, round(avg(coalesce((stats->>'kn')::int, 0)))::int as avg_kn, sum(coalesce((stats->>'kn')::int, 0))::int as total
    from profiles where fylke is not null and not bot group by fylke order by avg_kn desc, players desc)
  select jsonb_build_object(
    'today', (select today from d),
    'players_today', (select count(*) from daily_scores where dato = (select today from d) and user_id not in (select user_id from bots)),
    'players_week', (select count(distinct user_id) from daily_scores, w where dato between w.start and w.today and user_id not in (select user_id from bots)),
    'profiles', (select count(*) from profiles where not bot),
    'bots', (select count(*) from bots),
    'week', coalesce((select jsonb_agg(to_jsonb(week)) from week), '[]'::jsonb),
    'known', coalesce((select jsonb_agg(to_jsonb(known)) from known), '[]'::jsonb),
    'streak', coalesce((select jsonb_agg(to_jsonb(streak)) from streak), '[]'::jsonb),
    'fylker', coalesce((select jsonb_agg(to_jsonb(fylker)) from fylker), '[]'::jsonb));
$function$;

-- Turn the bots off:   select cron.unschedule('dogn-bots');
-- Remove them:         delete from auth.users where id in (select user_id from public.bots);
