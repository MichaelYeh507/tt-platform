-- 0001_init.sql
-- Full schema for the table tennis broadcast analysis platform.
-- Source of truth is TT-PLATFORM-SPEC.md section 6. Where this file departs from
-- that section the departure is commented in place and recorded in
-- docs/PHASE1-RESULTS.md. Nothing here is undocumented drift.
--
-- Run once against a fresh database, before 0002_rls.sql.

begin;

create extension if not exists pgcrypto;   -- gen_random_uuid
-- sha256() is built in from Postgres 11. No extension needed for the digest.

-- ============ identity and org ============
-- auth.users is Supabase-managed.

create table profiles (
  id            uuid primary key references auth.users(id) on delete cascade,
  display_name  text not null,
  role          text not null default 'analyst'
                check (role in ('analyst','coach','admin')),
  created_at    timestamptz not null default now()
);

-- ============ subjects ============
create table players (
  id            uuid primary key default gen_random_uuid(),
  full_name     text not null,
  handedness    text check (handedness in ('right','left','unknown'))
                default 'unknown',
  ittf_id       text,
  created_by    uuid references profiles(id),
  created_at    timestamptz not null default now()
);

create table matches (
  id            uuid primary key default gen_random_uuid(),
  title         text not null,
  event_name    text,
  played_on     date,
  player_near   uuid references players(id),
  player_far    uuid references players(id),
  created_by    uuid references profiles(id),
  created_at    timestamptz not null default now()
);

-- ============ source media ============
-- Video bytes are NEVER stored in git. Source rows carry provenance only.
create table videos (
  id              uuid primary key default gen_random_uuid(),
  match_id        uuid references matches(id) on delete set null,
  source_kind     text not null
                  check (source_kind in ('tthq','user_upload','youtube')),
  source_ref      text not null,          -- video_list.txt key, URL, or storage path
  fps             numeric,
  width           int,
  height          int,
  duration_s      numeric,
  in_tthq_split   text check (in_tthq_split in ('train','holdout','none')),

  -- Added in Phase 1. Every other subject table records who created it, and RLS
  -- on the pipeline tables has to reach an owner from a video row.
  created_by      uuid references profiles(id),

  -- Added in Phase 1, written by fetch.py. Provenance sufficient to rebuild the
  -- bytes from an empty directory, and to detect that a rebuild produced
  -- something different from what was measured.
  manifest_key    text,                   -- key into corpus_manifest.json
  source_url      text,
  fetch_params    jsonb not null default '{}',
  frame_count     int,
  content_sha256  text,                   -- of the fetched file, when known

  created_at      timestamptz not null default now()
);
-- A given source appears once per kind. fetch.py relies on this to be idempotent.
create unique index videos_source_kind_ref_key on videos (source_kind, source_ref);

comment on column videos.in_tthq_split is
  'Contamination guard, at video grain, which is the only grain it is correct at. '
  'A video whose footage TTHQ trained on is train and is excluded from evaluation. '
  'A video held out of training entirely is holdout. It is NOT a statement about '
  'val versus test: TTHQ divides the annotated frames of videos 01, 03 and 10 '
  'between val and test with a seeded shuffle, so a single video contains both. '
  'Frame level membership lives in frame_sets, never here.';
comment on column videos.content_sha256 is
  'Hash of the fetched media file. Video hosting is not reproducible byte for byte '
  'and a re-encode will change this, so a mismatch is a signal to re-verify, not a '
  'hard failure. The frame_sets digest is what pins an evaluation.';

