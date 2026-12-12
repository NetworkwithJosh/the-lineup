-- The Lineup: Squads pilot. People sign up to be grouped (3-4) for a meetup that's already on The Lineup.
-- Anyone can sign up; nobody but the owner can read the list. Everything is deleted 30 days after the event.

create table if not exists public.squad_signups (
  id          uuid primary key default gen_random_uuid(),
  created_at  timestamptz not null default now(),
  event_id    text not null check (char_length(event_id) between 6 and 40),
  event_date  date not null,
  first_name  text not null check (char_length(first_name) between 1 and 40),
  contact     text not null check (char_length(contact) between 5 and 120),
  linkedin    text not null check (linkedin ~* '^https?://([a-z]+\.)?linkedin\.com/' and char_length(linkedin) <= 200),
  stage       text not null check (stage in ('student','0-2','3-7','8+')),
  area        text not null check (area in ('grc','soc','red','cloud','it','ai','other')),
  goals       text[] not null check (cardinality(goals) between 1 and 2),
  interests   text[] not null default '{}' check (cardinality(interests) <= 3),
  energy      text not null check (energy in ('starter','warm','listener')),
  arrival     text not null check (arrival in ('6','7','730')),
  company     text not null default '' check (char_length(company) <= 80),
  consent     boolean not null check (consent),
  status      text not null default 'new' check (status in ('new','verified','skipped','matched','confirmed','dropped')),
  squad       int,
  alerted     boolean not null default false,
  unique (event_id, contact)
);
alter table public.squad_signups enable row level security;

-- Sign-ups come in through this function only, with a simple flood limit.
create or replace function public.squad_signup(
  ev text, ev_date date, fname text, contact_info text, li text, stg text, ar text,
  gl text[], ints text[], en text, arr text, co text, ok boolean
) returns text
language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from squad_signups where created_at > now() - interval '1 minute') > 20 then
    raise exception 'Too many sign-ups right now, try again in a minute';
  end if;
  if ev_date < current_date then raise exception 'That night already happened'; end if;
  insert into squad_signups (event_id, event_date, first_name, contact, linkedin, stage, area, goals, interests, energy, arrival, company, consent)
  values (ev, ev_date, btrim(fname), btrim(contact_info), btrim(li), stg, ar, gl, coalesce(ints, '{}'), en, arr, btrim(coalesce(co, '')), ok)
  on conflict (event_id, contact) do update set
    first_name = excluded.first_name, linkedin = excluded.linkedin, stage = excluded.stage, area = excluded.area,
    goals = excluded.goals, interests = excluded.interests, energy = excluded.energy, arrival = excluded.arrival,
    company = excluded.company, created_at = now();
  return 'ok';
end $$;
revoke all on function public.squad_signup(text, date, text, text, text, text, text, text[], text[], text, text, text, boolean) from public;
grant execute on function public.squad_signup(text, date, text, text, text, text, text, text[], text[], text, text, text, boolean) to anon, authenticated;

-- Public: just how many have signed up (social proof). No names.
create or replace function public.squad_count(ev text) returns int
language sql stable security definer set search_path = public as $$
  select count(*)::int from squad_signups where event_id = ev and status not in ('skipped','dropped');
$$;
grant execute on function public.squad_count(text) to anon, authenticated;

-- Owner only: the full list for matching.
create or replace function public.squad_list(ev text default null) returns setof public.squad_signups
language plpgsql stable security definer set search_path = public, auth as $$
begin
  if not exists (select 1 from admins where user_id = auth.uid()) then raise exception 'Not allowed'; end if;
  return query select * from squad_signups where ev is null or event_id = ev order by created_at;
end $$;
revoke all on function public.squad_list(text) from public, anon;
grant execute on function public.squad_list(text) to authenticated;

-- Owner only: mark status / squad number while matching.
create or replace function public.squad_set(sid uuid, st text, sq int default null) returns void
language plpgsql security definer set search_path = public, auth as $$
begin
  if not exists (select 1 from admins where user_id = auth.uid()) then raise exception 'Not allowed'; end if;
  update squad_signups set status = st, squad = sq where id = sid;
end $$;
revoke all on function public.squad_set(uuid, text, int) from public, anon;
grant execute on function public.squad_set(uuid, text, int) to authenticated;

-- Robot only: new sign-ups to alert the owner about, and the 30-day purge.
create or replace function public.squad_new() returns setof public.squad_signups
language sql security definer set search_path = public as $$
  update squad_signups set alerted = true where not alerted returning *;
$$;
revoke all on function public.squad_new() from public, anon, authenticated;
grant execute on function public.squad_new() to service_role;

create or replace function public.squad_purge() returns int
language sql security definer set search_path = public as $$
  with d as (delete from squad_signups where event_date < current_date - 30 returning 1) select count(*)::int from d;
$$;
revoke all on function public.squad_purge() from public, anon, authenticated;
grant execute on function public.squad_purge() to service_role;
