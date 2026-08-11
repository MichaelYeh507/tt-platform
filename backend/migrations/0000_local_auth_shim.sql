-- 0000_local_auth_shim.sql
--
-- FOR LOCAL POSTGRES ONLY. Never run this against Supabase, which ships the real
-- auth schema, the real roles, and a GoTrue server behind them.
--
-- Why it exists. 0001 references auth.users and 0002 calls auth.uid() and
-- auth.role(). Without something providing those, the schema and every RLS
-- policy can only be tested by pointing at a live Supabase project, which means
-- the RLS tests cannot run in CI or on a laptop with no network. This shim is
-- the smallest surface that makes 0001 and 0002 apply unchanged.
--
-- It is not an authentication system. It reads the current identity from a
-- session GUC that the test harness sets directly. That is the whole point: the
-- tests want to say "now act as this user" without minting a JWT.

begin;

create schema if not exists auth;

create table if not exists auth.users (
  id    uuid primary key default gen_random_uuid(),
  email text unique
);

-- Supabase reads these from the verified JWT. Here the harness sets them, so
-- there is no signature and no trust boundary. Local only, as stated above.
create or replace function auth.uid() returns uuid
language sql stable
as $$
  select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid;
$$;

create or replace function auth.role() returns text
language sql stable
as $$
  select coalesce(nullif(current_setting('request.jwt.claim.role', true), ''), 'anon');
$$;

-- The three roles Supabase defines. `authenticated` and `anon` are ordinary
-- roles subject to RLS; `service_role` bypasses it, which is what lets the
-- harness write eval_runs while the UI cannot.
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'anon') then
    create role anon nologin;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then
    create role authenticated nologin;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'service_role') then
    create role service_role nologin bypassrls;
  end if;
end
$$;

grant usage on schema public, auth to anon, authenticated, service_role;

commit;