-- ============ frame sets: which frames a number was computed over ============
-- Phase 1 addition. This is the fix for the split grain problem recorded in
-- spec section 6 and raised again in REPRO-RESULTS.md item 5.
--
-- Why membership rows and not frame ranges. The TTHQ test split is 743 frames
-- built by a RandomState(0) shuffle over annotated frames, then taking the second
-- half. Measured, those 743 frames form 410 maximal contiguous runs of mean
-- length 1.81, and 761 of the 1484 adjacent annotated frame pairs flip between
-- test and val. A range encoding would need one range per 1.8 frames and would
-- still be unable to say which of two adjacent frames is test and which is val.
-- The shuffle is the point: it has no range structure to compress.
create table frame_sets (
  id            uuid primary key default gen_random_uuid(),
  name          text not null unique,
  purpose       text not null
                check (purpose in ('evaluation','labeling','reproduction')),

  -- Where the ground truth for these frames comes from, in words. An eval_run
  -- names its frames here and its labels through label_set_id or through this.
  ground_truth  text not null,

  -- The deterministic procedure that produced this membership, so a reader can
  -- regenerate it rather than trust it. For the TTHQ test split this records the
  -- loader, the seed, the held out video ids and use_invisible.
  recipe        jsonb not null default '{}',

  frame_count   int,                      -- set by freeze_frame_set, not by hand
  digest        text,                     -- set by freeze_frame_set, not by hand
  frozen_at     timestamptz,
  created_by    uuid references profiles(id),
  created_at    timestamptz not null default now(),

  -- Frozen means all three are known. Unfrozen means none of them are trusted.
  constraint frozen_sets_are_complete
    check (frozen_at is null or (frame_count is not null and digest is not null))
);
comment on table frame_sets is
  'The exact set of frames a number was computed over. An eval_runs row points '
  'here, so "which frames" is answerable permanently and without re-running the '
  'code that chose them. Freezing computes the digest; membership is immutable '
  'afterwards.';
comment on column frame_sets.digest is
  'sha256 over the frozen membership, one "source_ref:frame_idx" line per frame, '
  'sorted by source_ref then frame_idx under C collation. Computed from video '
  'source_ref rather than video id so the same set has the same digest in any '
  'database. This is what makes drift detectable rather than merely forbidden.';

create table frame_set_members (
  frame_set_id  uuid not null references frame_sets(id) on delete cascade,
  -- restrict, not cascade: a video named by a frozen evaluation set cannot be
  -- deleted out from under the number it produced.
  video_id      uuid not null references videos(id) on delete restrict,
  frame_idx     int not null check (frame_idx >= 0),
  primary key (frame_set_id, video_id, frame_idx)
);
create index frame_set_members_video_idx on frame_set_members (video_id, frame_idx);

-- Canonical digest of a set's current membership. Must agree byte for byte with
-- src/eval/frame_set.py digest_of.
create or replace function frame_set_digest(p_frame_set_id uuid)
returns text
language sql
stable
as $$
  select encode(
    sha256(
      convert_to(
        coalesce(
          string_agg(v.source_ref || ':' || m.frame_idx::text, E'\n'
                     order by v.source_ref collate "C", m.frame_idx),
          ''
        ) || E'\n',
        'utf8'
      )
    ),
    'hex'
  )
  from frame_set_members m
  join videos v on v.id = m.video_id
  where m.frame_set_id = p_frame_set_id;
$$;

create or replace function freeze_frame_set(p_frame_set_id uuid)
returns frame_sets
language plpgsql
as $$
declare
  v_frame_set    frame_sets;
  v_member_count int;
begin
  select count(*) into v_member_count
    from frame_set_members where frame_set_id = p_frame_set_id;
  if v_member_count = 0 then
    raise exception 'frame set % has no members, so it names nothing', p_frame_set_id;
  end if;

  update frame_sets
     set frame_count = v_member_count,
         digest      = frame_set_digest(p_frame_set_id),
         frozen_at   = now()
   where id = p_frame_set_id
     and frozen_at is null
  returning * into v_frame_set;

  if v_frame_set.id is null then
    raise exception 'frame set % is already frozen or does not exist', p_frame_set_id;
  end if;
  return v_frame_set;
end;
$$;

-- Membership cannot change after freeze. Without this the digest is a note, not
-- a guarantee.
create or replace function frame_set_members_are_immutable_after_freeze()
returns trigger
language plpgsql
as $$
declare
  -- v_ prefix on every declared variable, in this function and every other
  -- trigger here. An unprefixed name resolves ambiguously the moment the table
  -- being queried gains a column that matches it, and PL/pgSQL reports that as
  -- a runtime error rather than anything the parser can catch. This function
  -- was correct only because frame_sets happens to have no column called
  -- `target`; its twin over label_sets was not, because label_sets does.
  v_frame_set_id uuid;
begin
  -- OLD is unassigned during INSERT and NEW during DELETE, and reading a field
  -- of either one raises rather than returning null. Branch on TG_OP.
  if tg_op = 'DELETE' then
    v_frame_set_id := old.frame_set_id;
  else
    v_frame_set_id := new.frame_set_id;
  end if;

  if exists (select 1 from frame_sets
              where id = v_frame_set_id and frozen_at is not null) then
    raise exception 'frame set % is frozen; its membership cannot change',
      v_frame_set_id;
  end if;

  if tg_op = 'DELETE' then
    return old;
  end if;
  return new;
