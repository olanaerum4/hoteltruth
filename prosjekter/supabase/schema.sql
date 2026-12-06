-- Prosjektoversikt: database schema for Supabase.
-- Only e-mail addresses listed in public.eiere can read or write anything.
-- After running this, add your own address:
--   insert into public.eiere (epost) values ('din@epost.no');

create table if not exists public.eiere (
  epost text primary key
);
alter table public.eiere enable row level security;
-- No policies on eiere: it is only managed from the Supabase dashboard / SQL.

create or replace function public.er_eier()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from public.eiere
    where lower(epost) = lower(coalesce(auth.jwt() ->> 'email', ''))
  );
$$;
revoke all on function public.er_eier() from public, anon;
grant execute on function public.er_eier() to authenticated;

create table if not exists public.prosjekter (
  id uuid primary key default gen_random_uuid(),
  navn text not null,
  beskrivelse text not null default '',
  status text not null default 'aktiv'
    check (status in ('ide', 'aktiv', 'pause', 'ferdig', 'arkivert')),
  prioritet smallint not null default 2 check (prioritet between 1 and 3),
  neste_steg text not null default '',
  notater text not null default '',
  lenke text not null default '',
  repo text not null default '',
  tagger text[] not null default '{}',
  frist date,
  farge text not null default '#6366f1',
  opprettet timestamptz not null default now(),
  oppdatert timestamptz not null default now()
);

create table if not exists public.oppgaver (
  id uuid primary key default gen_random_uuid(),
  prosjekt_id uuid not null references public.prosjekter (id) on delete cascade,
  tekst text not null,
  ferdig boolean not null default false,
  opprettet timestamptz not null default now()
);
create index if not exists oppgaver_prosjekt_idx on public.oppgaver (prosjekt_id);

create or replace function public.sett_oppdatert()
returns trigger language plpgsql set search_path = public as $$
begin
  new.oppdatert = now();
  return new;
end;
$$;
drop trigger if exists prosjekter_oppdatert on public.prosjekter;
create trigger prosjekter_oppdatert before update on public.prosjekter
  for each row execute function public.sett_oppdatert();

alter table public.prosjekter enable row level security;
alter table public.oppgaver enable row level security;

drop policy if exists "eier har full tilgang" on public.prosjekter;
create policy "eier har full tilgang" on public.prosjekter
  for all to authenticated using (public.er_eier()) with check (public.er_eier());

drop policy if exists "eier har full tilgang" on public.oppgaver;
create policy "eier har full tilgang" on public.oppgaver
  for all to authenticated using (public.er_eier()) with check (public.er_eier());

revoke all on public.prosjekter, public.oppgaver, public.eiere from anon;

-- ---------- Del 2: to do uten prosjekt, kostnader, domener og timer ----------
alter table public.oppgaver alter column prosjekt_id drop not null;
alter table public.oppgaver add column if not exists frist date;

create table if not exists public.kostnader (
  id uuid primary key default gen_random_uuid(),
  prosjekt_id uuid references public.prosjekter (id) on delete set null,
  navn text not null,
  kategori text not null default 'abonnement' check (kategori in ('abonnement', 'api', 'hosting', 'annet')),
  belop numeric(12,2) not null default 0 check (belop >= 0),
  valuta text not null default 'NOK' check (valuta in ('NOK', 'USD', 'EUR')),
  intervall text not null default 'maned' check (intervall in ('maned', 'aar', 'engang')),
  neste_betaling date,
  notat text not null default '',
  opprettet timestamptz not null default now()
);

create table if not exists public.domener (
  id uuid primary key default gen_random_uuid(),
  prosjekt_id uuid references public.prosjekter (id) on delete set null,
  domene text not null,
  registrar text not null default '',
  utloper date,
  pris_aar numeric(12,2) not null default 0 check (pris_aar >= 0),
  valuta text not null default 'NOK' check (valuta in ('NOK', 'USD', 'EUR')),
  auto_fornyelse boolean not null default false,
  notat text not null default '',
  opprettet timestamptz not null default now()
);

create table if not exists public.timer (
  id uuid primary key default gen_random_uuid(),
  prosjekt_id uuid references public.prosjekter (id) on delete set null,
  dato date not null default current_date,
  timer numeric(5,2) not null check (timer > 0 and timer <= 24),
  notat text not null default '',
  opprettet timestamptz not null default now()
);

create index if not exists kostnader_prosjekt_idx on public.kostnader (prosjekt_id);
create index if not exists domener_prosjekt_idx on public.domener (prosjekt_id);
create index if not exists timer_prosjekt_idx on public.timer (prosjekt_id);
create index if not exists timer_dato_idx on public.timer (dato);

alter table public.kostnader enable row level security;
alter table public.domener enable row level security;
alter table public.timer enable row level security;

drop policy if exists "eier har full tilgang" on public.kostnader;
create policy "eier har full tilgang" on public.kostnader
  for all to authenticated using (public.er_eier()) with check (public.er_eier());
drop policy if exists "eier har full tilgang" on public.domener;
create policy "eier har full tilgang" on public.domener
  for all to authenticated using (public.er_eier()) with check (public.er_eier());
drop policy if exists "eier har full tilgang" on public.timer;
create policy "eier har full tilgang" on public.timer
  for all to authenticated using (public.er_eier()) with check (public.er_eier());

revoke all on public.kostnader, public.domener, public.timer from anon;

-- ---------- Del 3: «Har gjort»-logg per prosjekt ----------
create table if not exists public.gjort (
  id uuid primary key default gen_random_uuid(),
  prosjekt_id uuid not null references public.prosjekter (id) on delete cascade,
  oppgave_id uuid references public.oppgaver (id) on delete set null,
  tekst text not null,
  dato date not null default current_date,
  opprettet timestamptz not null default now()
);
create index if not exists gjort_prosjekt_idx on public.gjort (prosjekt_id);
create index if not exists gjort_oppgave_idx on public.gjort (oppgave_id);
create index if not exists gjort_dato_idx on public.gjort (dato);
alter table public.gjort enable row level security;
drop policy if exists "eier har full tilgang" on public.gjort;
create policy "eier har full tilgang" on public.gjort
  for all to authenticated using (public.er_eier()) with check (public.er_eier());
revoke all on public.gjort from anon;
