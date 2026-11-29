-- The Lineup: private traffic + usage stats, visible only to the site owner at thelineup.dev/admin/.
-- Page views are counted anonymously: no IP, no cookies, no user id. Just day + page + where they came from.

create table if not exists public.page_views (
  day  date not null default (now() at time zone 'America/New_York')::date,
  path text not null check (char_length(path) <= 120),
  ref  text not null default '' check (char_length(ref) <= 80),
  n    int  not null default 0,
  primary key (day, path, ref)
);
alter table public.page_views enable row level security;   -- nobody reads it directly

-- Unique visitors without IPs or cookies: the browser remembers only "already counted today / this week / this month"
-- and tells us yes/no. We store totals per day, nothing per person.
create table if not exists public.visitors (
  day date not null default (now() at time zone 'America/New_York')::date,
  kind text not null check (kind in ('day','week','month')),
  n int not null default 0,
  primary key (day, kind)
);
alter table public.visitors enable row level security;

create table if not exists public.admins (user_id uuid primary key references auth.users(id) on delete cascade);
alter table public.admins enable row level security;
-- The first account ever created (you) becomes the admin. Re-running this does nothing new.
insert into public.admins select id from auth.users order by created_at limit 1 on conflict do nothing;

-- Called by the site on every page load. Anyone can call it; it can only add 1 to a counter.
drop function if exists public.hit(text, text);
create or replace function public.hit(p text, r text default '', nd boolean default false, nw boolean default false, nm boolean default false) returns void
language plpgsql security definer set search_path = public as $$
begin
  insert into page_views (path, ref, n)
  values (left(coalesce(nullif(regexp_replace(p, '[?#].*$', ''), ''), '/'), 120),
          left(lower(regexp_replace(coalesce(r, ''), '^(https?://)?(www\.)?([^/:]+).*$', '\3')), 80), 1)
  on conflict (day, path, ref) do update set n = page_views.n + 1;
  if nd then insert into visitors (kind, n) values ('day', 1) on conflict (day, kind) do update set n = visitors.n + 1; end if;
  if nw then insert into visitors (kind, n) values ('week', 1) on conflict (day, kind) do update set n = visitors.n + 1; end if;
  if nm then insert into visitors (kind, n) values ('month', 1) on conflict (day, kind) do update set n = visitors.n + 1; end if;
end $$;
revoke all on function public.hit(text, text, boolean, boolean, boolean) from public;
grant execute on function public.hit(text, text, boolean, boolean, boolean) to anon, authenticated;

-- Traffic numbers (owner dashboard + emailed report).
create or replace function public.traffic_summary() returns json
language sql stable security definer set search_path = public as $$
  with t as (select (now() at time zone 'America/New_York')::date as today)
  select json_build_object(
    'visitors_today',      (select coalesce(sum(n),0) from visitors, t where kind='day' and day = t.today),
    'visitors_yesterday',  (select coalesce(sum(n),0) from visitors, t where kind='day' and day = t.today - 1),
    'visitors_this_week',  (select coalesce(sum(n),0) from visitors, t where kind='week' and day >= date_trunc('week', t.today)::date),
    'visitors_last_week',  (select coalesce(sum(n),0) from visitors, t where kind='week' and day >= date_trunc('week', t.today)::date - 7 and day < date_trunc('week', t.today)::date),
    'visitors_this_month', (select coalesce(sum(n),0) from visitors, t where kind='month' and day >= date_trunc('month', t.today)::date),
    'visitors_last_month', (select coalesce(sum(n),0) from visitors, t where kind='month' and day >= (date_trunc('month', t.today) - interval '1 month')::date and day < date_trunc('month', t.today)::date),
    'views_today',         (select coalesce(sum(n),0) from page_views, t where day = t.today),
    'views_7d',            (select coalesce(sum(n),0) from page_views, t where day > t.today - 7),
    'views_30d',           (select coalesce(sum(n),0) from page_views, t where day > t.today - 30),
    'daily',               (select coalesce(json_agg(x order by x.day), '[]') from (select v.day, v.n as visitors,
                              (select coalesce(sum(n),0) from page_views pv where pv.day = v.day) as views
                              from visitors v, t where v.kind='day' and v.day > t.today - 30) x),
    'top_pages_7d',        (select coalesce(json_agg(x), '[]') from (select path, sum(n) as views from page_views, t where day > t.today - 7 group by path order by 2 desc limit 10) x),
    'top_sources_7d',      (select coalesce(json_agg(x), '[]') from (select coalesce(nullif(ref,''),'(direct)') as ref, sum(n) as views from page_views, t where day > t.today - 7 group by 1 order by 2 desc limit 10) x)
  );
$$;
revoke all on function public.traffic_summary() from public, anon, authenticated;
grant execute on function public.traffic_summary() to service_role;

-- Everything on one dashboard. Returns nothing unless the caller is an admin.
create or replace function public.admin_stats(days int default 30) returns json
language plpgsql stable security definer set search_path = public, auth as $$
declare out json;
begin
  if not exists (select 1 from admins where user_id = auth.uid()) then
    raise exception 'Not allowed';
  end if;
  select json_build_object(
    'traffic',      traffic_summary(),
    'views_by_day', (select coalesce(json_agg(x order by x.day), '[]') from (select day, sum(n) as views from page_views
                      where day > current_date - days group by day) x),
    'top_pages',    (select coalesce(json_agg(x), '[]') from (select path, sum(n) as views from page_views
                      where day > current_date - days group by path order by 2 desc limit 15) x),
    'top_sources',  (select coalesce(json_agg(x), '[]') from (select coalesce(nullif(ref, ''), '(direct)') as ref, sum(n) as views
                      from page_views where day > current_date - days and ref not in ('thelineup.dev') group by 1 order by 2 desc limit 12) x),
    'views_total',  (select coalesce(sum(n), 0) from page_views where day > current_date - days),
    'members',      (select count(*) from profiles),
    'members_new',  (select count(*) from profiles where created_at > now() - make_interval(days => days)),
    'with_state',   (select count(*) from profiles where home_state is not null),
    'digest_on',    (select count(*) from profiles where weekly_digest and home_state is not null),
    'going_total',  (select count(*) from rsvps),
    'top_going',    (select coalesce(json_agg(x), '[]') from (select e.title, e.starts_at, count(*) as going from rsvps r join events e on e.id = r.event_id
                      group by e.title, e.starts_at order by 3 desc limit 10) x),
    'requests',     (select count(*) from connections),
    'accepted',     (select count(*) from connections where status = 'accepted'),
    'flags_open',   (select count(*) from event_flags where created_at > now() - make_interval(days => days)),
    'roles',        (select coalesce(json_agg(x), '[]') from (select role, count(*) as n from profiles group by role order by 2 desc) x)
  ) into out;
  return out;
end $$;
revoke all on function public.admin_stats(int) from public, anon;
grant execute on function public.admin_stats(int) to authenticated;
