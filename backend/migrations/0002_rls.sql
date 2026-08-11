-- 0002_rls.sql
-- Row level security. Run after 0001_init.sql.
--
-- Two rules decide every policy below.
--
-- 1. A profile reads and writes the rows it created. Pipeline output is reached
--    through the video it was computed from, so ownership flows one way:
--    video.created_by -> jobs -> detections, and video -> rallies -> bounces.
--
-- 2. Evidence is readable by everyone signed in and writable by nobody signed in.
--    eval_runs, claim_gates, frame_sets and frame_set_members have SELECT
--    policies and no write policy at all. The service role bypasses RLS, so the
--    harness writes them and the UI cannot. This is the reason the numbers on the
--    evidence page can be trusted: there is no code path from a browser session
--    to a row in eval_runs.
--
-- Sharing a match with another profile is not implemented, and will not be.
-- Spec section 6 once described it in one clause that no table expressed; that
-- clause is now gone and the narrower behaviour is the decision. A match is
-- visible to its creator and to nobody else. The limitation is stated in spec
-- section 6 rather than left for a reader to discover. An unguessable public
-- link was considered and rejected there: it is an unauthenticated read path to
-- pipeline output wearing a smaller name.

begin;

-- ============ helpers ============
-- security definer so the ownership join is not itself filtered by RLS, which
-- would make these policies recursive and always false.

create or replace function owns_video(p_video_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from videos v
     where v.id = p_video_id and v.created_by = auth.uid()
  );
$$;

create or replace function owns_job(p_job_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from jobs j join videos v on v.id = j.video_id
     where j.id = p_job_id and v.created_by = auth.uid()
  );
$$;

create or replace function owns_rally(p_rally_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from rallies r join videos v on v.id = r.video_id
     where r.id = p_rally_id and v.created_by = auth.uid()
  );
$$;

create or replace function owns_label_set(p_label_set_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from label_sets s
     where s.id = p_label_set_id and s.created_by = auth.uid()
  );
$$;

-- ============ enable ============
alter table profiles          enable row level security;
alter table players           enable row level security;
alter table matches           enable row level security;
alter table videos            enable row level security;
alter table jobs              enable row level security;
alter table detections        enable row level security;
alter table calibrations      enable row level security;
alter table rallies           enable row level security;
alter table bounces           enable row level security;
alter table trajectories      enable row level security;
alter table strokes           enable row level security;
alter table label_sets        enable row level security;
alter table labels            enable row level security;
alter table frame_sets        enable row level security;
alter table frame_set_members enable row level security;
alter table eval_runs         enable row level security;
alter table claim_gates       enable row level security;

-- ============ owned rows ============
create policy "own profile" on profiles
  for all using (auth.uid() = id) with check (auth.uid() = id);

create policy "own players" on players
  for all using (auth.uid() = created_by) with check (auth.uid() = created_by);

create policy "own matches" on matches
  for all using (auth.uid() = created_by) with check (auth.uid() = created_by);

create policy "own videos" on videos
  for all using (auth.uid() = created_by) with check (auth.uid() = created_by);

create policy "own jobs" on jobs
  for all using (owns_video(video_id)) with check (owns_video(video_id));

create policy "own detections" on detections
  for all using (owns_job(job_id)) with check (owns_job(job_id));

create policy "own calibrations" on calibrations
  for all using (owns_job(job_id)) with check (owns_job(job_id));

create policy "own rallies" on rallies
  for all using (owns_video(video_id)) with check (owns_video(video_id));

create policy "own bounces" on bounces
  for all using (owns_rally(rally_id)) with check (owns_rally(rally_id));

create policy "own trajectories" on trajectories
  for all using (owns_rally(rally_id)) with check (owns_rally(rally_id));

create policy "own strokes" on strokes
  for all using (owns_rally(rally_id)) with check (owns_rally(rally_id));

create policy "own label sets" on label_sets
  for all using (auth.uid() = created_by) with check (auth.uid() = created_by);

create policy "own labels" on labels
  for all using (owns_label_set(label_set_id)) with check (owns_label_set(label_set_id));

-- ============ evidence: read only, to everyone signed in ============
-- No insert, update or delete policy on any table in this block. With RLS
-- enabled and no permissive policy for a command, that command is denied. The
-- harness runs as the service role, which bypasses RLS.

create policy "eval readable" on eval_runs
  for select using (auth.role() = 'authenticated');

create policy "gates readable" on claim_gates
  for select using (auth.role() = 'authenticated');

create policy "frame sets readable" on frame_sets
  for select using (auth.role() = 'authenticated');

create policy "frame set members readable" on frame_set_members
  for select using (auth.role() = 'authenticated');

-- The other half of the same guarantee, deliberately here rather than in the
-- grants block below.
--
-- `service_role` has BYPASSRLS, and bypassing RLS exempts it from policies, not
-- from privilege checks. Those are two separate gates and the role was passing
-- the first while failing the second: Supabase provisions its table grants at
-- project creation, the test fixture drops the public schema, and everything
-- created afterwards by 0001 belongs to the migration owner with no grant to
-- service_role at all. The harness could not write eval_runs.
--
-- This grant is load bearing for the claim these four tables exist to make.
-- Without it the pair "nothing holding a browser session can write a number,
-- and the harness can" is only half true, and the half that fails is the half
-- that makes the evidence page possible. It sits next to the policies because
-- reading the policies alone tells you the wrong thing.
grant select, insert, update, delete on eval_runs, claim_gates, frame_sets,
  frame_set_members to service_role;

-- ============ grants ============
-- Supabase grants these to anon and authenticated by default. They are restated
-- here so the same migration produces the same security on a plain Postgres, and
-- so the RLS tests test RLS: with no grant, a denied write proves only that the
-- grant was missing. Giving both roles full table privileges means the policies
-- above are the only thing between a browser session and a row.

grant usage on schema public to anon, authenticated, service_role;
grant select, insert, update, delete on all tables in schema public
  to anon, authenticated;
grant usage, select on all sequences in schema public
  to anon, authenticated;

-- eval_runs and claim_gates are still unwritable by both: RLS is enabled, and a
-- command with no permissive policy is denied regardless of the grant.

commit;
