-- The Lineup: email-only weekly list. One box, an email and a state, done. No account, no magic link.
-- People who want "Going" and connecting can still make an account later.

create table if not exists public.email_subs (
  email       text primary key check (email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$' and char_length(email) <= 200),
  home_state  text not null check (home_state ~ '^[A-Z]{2}$'),
  unsub_token uuid not null default gen_random_uuid(),
  active      boolean not null default true,
  created_at  timestamptz not null default now()
);
alter table public.email_subs enable row level security;   -- nobody reads it directly

-- Join (or switch state / rejoin). Simple flood limit.
create or replace function public.subscribe(e text, st text) returns text
language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from email_subs where created_at > now() - interval '1 minute') > 30 then
    raise exception 'Too many sign-ups right now, try again in a minute';
  end if;
  insert into email_subs (email, home_state) values (lower(btrim(e)), upper(st))
  on conflict (email) do update set home_state = excluded.home_state, active = true;
  return 'ok';
end $$;
revoke all on function public.subscribe(text, text) from public;
grant execute on function public.subscribe(text, text) to anon, authenticated;

-- The robot's list for the Monday email (skips anyone who also has an account; the account list covers them).
create or replace function public.sub_recipients()
returns table (email text, home_state text, unsub_token uuid)
language sql stable security definer set search_path = public, auth as $$
  select s.email, s.home_state, s.unsub_token from email_subs s
   where s.active and not exists (select 1 from auth.users u where lower(u.email) = s.email);
$$;
revoke all on function public.sub_recipients() from public, anon, authenticated;
grant execute on function public.sub_recipients() to service_role;

-- Unsubscribe links now work for both lists.
create or replace function public.unsubscribe(token uuid, what text default 'all') returns boolean
language plpgsql security definer set search_path = public as $$
declare hit boolean := false;
begin
  update profiles set
    weekly_digest = case when what in ('all','digest') then false else weekly_digest end,
    notify        = case when what in ('all','notify') then false else notify end
  where unsub_token = token;
  hit := found;
  update email_subs set active = false where unsub_token = token;
  return hit or found;
end $$;
revoke all on function public.unsubscribe(uuid, text) from public;
grant execute on function public.unsubscribe(uuid, text) to anon, authenticated;

-- Owner stats: count list members too.
create or replace function public.list_count() returns int
language plpgsql stable security definer set search_path = public, auth as $$
begin
  if not exists (select 1 from admins where user_id = auth.uid()) then raise exception 'Not allowed'; end if;
  return (select count(*)::int from email_subs where active);
end $$;
revoke all on function public.list_count() from public, anon;
grant execute on function public.list_count() to authenticated, service_role;
