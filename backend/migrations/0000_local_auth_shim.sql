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

-- ============ refusal, before anything is created ============
-- The comment above is not a guard, and neither is the fixture's decision to
-- skip this file. Both are conventions, and this is the one file in the
-- repository where a convention failing quietly is unrecoverable.
--
-- The danger is specific. `create or replace function auth.uid()` below would
-- replace Supabase's real identity function, which reads a verified JWT, with
-- one that trusts an unsigned session variable any connected role can set. The
-- test fixture drops and recreates `public`; `auth` is a different schema and
-- survives that drop, so the replacement persists. Every RLS test would then
-- pass against the shim rather than against Supabase, and would be green while
-- proving nothing.
--
-- The mechanism is an opt-in, and it fails closed.
--
-- An earlier version of this block listed Supabase markers and refused when it
-- saw one. That is a denylist, so it fails OPEN: if Supabase renames a schema,
-- drops the supabase_admin role, or changes the auth.users columns, the block
-- stops firing and the shim silently replaces auth.uid(). A guard whose
-- correctness depends on a third party not changing anything is not a guard.
--
-- Inverted: this file refuses unless the caller has deliberately said it is on
-- a local database. Nothing in a Supabase project sets `tt.allow_local_shim`,
-- and nothing can set it by accident, so the default outcome is refusal. The
-- marker checks below are kept as a second layer, but the opt-in is what makes
-- the failure mode safe.
do $$
begin
  if coalesce(current_setting('tt.allow_local_shim', true), '') <> 'yes' then
    raise exception using
      errcode = 'insufficient_privilege',
      message = 'refusing to apply 0000_local_auth_shim.sql: tt.allow_local_shim is not set',
      detail  = 'This file replaces auth.uid() with a function that trusts an unsigned session variable. On Supabase that would replace real identity, and dropping the public schema would not undo it because auth is a separate schema, so every later RLS test would pass against the shim and prove nothing.',
      hint    = 'On a bare local Postgres, run: set tt.allow_local_shim = ''yes''; before applying this file. Never set it against Supabase.';
  end if;

  -- Second layer. Even with the opt-in set, refuse if this looks like Supabase,
  -- in case the opt-in is ever set by a script pointed at the wrong database.
  -- The shim's own auth.users is deliberately not a signal here: it exists
  -- after the first local run and would make this refuse on the second.
  if exists (select 1 from pg_roles where rolname = 'supabase_admin')
     or exists (select 1 from pg_namespace
                 where nspname in ('storage', 'graphql', 'realtime', 'vault'))
     or exists (select 1 from information_schema.columns
                 where table_schema = 'auth'
                   and table_name = 'users'
                   and column_name = 'encrypted_password')
  then
    raise exception using
      errcode = 'insufficient_privilege',
      message = 'refusing to apply 0000_local_auth_shim.sql: this is a Supabase database',
      detail  = 'tt.allow_local_shim was set, but Supabase markers are present. The opt-in was pointed at the wrong database.',
      hint    = 'Apply 0001_init.sql and 0002_rls.sql only.';
  end if;
end
$$;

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