end;
$$;

create trigger frame_set_members_frozen
before insert or update or delete on frame_set_members
for each row execute function frame_set_members_are_immutable_after_freeze();

create or replace function frame_sets_are_immutable_after_freeze()
returns trigger
language plpgsql
as $$
begin
  if old.frozen_at is not null then
    if new.frozen_at is distinct from old.frozen_at
       or new.digest is distinct from old.digest
       or new.frame_count is distinct from old.frame_count
       or new.recipe is distinct from old.recipe
       or new.name is distinct from old.name then
      raise exception 'frame set % is frozen; identity and membership are fixed', old.id;
    end if;
  end if;
  return new;
end;
$$;

create trigger frame_sets_frozen
before update on frame_sets
for each row execute function frame_sets_are_immutable_after_freeze();

-- ============ processing ============
create table jobs (
  id            uuid primary key default gen_random_uuid(),
  video_id      uuid not null references videos(id) on delete cascade,
  kind          text not null
                check (kind in ('detect','uplift','rally','bounce','pose','stroke')),
  status        text not null default 'queued'
                check (status in ('queued','running','succeeded','failed')),
  model_name    text,                     -- e.g. segformerpp_b2
  model_version text,
  config        jsonb not null default '{}',
  hardware      text,                     -- free-text machine label
  -- The database's region, stamped from the environment. A condition of any
  -- latency claim in exactly the way `hardware` is: wall_clock_s includes every
  -- round trip the handler made, so a job run against a database on the far
  -- side of the country is partly measuring geography. Measured here at 76.6 ms
  -- median round trip to us-west-2 against 15.2 ms to us-east-1, which is the
  -- reason both projects were moved. Without this column that difference is
  -- invisible in the row and unsubtractable afterwards.
  db_region     text,
  started_at    timestamptz,
  finished_at   timestamptz,
  wall_clock_s  numeric,
  -- Inference only, excluding video decode, database round trips and setup.
  -- wall_clock_s answers "how long did the job take"; this answers "how much of
  -- that was the model", which is the only one of the two that is comparable
  -- across machines and regions. Phase 2 needs the split to tell a slow model
  -- from a slow pipeline.
  compute_s     numeric check (compute_s is null or compute_s >= 0),
  peak_mem_mb   numeric,
  -- Added in Phase 1. Peak GPU allocation and peak host RSS are different
  -- quantities and a column holding whichever one was available is not a
  -- measurement. This says which was recorded.
  peak_mem_source text check (peak_mem_source in ('cuda_allocated','host_rss')),
  error         text,

  -- Added in Phase 1 for the claim loop. A crashed worker cannot release its own
  -- claim, so the claim has to expire on its own.
  claimed_by    text,                     -- worker identity, host plus pid
  claimed_at    timestamptz,
  heartbeat_at  timestamptz,
  lease_s       int not null default 120 check (lease_s > 0),
  attempts      int not null default 0 check (attempts >= 0),
  max_attempts  int not null default 3 check (max_attempts >= 1),
  created_at    timestamptz not null default now()
);
create index on jobs (video_id, kind, status);
-- The claim loop's index: oldest queued job first.
create index jobs_queue_idx on jobs (status, created_at) where status = 'queued';
-- The reaper's index.
create index jobs_running_heartbeat_idx on jobs (heartbeat_at) where status = 'running';

comment on table jobs is
  'Every inference run is a row. wall_clock_s and hardware are the deployment-cost number.';
comment on column jobs.lease_s is
  'How long a claim survives without a heartbeat. A worker that dies stops '
  'heartbeating, and requeue_expired_jobs returns its job to the queue. Nothing '
  'else can release a claim, because a crashed process cannot run cleanup.';

-- Valid transitions only. Mirrors src/worker/state.py TRANSITIONS exactly; the
-- test asserts the two agree rather than trusting the comment.
create or replace function jobs_valid_transition()
returns trigger
language plpgsql
as $$
begin
  if new.status = old.status then
    return new;
  end if;

  if not (
       (old.status = 'queued'    and new.status = 'running')
    or (old.status = 'running'   and new.status in ('succeeded','failed','queued'))
    or (old.status = 'failed'    and new.status = 'queued')
  ) then
    raise exception 'illegal job transition % -> % on job %',
      old.status, new.status, old.id;
  end if;

  -- succeeded is terminal. The two branches above already exclude it as a
  -- source, and this states why rather than leaving it to be inferred.
  if old.status = 'succeeded' then
    raise exception 'job % succeeded; its result is final', old.id;
  end if;

  return new;
