-- The Lineup: "I went" + My CPE log. Each person sees and edits only their own log.

-- Keep enough about each event that a log entry still makes sense after the event drops off the site.
alter table public.events add column if not exists organizer text;
alter table public.events add column if not exists url text;
alter table public.events add column if not exists cpe_hours numeric(5,1) not null default 0;
alter table public.events add column if not exists location text;

create table if not exists public.cpe_log (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null default auth.uid() references auth.users(id) on delete cascade,
  event_id      text,                                   -- null for things added by hand
  title         text not null check (char_length(title) between 2 and 200),
  organizer     text not null default '' check (char_length(organizer) <= 120),
  activity_date date not null,
  hours         numeric(4,1) not null check (hours > 0 and hours <= 40),
  location      text not null default '' check (char_length(location) <= 160),
  url           text not null default '' check (char_length(url) <= 500),
  notes         text not null default '' check (char_length(notes) <= 500),
  created_at    timestamptz not null default now(),
  unique (user_id, event_id)
);
alter table public.cpe_log enable row level security;

drop policy if exists "own cpe log read" on public.cpe_log;
drop policy if exists "own cpe log write" on public.cpe_log;
drop policy if exists "own cpe log update" on public.cpe_log;
drop policy if exists "own cpe log delete" on public.cpe_log;
create policy "own cpe log read"   on public.cpe_log for select to authenticated using (user_id = auth.uid());
create policy "own cpe log write"  on public.cpe_log for insert to authenticated with check (user_id = auth.uid());
create policy "own cpe log update" on public.cpe_log for update to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "own cpe log delete" on public.cpe_log for delete to authenticated using (user_id = auth.uid());
grant select, insert, update, delete on public.cpe_log to authenticated;

-- Past events I said I was going to and haven't logged yet ("Did you go?").
create or replace function public.cpe_to_confirm() returns table (
  event_id text, title text, starts_at timestamptz, organizer text, url text, cpe_hours numeric, location text)
language sql stable security definer set search_path = public as $$
  select e.id, e.title, e.starts_at, coalesce(e.organizer, ''), coalesce(e.url, ''), e.cpe_hours, coalesce(e.location, '')
    from rsvps r join events e on e.id = r.event_id
   where r.user_id = auth.uid() and e.starts_at < now() and e.starts_at > now() - interval '120 days'
     and not exists (select 1 from cpe_log c where c.user_id = auth.uid() and c.event_id = e.id)
   order by e.starts_at desc;
$$;
revoke all on function public.cpe_to_confirm() from public, anon;
grant execute on function public.cpe_to_confirm() to authenticated;

-- Owner dashboard: how many people use it (counts only).
create or replace function public.cpe_stats() returns json
language plpgsql stable security definer set search_path = public, auth as $$
begin
  if not exists (select 1 from admins where user_id = auth.uid()) then raise exception 'Not allowed'; end if;
  return json_build_object('people', (select count(distinct user_id) from cpe_log), 'entries', (select count(*) from cpe_log),
                           'hours', (select coalesce(sum(hours), 0) from cpe_log));
end $$;
revoke all on function public.cpe_stats() from public, anon;
grant execute on function public.cpe_stats() to authenticated;
