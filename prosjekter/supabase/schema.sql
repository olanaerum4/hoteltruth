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