end;
$$;

create trigger jobs_transition
before update on jobs
for each row execute function jobs_valid_transition();

-- Claim one job. FOR UPDATE SKIP LOCKED is what lets several workers share a
-- queue without a broker.
create or replace function claim_job(p_worker text, p_kinds text[] default null)
returns jobs
language plpgsql
as $$
declare
  v_job jobs;
begin
  with candidate as (
    select id
      from jobs
     where status = 'queued'
       and (p_kinds is null or kind = any(p_kinds))
     order by created_at
     for update skip locked
     limit 1
  )
  update jobs j
     set status       = 'running',
         claimed_by   = p_worker,
         claimed_at   = now(),
         heartbeat_at = now(),
         started_at   = coalesce(j.started_at, now()),
         attempts     = j.attempts + 1
    from candidate c
   where j.id = c.id
  returning j.* into v_job;

  return v_job;
end;
$$;

-- Return jobs whose worker stopped heartbeating to the queue, or fail them once
-- they are out of attempts.
create or replace function requeue_expired_jobs()
returns setof uuid
language sql
as $$
  with expired as (
    select id, attempts, max_attempts
      from jobs
     where status = 'running'
       and heartbeat_at < now() - make_interval(secs => lease_s)
     for update skip locked
  ),
  requeued as (
    update jobs j
       set status       = case when e.attempts >= e.max_attempts then 'failed' else 'queued' end,
           claimed_by   = null,
           claimed_at   = null,
           heartbeat_at = null,
           error        = case when e.attempts >= e.max_attempts
                               then 'lease expired, out of attempts'
                               else j.error end,
           finished_at  = case when e.attempts >= e.max_attempts then now() else j.finished_at end
      from expired e
     where j.id = e.id
    returning j.id
  )
  select id from requeued;
$$;

-- ============ pipeline output ============
create table detections (
  id            bigserial primary key,
  job_id        uuid not null references jobs(id) on delete cascade,
  frame_idx     int not null,
  x_px          numeric,
  y_px          numeric,
  confidence    numeric,
  visible       boolean not null default true
);
create index on detections (job_id, frame_idx);

create table calibrations (
  id            uuid primary key default gen_random_uuid(),
  job_id        uuid not null references jobs(id) on delete cascade,
  frame_idx     int not null,
  keypoints     jsonb not null,           -- 13 table keypoints
  homography    jsonb not null            -- 3x3, px -> table metres
);

create table rallies (
  id            uuid primary key default gen_random_uuid(),
  video_id      uuid not null references videos(id) on delete cascade,
  job_id        uuid references jobs(id) on delete set null,
  start_frame   int not null,
  end_frame     int not null,
  shot_count    int,
  source        text not null default 'model'
                check (source in ('model','human')),
  check (end_frame > start_frame)
);
create index on rallies (video_id, start_frame);

create table bounces (
  id            uuid primary key default gen_random_uuid(),
  rally_id      uuid references rallies(id) on delete cascade,
  job_id        uuid references jobs(id) on delete set null,
  frame_idx     int not null,
  x_m           numeric,                  -- table coords, metres from near-left corner
  y_m           numeric,
  side          text check (side in ('near','far')),
  confidence    numeric,
  source        text not null default 'model'
                check (source in ('model','human'))
);
create index on bounces (rally_id);

create table trajectories (
  id            uuid primary key default gen_random_uuid(),
  rally_id      uuid not null references rallies(id) on delete cascade,
  job_id        uuid references jobs(id) on delete set null,
  points        jsonb not null,           -- [{t, x, y, z}]
  spin          jsonb
);

create table strokes (
  id            uuid primary key default gen_random_uuid(),
  rally_id      uuid not null references rallies(id) on delete cascade,
  job_id        uuid references jobs(id) on delete set null,
  player_id     uuid references players(id),
  frame_idx     int not null,
  side          text check (side in ('forehand','backhand','unknown')),
  confidence    numeric,
  source        text not null default 'model'
                check (source in ('model','human'))
);

-- ============ measurement (the differentiator) ============
create table label_sets (
  id            uuid primary key default gen_random_uuid(),
  name          text not null,
  target        text not null
                check (target in ('rally_boundary','bounce','stroke_side','ball_position')),
  protocol_note text not null,
  frozen_at     timestamptz,              -- null until labeling is closed
  -- Added in Phase 1. TTHQ ball annotations are ground truth we did not produce,
  -- and a label set that says so cannot be mistaken for our own labeling work.
  origin        text not null default 'internal'
                check (origin in ('internal','external')),
  source_ref    text,                     -- citation or URL when origin = external
  created_by    uuid references profiles(id),
  created_at    timestamptz not null default now(),
  constraint external_label_sets_cite_their_source
    check (origin = 'internal' or source_ref is not null)
);
comment on column label_sets.frozen_at is
  'Labels are appended before model output is viewed. Freezing prevents post-hoc edits.';

create table labels (
  id            uuid primary key default gen_random_uuid(),
  label_set_id  uuid not null references label_sets(id) on delete cascade,
  video_id      uuid not null references videos(id) on delete cascade,
  frame_idx     int,
  payload       jsonb not null,           -- shape depends on label_set.target
  labeled_by    uuid references profiles(id),
  labeled_at    timestamptz not null default now(),
  ambiguous     boolean not null default false,
  note          text
);
create index on labels (label_set_id, video_id, frame_idx);
comment on column labels.ambiguous is
  'Ambiguous cases are logged, never silently resolved. Spec bugs contaminate accuracy.';

-- Append only, and only while the set is open. Test priority 7.
create or replace function labels_are_immutable_after_freeze()
returns trigger
language plpgsql
as $$
declare
  -- Named v_label_set_id, not `target`. `label_sets.target` is a column, so the
  -- unprefixed name made the exists() below raise AmbiguousColumn on every
  -- label write, frozen or not. The effect was that no label could be inserted
  -- at all and the trigger looked like it was refusing correctly.
  v_label_set_id uuid;
begin
  -- Same OLD/NEW hazard as the frame set trigger above.
  if tg_op = 'DELETE' then
    v_label_set_id := old.label_set_id;
  else
    v_label_set_id := new.label_set_id;
  end if;

  if exists (select 1 from label_sets
              where id = v_label_set_id and frozen_at is not null) then
    raise exception 'label set % is frozen; labels cannot be added or changed',
      v_label_set_id;
  end if;

  if tg_op = 'DELETE' then
    return old;
  end if;
  return new;
end;
$$;

create trigger labels_frozen
before insert or update or delete on labels
for each row execute function labels_are_immutable_after_freeze();

create table eval_runs (
  id            uuid primary key default gen_random_uuid(),
  -- Nullable as of Phase 1, where it was not null in spec section 6. A
  -- reproduction row scores frames against ground truth published with the
  -- dataset, and there is no internal label set to point at. The invariant that
  -- replaces it is frame_set_id below: every row still names exactly what it was
  -- computed over. See PHASE1-RESULTS.md.
  label_set_id  uuid references label_sets(id),

  -- Which frames this number was computed over. Not null, and enforced frozen by
  -- trigger. This is the answer to the split grain problem.
  frame_set_id  uuid not null references frame_sets(id),

  job_id        uuid references jobs(id),
  metric        text not null,            -- recall, precision, accuracy, median_offset_frames
  stratum       text,                     -- null = pooled
  numerator     int,
  denominator   int not null,             -- what point_est was actually divided by
  eligible_n    int,                      -- fixed set size, before any model-side filter
  point_est     numeric,
  ci_low        numeric,
  ci_high       numeric,
  ci_method     text not null default 'wilson',
  published_ref numeric,                  -- paper's reported value, where one exists
  run_at        timestamptz not null default now(),
  config        jsonb not null default '{}',

  -- The divisor can never exceed the set it was drawn from.
  constraint denominator_within_eligible
    check (eligible_n is null or denominator <= eligible_n),

  -- A metric whose denominator the model itself chooses is uninterpretable
  -- without the set size it chose from. PCK is one; there will be others.
  constraint model_gated_metrics_need_eligible_n
    check (metric not like 'pck%' or eligible_n is not null)
);
create index on eval_runs (frame_set_id);

comment on table eval_runs is
  'Every number the UI can display lives here. No denominator, no row. No row, no claim.';
comment on column eval_runs.frame_set_id is
  'The exact frames scored. A frozen, digested set, so the question "which frames '
  'was this computed over" has a permanent answer that does not depend on rerunning '
  'the split reconstruction code.';
comment on column eval_runs.denominator is
  'The divisor that produced point_est and the Wilson interval. For a model-gated '
  'metric this is smaller than eligible_n and MOVES WITH THE MODEL.';
comment on column eval_runs.eligible_n is
  'Items in the fixed evaluation set before the model got a say: split size, label '
  'count, frames scored. Null only for metrics with no model-side filter, where it '
  'equals denominator by definition. When it differs from denominator, the rate is '
  'NOT comparable across model variants: a variant that suppresses low-confidence '
  'detections scores higher while detecting less. Measured case in REPRO-RESULTS.md, '
  'where upstream PCK divides by predictions the model flagged visible.';

-- A number cannot be written against a set that could still change, and it
-- cannot claim to have scored more items than the set contains.
-- security definer, because this check must not depend on whether the calling
-- role can see the frame set. Without it the lookup below is filtered by RLS:
-- an anon session, which has no select policy on frame_sets, found nothing and
-- was told a frozen set "is not frozen". The guard was reporting the caller's
-- visibility rather than the set's state. The four ownership helpers in
-- 0002_rls.sql are definer for the same reason.
--
-- search_path is pinned because a definer function that resolves names through
-- the caller's search_path is an escalation: the caller chooses which
-- `frame_sets` this reads. pg_catalog first, then public, and nothing else.
create or replace function eval_runs_need_a_frozen_frame_set()
returns trigger
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
  v_frame_set frame_sets;
begin
  select * into v_frame_set from frame_sets where id = new.frame_set_id;

  -- One message for "does not exist" and for "exists but is not frozen".
  -- Distinguishing them would make a definer trigger an existence oracle:
  -- a caller who cannot select frame_sets could otherwise probe for ids by
  -- reading which error came back. Neither case may write a number, so the
  -- caller does not need to be told which one it hit.
  if v_frame_set.id is null or v_frame_set.frozen_at is null then
    raise exception
      'frame set % is not available as a frozen set; a number cannot name a set that is missing or can still change',
      new.frame_set_id;
  end if;

  if coalesce(new.eligible_n, new.denominator) > v_frame_set.frame_count then
    raise exception
      'eligible_n % exceeds the % frames in frame set %',
      coalesce(new.eligible_n, new.denominator),
      v_frame_set.frame_count,
      new.frame_set_id;
  end if;

  return new;
end;
$$;

create trigger eval_runs_frame_set_frozen
before insert or update on eval_runs
for each row execute function eval_runs_need_a_frozen_frame_set();

-- Contamination guard, in the database rather than only in code. Hard rule 5.
--
-- security definer for a stronger reason than the frozen set check. This one
-- looks for train footage, and RLS or a missing grant makes the lookup return
-- nothing, which this function reads as "clean". It fails OPEN: the guard would
-- pass a contaminated frame set precisely when the caller cannot see the videos
-- that contaminate it. A guard whose failure mode is silent approval is worse
-- than no guard, because the row it lets through carries the guard's authority.
-- search_path pinned for the same reason as above.
create or replace function eval_runs_exclude_train_footage()
returns trigger
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
  v_offending text;
begin
  select string_agg(distinct v.source_ref, ', ')
    into v_offending
    from frame_set_members m
    join videos v on v.id = m.video_id
   where m.frame_set_id = new.frame_set_id
     and v.in_tthq_split = 'train';

  if v_offending is not null then
    raise exception
      'frame set % contains TTHQ train footage (%); evaluation on it is contaminated',
      new.frame_set_id, v_offending;
  end if;
  return new;
end;
$$;

create trigger eval_runs_contamination_guard
before insert or update on eval_runs
for each row execute function eval_runs_exclude_train_footage();

create table claim_gates (
  metric        text primary key,
  min_n         int not null,
  rationale     text not null
);
-- seeded, not inferred after seeing results
insert into claim_gates (metric, min_n, rationale) values
  ('rally_boundary_recall',    100, 'Wilson near +/-9 pts at n=100; below this the interval swamps the estimate'),
  ('rally_boundary_precision', 100, 'Same'),
  ('bounce_placement_rate',    150, 'Placement splits into thirds; per-cell n collapses fast'),
  ('stroke_side_accuracy',     200, 'Two-class with real ambiguity at the boundary'),
  ('ball_detection_rate',      500, 'Frame-level, cheap to accumulate, so the bar is higher');

commit;
