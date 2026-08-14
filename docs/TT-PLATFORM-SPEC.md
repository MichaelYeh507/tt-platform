# Project Spec: Table Tennis Broadcast Analysis Platform

Status: in progress. Phases 0, 0.5, 1 and 2a closed as of 2026-08-12. Phase 3,
the labeling tool, is next; 2b follows it.
See `PROJECT-STATE.md` for current state; this document is intent.
Owner: Michael Yeh
Created: 2026-08-10
Supersedes: `TT-IMPROVEMENT-APP-SPEC.md`, `TT-REPRODUCTION-SPEC.md`.
Proposed: also supersedes the "Automated Table Tennis Line Judge" resume block.
Standard: `ENGINEERING-STANDARDS.md`. Part 2 is the bar. Part 3 is the gate.

---

## 1. What this is

A coach and analyst facing platform for table tennis broadcast footage. Video
goes in, and ball trajectories, 3D reconstruction, rally structure, bounce
placement, stroke classification, and player comparison come out.

Two things make it not a clone of what already exists:

1. **Every claim carries a denominator.** Measurement is in the schema, not in a
   notebook. Claims below their sample-size threshold do not render as findings.
2. **The labeling tool is a product surface, not a script.** Ground truth is
   generated inside the app, versioned, and fed back as first-class input.

Both are lifted directly from the Knollwood review-app pattern: make the human
step fast and labeling stops being the bottleneck.

---

## 2. Scale decision, 2026-08-10

**Evidence.** ProVision is ~43,000 lines (21,369 Python, 21,012 TS/TSX, 698 SQL)
across 191 files, produced by 4 contributors inside a single ~17-hour window
(shallow clone; visible history only). That is ~630 lines per person-hour, which
is generated code, not typed code.

**Implication, both directions.** Scale at this magnitude is achievable solo with
current tooling, so a thin four-feature surface is an unforced loss and reads as
a toy next to a full dashboard. But scale is also not a moat, because it is cheap
for everyone. The non-generatable work is labels, measurements, and assertions.

**Decision.** Build the full surface. Protect the non-generatable phases. The
feature surface stops the project reading as a toy; the measurement layer is what
makes it worth reading.

---

## 3. What changed across specs

| Claim | Status | Why |
|---|---|---|
| Models trained on professional broadcast | **False** | TTHQ spans professional, semi-professional, and amateur, sourced from YouTube |
| Amateur-footage degradation as headline | **Cut** | Requires self-filmed phone footage. Not committed to |
| WTT as evaluation corpus | **Cut** | Absorbed from ProVision's setup unexamined. TTHQ is YouTube-sourced; WTT clips risk landing in TTHQ's **test** split. See the correction below |
| Player-facing framing | **Cut** | No user in a broadcast-only corpus |
| Four-feature minimal surface | **Reversed 2026-08-10** | See §2 |
| Ground truth before features | **Reversed 2026-08-10** | Owner's call. Mitigated by making labeling a product surface rather than a chore (§8) |

**Correction, 2026-08-10, from the Phase 0.5 split recovery.** The row above
originally said WTT footage risks landing in TTHQ's *train* split. The risk runs
the other way and is worse. The held out videos are `[1, 3, 10]`, which are
entries 01, 03 and 10 of `video_list.txt`, and all three are WTT or ITTF
broadcasts:

| Split video | Source |
|---|---|
| 01 | FAN Zhendong / WANG Chuqin vs BOLL / FRANZISKA, ITTF Worlds 2021 |
| 03 | Pistej/Kukulkova vs Coton/Lutz, WTT Feeder Havirov 2025 |
| 10 | Chen Xingtong vs Annett Kaufmann, ITTF Worlds 2025 |

So arbitrary WTT footage risks overlapping the **evaluation** set, not the
training set, and an overlap there inflates a published comparison rather than
merely reusing training data. Cutting WTT as an evaluation corpus remains
correct, and the guard is now enforceable because the three video ids are known.

---

## 4. Prior art, audited

### Upstream models

- **UpliftingTableTennis** (Kienzle, Ludwig, Lorenz, Satoh, Lienhart. WACV 2026).
  SegFormer++ ball and table keypoint detectors trained on TTHQ; 2D-to-3D
  uplifting transformer trained purely on synthetic data, zero-shot on real
  video, with rotary positional embedding on frame timestamps for variable frame
  rate and missing detections. torch.hub. Variants `segformerpp_b0`,
  `segformerpp_b2`, `wasb`, `vitpose`.
- **TTHQ.** 1920x1080. `video_list.txt` lists **20** source videos, 14 match
  videos plus 6 highlight compilations. The **annotated** dataset is 19 of those.
  Entry 206 has no annotation files and appears in neither `video_names` nor
  `additional_video_names` in `extract_tthq_data.py`, so it is listed but never
  used. Both counts are correct and they describe different things: 20 is the
  source list, 19 is the dataset.
  Measured from `tthq_annotation.zip` on 2026-08-10: 9,783 annotated ball rows,
  of which 9,092 are flagged visible and 691 occluded. The commonly quoted 9,092
  is the visible-only count. Calibration reconstructible from 13 table keypoints
  plus known metric dimensions.

  **Source composition, read from `video_list.txt`.** Entries 01 to 04 are WTT
  and ITTF World events, 05 and 06 come from the French federation, 07 and 08
  from the Bundesliga, 09 from the Rio 2016 Olympics, 10 from ITTF Worlds 2025,
  and 11 from the Rocket Masters Cup. Entries 101 to 103 sit under a heading
  reading "Only to train the Detection Models", and 103 is Chinese amateur street
  footage. This confirms §3: TTHQ contains amateur footage, and TTHQ is partly
  WTT-sourced. The distinction that survives is curated, annotated, and split,
  versus arbitrary clips. It is not a distinction of source.
- **TrackNet** (yastrebksv). Comparison detector.

**Use SegFormer++** as primary. It is what the paper trained and reports, which
is what makes reproduction meaningful. WASB is the comparison arm. ViTPose is
excluded (mmcv).

### ProVision, read from source

Recorded because differentiation claims should rest on the codebase, not the
README.

| README claim | Present in code |
|---|---|
| SegFormer++ | zero references |
| WASB | zero references |
| ViTPose | zero references |
| Shot quality scores | zero references |
| Player similarity modeling | zero references |
| Longitudinal trend analysis | zero references |
| Technique efficiency | zero references |
| Head-to-head advice | one frontend string |
| Matchup recommendations | `matchup` is tournament bracket seed data |

What actually runs: TrackNet with a **tennis** checkpoint (`tracknet_tennis.pt`)
applied to table tennis; pose via MoveNet Lightning, MediaPipe, and YOLOv11-pose;
MiDaS monocular depth labeled as "SAM3D"; hand-written forehand/backhand
heuristics on pose keypoints with a nose-visibility check to correct left/right
swap when a player faces away. UpliftingTableTennis appears once, as a remote
path SSH'd into on a RunPod A100 and invoked as a subprocess.

One test file, `test_sam2.py`, which is a benchmark with zero assertions. Zero
accuracy numbers anywhere. They do ship `.env.example` for both services plus
`DEPLOYMENT_GUIDE.md` and `RUNPOD_SETUP.md`, so "how to run it" is **not** a
differentiator against this comparison.

**Verify before claiming.** Confirm `tracknet_tennis.pt` is genuinely
tennis-trained weights and not a misleading filename before the domain-mismatch
contrast appears in any README or interview answer.

---

## 5. Corpus and data handling

**Evaluation corpus: the TTHQ test split.** Published baselines, shipped
annotations, no contamination question.

**Never commit video, frames, or weights.** Commit `video_list.txt` references,
timestamps, frame ranges, extraction parameters, and `fetch.py` that rebuilds the
corpus from an empty directory.

`.gitignore` covers video, frames, weights, `.env`, eval output, and `__pycache__`.
`.env.example` committed for both services. Secrets never in the tree.

---

## 6. Domain model

Postgres via Supabase. The measurement tables are the point; they are not an
afterthought bolted onto an analytics schema.

**As of Phase 1 the authoritative copy is `backend/migrations/`.** `0001_init.sql`
is this section plus the frame set tables below; `0002_rls.sql` is the row level
security. The DDL here is kept in step with them and `backend/tests/test_migrations.py`
pins the parts that must not drift, but a disagreement is resolved in favour of
the migration, because that is what actually runs.

```sql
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
  created_by      uuid references profiles(id),
  -- provenance, written by fetch.py from the committed corpus manifest
  manifest_key    text,
  source_url      text,
  fetch_params    jsonb not null default '{}',
  frame_count     int,
  content_sha256  text,
  created_at      timestamptz not null default now()
);
create unique index videos_source_kind_ref_key on videos (source_kind, source_ref);
comment on column videos.in_tthq_split is
  'Contamination guard, at video grain, which is the only grain it is correct at. '
  'Footage TTHQ trained on is train and is excluded from evaluation. Footage held '
  'out of training entirely is holdout. It is NOT a statement about val versus '
  'test. Frame level membership lives in frame_sets.';

-- ============ frame sets ============
-- Which frames a number was computed over. See the note below this DDL.
create table frame_sets (
  id            uuid primary key default gen_random_uuid(),
  name          text not null unique,
  purpose       text not null
                check (purpose in ('evaluation','labeling','reproduction')),
  ground_truth  text not null,            -- where the labels for these frames come from
  recipe        jsonb not null default '{}',  -- the procedure that produced membership
  frame_count   int,                      -- set by freeze_frame_set, not by hand
  digest        text,                     -- set by freeze_frame_set, not by hand
  frozen_at     timestamptz,
  created_by    uuid references profiles(id),
  created_at    timestamptz not null default now(),
  constraint frozen_sets_are_complete
    check (frozen_at is null or (frame_count is not null and digest is not null))
);

create table frame_set_members (
  frame_set_id  uuid not null references frame_sets(id) on delete cascade,
  video_id      uuid not null references videos(id) on delete restrict,
  frame_idx     int not null check (frame_idx >= 0),
  primary key (frame_set_id, video_id, frame_idx)
);
comment on column frame_sets.digest is
  'sha256 over the frozen membership, one "source_ref:frame_idx" line per frame, '
  'sorted. Computed from source_ref rather than from a database uuid so the same '
  'set has the same digest in any database. Drift becomes detectable, not merely '
  'forbidden. freeze_frame_set computes it; triggers make membership immutable '
  'afterwards.';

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
  started_at    timestamptz,
  finished_at   timestamptz,
  wall_clock_s  numeric,
  peak_mem_mb   numeric,
  peak_mem_source text check (peak_mem_source in ('cuda_allocated','host_rss')),
  error         text,
  -- claim and lease. A crashed worker runs no cleanup, so it cannot release its
  -- own claim; the claim expires instead.
  claimed_by    text,                     -- host and pid
  claimed_at    timestamptz,
  heartbeat_at  timestamptz,
  lease_s       int not null default 120 check (lease_s > 0),
  attempts      int not null default 0 check (attempts >= 0),
  max_attempts  int not null default 3 check (max_attempts >= 1),
  created_at    timestamptz not null default now()
);
create index on jobs (video_id, kind, status);
create index jobs_queue_idx on jobs (status, created_at) where status = 'queued';
create index jobs_running_heartbeat_idx on jobs (heartbeat_at) where status = 'running';
comment on table jobs is
  'Every inference run is a row. wall_clock_s and hardware are the deployment-cost number.';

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
  -- Ground truth we did not produce, TTHQ's ball annotations for example, is
  -- external and must cite its source. A label set that cannot be told apart
  -- from our own labeling work misrepresents what was measured.
  origin        text not null default 'internal'
                check (origin in ('internal','external')),
  source_ref    text,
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

create table eval_runs (
  id            uuid primary key default gen_random_uuid(),
  -- Nullable as of Phase 1. A reproduction row scores frames against ground
  -- truth published with the dataset, so there is no internal label set to name.
  -- frame_set_id is the invariant that replaces it.
  label_set_id  uuid references label_sets(id),
  -- Which frames, exactly. Not null, and a trigger refuses a set that is not
  -- frozen: a number cannot name a set that can still change.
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
comment on table eval_runs is
  'Every number the UI can display lives here. No denominator, no row. No row, no claim.';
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
```

**Row-level security.** RLS on every user-owned table. Policy: a profile reads
and writes the rows it created, and nothing else. `eval_runs` and `claim_gates`
are readable by all authenticated users and writable only by the harness service
role, so numbers cannot be edited from the UI.

**Sharing is owner only, and that is a decision rather than a gap.** An earlier
draft of this paragraph read "plus rows on matches shared with it". No table ever
expressed that clause, `0002_rls.sql` flagged the discrepancy, and it is now
resolved in favour of the narrower behaviour: a match is visible to the profile
that created it and to no one else.

The limitation, stated rather than hidden. Two coaches cannot look at the same
match. There is no invite, no team, no role above `analyst` that widens read
access, and no unlisted link. A second person needs a second import.

Why it stops there. Sharing is a permission surface, and a permission surface is
only as good as the tests behind it: every table reachable from `matches` needs
a policy that admits the share and refuses everything adjacent to it, which is
roughly the whole schema tested twice. That cost lands in Phase 5, which §13
schedules last and §15 protects by putting Phase 4 ahead of it, so it is the
work most exposed if the window closes early. A middle option, an unguessable
public link, is specifically rejected: it reads as a small feature and is
actually an unauthenticated read path to pipeline output, which is the same test
burden with the failure mode moved from "cannot share" to "shared with everyone".
Owner only is the version that is fully enforced and fully tested.

**Resolved in Phase 1: the split grain problem.** `videos.in_tthq_split` holds
one value per video, but TTHQ splits videos 01, 03 and 10 at frame level. All
three are held out from training, and their annotated frames are then divided
between val and test by a `RandomState(0)` shuffle in
`balldetection/dataset.py`, so the same video is both val and test.

The two readings that were in tension are now separate mechanisms, because they
were always two different requirements:

- **Contamination guard.** Stays on `videos`, at video grain, which is the grain
  it is correct at. Its vocabulary changed from `test` to `holdout`: calling a
  video `test` implies it holds only test frames, and none of the three do.
- **Naming an exact set of frames.** Moves to `frame_sets` and
  `frame_set_members`, one row per frame, frozen and digested.

**Why membership rows rather than frame ranges.** Measured on the real split:
the 743 test frames form **410** maximal contiguous runs, mean length **1.81**
frames, and **761 of the 1484** adjacent annotated frame pairs flip between test
and val. A range table would store 410 ranges to express 743 frames and would
still be unable to say which of two adjacent annotated frames is test and which
is val. A shuffle has no range structure to compress.

**Why not split identity on `label_sets`.** A label set is a labeling protocol:
who labeled what, under which instructions, frozen when. Frame membership is a
different fact and it is needed for reproduction rows that have no internal
label set at all. Overloading one to carry the other would have forced a
fabricated label set for every reproduction number.

**The tradeoff, stated plainly.** Storage is linear in frames scored: one row
per frame, 743 today, roughly 30,000 for a full ten minute 50 fps video. Range
and bitmap encodings are far cheaper and cannot express this split. At this
project's scale, one machine and tens of videos, low millions of rows is
comfortable for Postgres; if it ever is not, a compressed encoding can be added
behind the same digest, which stays the source of truth either way.

`eval_runs.frame_set_id` is `not null` and a trigger refuses a set that is not
frozen, so every number in the system names the exact frames it was computed
over, permanently. `backend/scripts/tthq_split.py` still reconstructs the split
from the upstream loader; what changed is that the result can now be recorded
rather than only recomputed.

---

## 7. Backend architecture

FastAPI. Same stack as the resume, no new languages.

```
POST /videos                      register source, provenance, TTHQ split flag
POST /videos/{id}/jobs            enqueue detect | uplift | rally | bounce | pose | stroke
GET  /jobs/{id}                   status, wall clock, peak memory, hardware
GET  /videos/{id}/rallies         segmented rallies
GET  /rallies/{id}/trajectory     3D points and spin
GET  /matches/{id}/analytics      aggregated stats, each gated (see below)
POST /label-sets                  create with protocol note
POST /label-sets/{id}/labels      append-only
POST /label-sets/{id}/freeze      closes the set; labels immutable after
POST /eval/run                    harness: label set x job -> eval_runs rows
GET  /eval/runs                   every number with its n and interval
```

**Job execution.** Long-running inference goes to a worker process, not the
request thread. Queue is the `jobs` table with `status` transitions and a
`FOR UPDATE SKIP LOCKED` claim loop. No Celery, no Redis. The point is that it
runs on one machine.

Built in Phase 1, in `backend/src/worker/`. Two database functions carry it:
`claim_job(worker, kinds)` takes the oldest queued job under `FOR UPDATE SKIP
LOCKED`, so a second worker walks past a contended row instead of blocking on
it; `requeue_expired_jobs()` returns anything whose heartbeat has gone stale.

**A crashed worker is handled by not relying on it.** No cleanup runs on the way
down, because a killed process runs none. The claim carries a lease, the worker
heartbeats on its own connection while it works, and a job whose heartbeat is
older than its lease goes back to the queue. Every worker calls the reaper at the
top of its loop, so one worker recovers its own crashed predecessor and there is
no separate reaper process to keep alive. An attempt ceiling turns a job that
kills every worker it touches into a `failed` row rather than an infinite loop
that looks like a busy queue.

Transitions are enforced by a trigger, not by convention, and mirrored in
`src/worker/state.py` so the worker can reason about them without a round trip.
A test parses both and asserts they agree.

**Gating is server-side.** `/matches/{id}/analytics` joins every computed rate
against `claim_gates` and returns either a value with its interval, or a
`{gated: true, have: n, need: m}` object. The frontend cannot accidentally render
an ungated claim because the API never sends one.

**Model layer.** `engines/` wraps torch.hub loading behind one interface so
SegFormer++, WASB, and TrackNet are swappable by config, which is what makes the
comparison arm cheap.

---

## 8. The labeling tool

Its own section because it is the keystone and the most transferable thing here.

**Problem it solves.** Every risk table across these specs predicts the same
failure: labeling is boring, it gets deferred, and the project ends with no
numbers. Knollwood solved the identical problem by inverting the review queue to
the right grain and making each decision two keystrokes, which produced 5,482
decisions.

**Design.**
- Keyboard-driven frame stepper. `J`/`L` scrub, `K` mark boundary, `space` play,
  `A` flag ambiguous, `1`/`2` stroke side. No mouse in the hot path.
- One label set per target type, with its protocol note recorded at creation.
- **Label before viewing model output.** The UI does not render predictions while
  a set is open. Reviewing output and marking it right or wrong anchors to the
  model and inflates accuracy.
- Append-only. Freezing a set makes it immutable and is the precondition for
  running the harness against it.
- Progress bar shows distance to each `claim_gates` threshold, so the labeler
  can see exactly how many more boundaries unlock a claim.

**Throughput target.** Rally boundaries at 150+/hour. 200 boundaries is therefore
under two sessions, which is what makes Phase 5 survivable.

---

## 9. Frontend surfaces

Next.js / TypeScript / Tailwind. Supabase Auth (email plus OAuth), middleware
guard on `/dashboard`.

| Route | What it does |
|---|---|
| `/dashboard` | Recent matches, job status, corpus health |
| `/dashboard/matches` | List, create, link players |
| `/dashboard/matches/[id]` | Video player with trajectory overlay, rally timeline, bounce markers |
| `/dashboard/matches/[id]/analytics` | Heatmap, rally length distribution, ball speed, placement splits, stroke splits. Every card shows n |
| `/dashboard/players` | Player list and per-player aggregates |
| `/dashboard/players/[id]` | Aggregate across matches, gated |
| `/dashboard/compare` | Two players or matches side by side, same gating |
| `/dashboard/label` | The labeling tool (§8) |
| `/dashboard/evidence` | **Every number in the system, with n, interval, label set, and job config** |
| `/dashboard/jobs` | Queue, wall clock, hardware, failures |
| `/dashboard/settings` | Profile, model selection |

**`/dashboard/evidence` is the differentiating surface.** One page listing every
claim the product makes, its denominator, its interval, the label set it came
from, and the model config that produced it. Reproduction numbers sit next to
their published reference. Nothing else in this space has this page.

**Gated cards render as progress, not as findings.** "Backhand placement: 47 of
150 labels needed." Same pattern as the retention loop in the original spec, now
pointed at the analyst.

**Design non-goals for v0:** animation, theming, dark mode, onboarding. Credible,
not impressive.

---

## 10. Feature surface

### Grounded, ships in v0

| Feature | Built or borrowed | Number attached |
|---|---|---|
| Ball detection and 2D tracking | borrowed | reproduction fidelity vs published |
| 3D trajectory and spin uplift | borrowed | qualitative in v0 |
| Table calibration | borrowed | homography unit-tested |
| Rally segmentation | **built** | boundary recall, precision, median offset |
| Bounce detection, table coordinates | **built** | gated on bounce label set |
| Shot-density heatmap | **built** | inherits bounce accuracy; disclosed |
| Rally length distribution | **built** | gated |
| Ball speed distribution | **built** | gated |
| Forehand/backhand classification | **built**, pose-based | stroke-side accuracy, gated at n=200 |
| Player and match comparison | **built** | inherits, gated |
| Job queue and cost reporting | **built** | wall clock, peak memory, hardware |
| Labeling tool | **built** | throughput measured |
| Evidence page | **built** | it is the numbers |

### Deferred, with reasons

| Feature | Why not v0 |
|---|---|
| Joint-level biomechanics | Not in UpliftingTableTennis. A second reproduction project |
| Shot quality score, technique efficiency | Invented composites with nothing to validate against. Inference rendered as measurement |
| Player similarity, head-to-head advice | Needs many matches per player. TTHQ has 14 across different players |
| Longitudinal trends | Broadcast footage has no session continuity per player |
| Real-time / live feedback | No live capture path, and the word does not appear until FPS is measured |
| Spin surfaced to the user | Uplift produces it; no ground truth to check it against |

---

## 11. Evaluation

Every number lands in `eval_runs` with a denominator and a Wilson interval.

**Two denominators, not one, wherever the model chooses its own.** Upstream PCK
divides by the number of predictions the model flagged visible, not by the size
of the test split. On `segformerpp_b0` those coincide at 743 of 743, so nothing
is currently distorted, but they are different quantities and the coincidence is
a property of one model on one split. A variant that suppressed low confidence
detections would score a **higher** PCK while detecting **less**, because it
would shrink its own denominator.

**Correction, 2026-08-12: the coincidence is not a property of the split, it is
unconditional.** Upstream's extractor sets the visibility flag to invisible
below its threshold and then overwrites it with visible at the end of the same
loop body, on every path, so **the flag is 1 for every input** and the
denominator is always the whole split. See `docs/PROJECT-STATE.md` and migration
`0005`. The reasoning above survives the correction and the remedy is unchanged:
`eligible_n` still has to travel with `denominator`, because the hazard it
guards against is a model that filters its own denominator, and the only thing
that changed is that today's detector cannot do so even when it looks like it
might. A future variant, or an upstream fix to that overwrite, restores the
hazard exactly as described.

So **PCK is not comparable across model variants unless both counts travel with
it.** `eval_runs.denominator` holds the divisor that produced the estimate and
`eval_runs.eligible_n` holds the fixed set size, with a check constraint that
refuses a `pck%` row missing the second. Any comparison between variants that
quotes PCK alone is reporting a rate and a filter as though they were one number.

**1. Reproduction fidelity (no labeling).** SegFormer++ on the TTHQ test split
versus the paper's reported figures, same metric, same split. Read the split size
from the repo; do not estimate it. Report measured, published, gap, and exact
config. A large gap is ambiguous between your bug and their claim; report it, do
not assert theirs is wrong.

**2. Rally segmentation (labeling).** 200+ boundaries across 3+ videos. Recall,
precision, median boundary offset in frames. The only fully original number.

A boundary is **one event, a start or an end**, so 200 boundaries is about 100
rallies. Decided 2026-08-12; hard rule 10. The three videos are 01, 03 and 10,
which are the only annotated sources outside the ball detector's training set,
and the footage comes from longer cuts of them rather than from new matches.
Report per rally as well as pooled: a start and its end share failure modes, so
they are not independent draws and a pooled interval overstates the evidence.

**3. Deployment cost (no labeling).** 5+ videos end to end. Wall clock, peak
memory, dollar cost, detector FPS. Median and range, never one number. Hardware
stated explicitly.

**4. Stroke-side accuracy (labeling, v1).** 200+ labeled strokes. Two-class with
genuine boundary ambiguity, so log ambiguous rather than forcing a call.

**Not measured in v0:** bounce localization error in metric coordinates, and
spin. Both need ground truth that does not exist yet. Until it does, the heatmap
and placement stats carry a visible disclaimer and none of it reaches the resume.

---

## 12. Tests

Target 60 to 80 at this surface area. `pytest -q` output in the README.

Priority order is by what produces a number.

1. **Wilson implementation** against hand-computed values.
2. **Claim gating.** A rate below `min_n` returns the gated shape from the API.
   Property test: no endpoint can emit a rate without a denominator.
3. **Homography and coordinate projection.** Synthetic table, known
   correspondences, assert metres. A silent bug corrupts every spatial number and
   the heatmap, and nothing looks wrong.
4. **Heatmap binning.** Known coordinates land in known cells; off-table bounces
   excluded, not clamped.
5. **Rally boundaries** on constructed sequences: no rally, one continuous rally,
   adjacent rallies with no gap.
6. **Bounce detection** on synthetic parabolas with known inflection points.
7. **Label set immutability.** Writes after freeze are rejected.
8. **Contamination guard.** A video flagged `in_tthq_split = 'train'` cannot enter
   an eval run.
9. **Job state machine.** Valid transitions only; crashed workers release claims.
10. **Stroke classifier** on synthetic keypoint sequences, including the
    facing-away left/right swap case.
11. Route contracts, auth, and RLS policy tests.

None of these test the borrowed detector. Deliberate.

---

## 13. Phases

**Phase 0: unblock.** TTHQ fetchability via `video_list.txt`. torch.hub install.
Hardware confirmed. `.gitignore`, both `.env.example` files.
*Exit: pipeline runs on one clip and renders an overlay.*

**Phase 1: foundation.** Supabase project, full schema, RLS, auth, job table and
worker loop, `fetch.py`, corpus manifest.
*Exit: `python fetch.py` rebuilds the corpus; a job runs end to end and writes rows.*

**Phase 2: pipeline.** Detection, calibration, uplift, bounce detection, rally
segmentation. Tests 3, 5, 6, 9.
*Exit: a video produces rallies, bounces in table coordinates, and 3D trajectories.*

**Phase 3: labeling tool.** §8, plus label set freeze and gating tests.
*Exit: 200 rally boundaries labeled at 150+/hour, set frozen.*

**Phase 4: measurement.** Harness, `eval_runs`, evidence page. Numbers 1, 2, 3.
*Exit: three numbers exist with intervals. This alone clears Part 2.*

**Phase 5: analytics and frontend.** Remaining dashboard surfaces, heatmap,
distributions, compare, stroke classification.
*Exit: a stranger loads a match and sees gated analytics.*

**Phase 6: publish.** README to Part 1, demo GIF, acknowledgements, limitations,
architecture decision, test count. Part 3 checklist.
*Exit: fresh clone by a stranger in five minutes.*

**Phase 4 is the checkpoint.** Phase 3 before Phase 4 is deliberate and is the
one ordering decision worth defending: labeling is the only irreplaceable work,
and scheduling it before the enjoyable frontend work is how it gets done.

---

## 14. Demo and publication

Part 1 requires a demo GIF above the fold; Part 1 rules forbid committing
third-party video. Broadcast-only means all evaluation footage is third-party.

**Resolution:** short annotated broadcast clip, unlisted, transformative-use
exposure accepted knowingly. There is no duration safe harbor in US copyright law
and this document does not claim one. Cheaper alternative remains available: 30
seconds of self-filmed footage removes the question entirely.

**Public repo or this is not a portfolio piece.** Part 5 identifies the problem
as visibility, and Part 3's boxes for repo topics and profile pinning cannot be
checked on a private repo.

---

## 15. Risks

Time box: August window at daily intensity, hard checkpoint at semester start.

| Risk | Mitigation |
|---|---|
| Scale absorbs the window and no numbers exist | Phase 4 before Phase 5. Frontend polish is last on purpose |
| Phase 3 labeling stalls | It is a product surface with a throughput target, not a chore. 200 boundaries is under two sessions at 150/hr |
| Generated code volume without comprehension | Tests are the check. 60 to 80 assertions on code you can explain. Interview risk is real: you will be asked to explain any file |
| Install eats the window | SegFormer++ or WASB only. Timebox install to 3 hours; failure is the writeup |
| TTHQ links rotted | Verify first. Go/no-go zero, outside your control |
| Reproduction misses published numbers | Report gap and config. Do not assert theirs is wrong |
| Reads as derivative | Accepted. Edge is measurement in the schema, the labeling surface, the evidence page, reproduction fidelity, and commodity hardware |
| Competes with the SEC plan | SEC Phase 2 labeling is irreplaceable and does not get displaced |
| Demo rights question | See §14 |

---

## 16. Open items

- [ ] Does this supersede the line judge resume block? Same bounce localization,
      same homography. If yes, those `[FILL]` bullets get **deleted**, not filled
- [x] **What hardware, specifically. Answered.** RTX 4060 Laptop GPU, 8188 MiB,
      Windows 11, torch 2.6.0+cu124. Stamped on every job row as `hardware` from
      `HARDWARE_LABEL`, so it travels with the measurement rather than living in
      a document. Phase 1 added `jobs.db_region` for the same reason: a latency
      number is a claim about a machine **and** about the distance to its
      database
- [x] TTHQ test split size, read from the repo. **743 frames** under the
      published evaluation protocol: videos `[1, 3, 10]` held out,
      `RandomState(0)` shuffle, second half, `use_invisible=False`. Composition
      is 461 from video 01, 85 from 03, 197 from 10, with zero val overlap. The
      training default `use_invisible=True` gives 778 instead, so the flag is
      part of the answer. Recovered in Phase 0.5 from
      `balldetection/dataset.py`, reconstructed by `backend/scripts/tthq_split.py`
- [ ] Confirm `tracknet_tennis.pt` is genuinely tennis-trained before using the
      domain-mismatch contrast anywhere
- [x] **ProVision footage list checked against `video_list.txt` for train-split
      overlap. Closed 2026-08-12 as moot.** The question was whether their
      numbers rest on footage the detector trained on. Read the repository:
      there are no numbers. No evaluation harness, no ground truth, no held out
      split, and the only file matching test or eval is a model smoke test. The
      files named `stroke_labels_*.json` are pipeline run logs, not annotation,
      and stroke classification runs through an LLM against hand set thresholds.
      Nothing there is contaminated because nothing there is measured. They run
      the same borrowed detectors we do, which is worth knowing: the difference
      between the two projects is not the models
- [x] **`ENGINEERING-STANDARDS.md` Part 4 stale. Closed 2026-08-12 as already
      fixed.** The item described USATT listed as "Recommended next" after
      rejection and a RAG entry predating the SEC plan. Neither string appears in
      the file. It now has four parts, all of them principles rather than
      status, and Part 4 is claims discipline. The item outlived the problem
- [x] **Fused normalise pass. Declined 2026-08-11**, not deferred. Folding
      `x / 255`, `x - mean`, `x / std` into `x * (1 / (255 * std)) - mean / std`
      removes two passes over the largest array in the pipeline. The original
      objection, that it changes the rounding, does not survive: the float32
      change already changed the rounding and shipped on evidence, at 1.064e-03
      px maximum delta with zero visibility flips and identical PCK numerators.
      The operative reason is priority. Phase 2 processes clips rather than full
      matches, so the 1.71x already measured is sufficient and the saving is time
      nobody is waiting on. Reopens only if Phase 2 volume becomes full matches,
      and at that size the answer is batching and GPU utilisation rather than one
      fewer pass. Reasoning in `REPRO-RESULTS.md` section 3
- [x] **Table geometry as an outlier factor. Closed 2026-08-11 as unanswerable,
      not as answered.** Whether a mislocalized ball sits near a table edge or
      line is the natural next hypothesis, since a white table line is another
      small bright object. It cannot be tested on the TTHQ test split: only
      **2 of the 43 outliers** and 3 of the 700 others carry any table keypoint
      annotation, and n=2 supports no result in either direction. It was never a
      judgement call waiting to be made. Reopens in Phase 2 on one condition,
      that keypoints exist for the frames in question, from denser annotation or
      from the per frame calibration built for the homography. Untested, and
      still not a null result. Reasoning in `FAILURE-MODES.md` section 2
- [x] **Distractor filter, and the band it must not use. Decided 2026-08-11.**
      The y-band plus temporal continuity filter is deferred to Phase 2, and the
      literal 330 to 715 does not go with it. That interval is the observed range
      of correct predictions on the 743 evaluation frames, so it is a parameter
      fitted to the evaluation set and no figure produced with it is reportable,
      whenever it is measured. The threshold has to come from held-out footage or
      from table calibration as a physical prior. Note that the first reason
      recorded for deferring, that building the filter would contaminate the
      reproduction number, was wrong: that number is measured and closed.
      Reasoning in `FAILURE-MODES.md` section 4a
- [x] **Match sharing. Decided 2026-08-11: owner only**, with the limitation
      stated in §6 rather than left as a gap. No invite flow, no team, and
      specifically no unguessable public link, which is an unauthenticated read
      path to pipeline output rather than a smaller feature
- [x] **The worker's main connection is not resilient to the pooler closing it.
      Fixed 2026-08-12.** Three changes, and the third is the root cause rather
      than a mitigation. `detect` now writes on a connection opened after
      inference instead of one held across it, so nothing sits idle for the
      length of a job; the write is still one transaction, which is what stops a
      requeued attempt duplicating rows. `loop()` rebuilds its connection on
      `OperationalError` instead of ending the process. `finish()` retries once
      on a fresh connection, so a worker can always record that it failed. Five
      tests in `tests/test_worker_resilience.py`, each checked by mutation: the
      retry, the reconnect and the handler's shape were each reverted in turn and
      the corresponding test failed.

      What it cost, kept because the second observation is what set the shape of
      the fix. Opened 2026-08-11 when the pooler closed the connection during
      idle polling after a job finished; nothing was lost, and it read as a
      deployment concern. On 2026-08-12 a `detect` job ran long, both connections
      in the process sat idle and both were reaped, and `finish()` then failed on
      the runner's connection while trying to record the handler's failure. The
      job was left `running` with no `wall_clock_s`, no `compute_s`, no `error`
      and zero rows written, which is indistinguishable from a worker still
      working. The heartbeat's connection, querying every 5 seconds, survived the
      same window untouched. That contrast is the whole diagnosis: idle is what
      gets reaped, so the answer was to stop being idle rather than to reconnect
      more cleverly
- [x] **`compute_s` is a bare sum and cannot answer section 11. Fixed
      2026-08-12**, migration `0003_compute_percentiles.sql`. Decided in favour
      of percentiles on `jobs` over a per triplet array: fixed width, answers
      section 11 directly, and does not put three thousand floats in a row.
      `compute_n`, `compute_p50_ms`, `compute_p95_ms` and `compute_max_ms` join
      the total. The max is not decoration; the stall that motivated this was 1
      triplet in 299, the 99.7th percentile, so a p50/p95 pair would have missed
      it entirely, and it is half the range section 11 asks for. Five check
      constraints enforce producer properties including that percentiles cannot
      be written without their count, which is hard rule 1 applied to the schema.
      Applied to both projects
- [x] **The coordinate frame was documented wrong in the schema. Fixed
      2026-08-12**, migration `0004_coordinate_frame_comments.sql`.
      `bounces.x_m` was commented "metres from near-left corner"; the code
      measures from the **centre of the table**, which is upstream's convention,
      is the frame the 13 keypoints are defined in, and makes `side` the sign of
      x. A corner origin would mean a translation applied one way on write and
      the other on read, which is exactly the shape of bug `FAILURE-MODES` is
      full of. `0001_init.sql` is applied to both projects so it was not edited;
      the frame is now stated in column comments on `bounces`, `trajectories`
      and `calibrations`, which is additive metadata. Applied to both projects
- [x] **What "200 rally boundaries" counts. Decided 2026-08-12: one event, a
      start or an end, not a rally.** Section 11 asks for "median boundary offset
      in frames", which is computed per boundary point, and the gates are named
      `rally_boundary_recall` and `rally_boundary_precision` rather than
      `rally_recall`. 200 boundaries is therefore about 100 rallies. The known
      cost of this reading is that a start and its end share failure modes and
      are not independent draws, which is handled by reporting per rally
      alongside the aggregate rather than by redefining the unit. Now hard rule
      10 in `CLAUDE.md`
- [x] **Where Phase 3 footage comes from. Decided 2026-08-12: longer cuts of
      sources 01, 03 and 10.** `balldetection/dataset.py` line 311 sets
      `val_test_vids = [1, 3, 10]`, so the ball detector trained on every other
      annotated video, and a rally boundary detector consuming its detections
      inherits the hard rule 5 exclusion. The clean annotated corpus is 58
      boundary events against a seeded gate of 100, so TTHQ's annotations are a
      cross check on our labels and not a source of them. `video_list.txt` cuts
      these three at ten, five and five minutes from the start of full matches,
      so footage past the cut is clean for the same reason the cut is, and
      bounded by match length rather than by TTHQ. Section 11 asks for "3+
      videos" and three is how many clean sources exist. **`fetch.py` needs to
      grow a range mode**: the three sections hold 54,000 frames in total, 15,023
      of which are the head clips now spent as rally segmentation's development
      set, leaving about 50 boundaries of clean footage against a target of 200
- [ ] **Two immutability triggers still read under the caller's RLS.**
      `frame_set_members_are_immutable_after_freeze` and
      `labels_are_immutable_after_freeze` do existence checks that a caller who
      cannot see the parent row reads as "not frozen". Neither is currently
      exploitable, because the write is refused anyway, but both carry the shape
      of the defect fixed in `eval_runs_need_a_frozen_frame_set` on 2026-08-11.
      Making them `security definer` changes what they can see and needs its own
      decision
- [ ] **The database password has not been rotated.** It was supplied in a chat
      transcript, is shared between the main and scratch projects, and rotation
      was declined deliberately. Recorded with its cost in `PROJECT-STATE.md`.
      The RLS guarantees hold against a browser session but not against the
      transcript
- [x] **Build uplift or borrow it. Decided 2026-08-12: borrow, on a
      measurement.** A gravity constrained 3D parabola is six unknowns and two
      equations per sample, so it was implemented rather than argued about,
      `src/eval/synthetic.py::fit_gravity_parabola`. It recovers a synthetic arc
      exactly from exact pixels and then collapses: 164 cm mean error at 0.5 px
      of detection noise, 517 at 1 px, 803 at 2 px, against the borrowed model
      holding near 30 cm throughout. One camera carries depth only in the
      departure from a straight line that gravity produces, which over a short
      arc is a fraction of a pixel, so the system is ill conditioned and no care
      in the solve fixes it. The fit is kept as a fixture check, because being
      exact on exact pixels proves the camera, the frame conversion and the
      trajectory agree before any learned model is involved. Asserted as a test
      so a change in conditioning surfaces rather than passing quietly
- [x] **Where a trajectory goes before rallies exist. Decided 2026-08-12: uplift
      does not write rows.** `trajectories.rally_id` is `not null` and references
      `rallies`, while rally segmentation is step 5 of Phase 2a and uplift is
      step 3, so no trajectory row can legally exist yet. `uplift_span` is a pure
      function returning a `Trajectory` in memory and persistence belongs to the
      job handler, which cannot run until a rally exists. No column was made
      nullable and no whole video rally was fabricated to satisfy the foreign
      key, which would have put a row that is not a rally into the table rally
      segmentation is later measured against. Upstream supports this reading
      rather than merely tolerating it: `TableTennisPipeline.predict` documents
      its input as "exactly one shot of a table tennis rally", so the unit the
      model was trained on sits inside a rally and the `not null` reads as
      correct
- [x] **`bounce._refine` tested an absolute contact height that a reconstruction
      cannot meet. Fixed 2026-08-12**, and the first diagnosis of it was half
      wrong. Uplifted synthetic trajectories recovered 10 of 16 contacts, Wilson
      0.386 to 0.815, with **all 6 misses one mechanism**: `_refine` asked when
      each fitted free fall branch crossed an absolute height of `BALL_RADIUS`
      and declined when a branch never reached it. The contact is now where the
      two branches **intersect each other**, which is what `bounce.py` always
      claimed a corner meant. **16 of 16, Wilson 0.806 to 1.000.**

      The correction, recorded because it changes what the defect was. It was
      first written down that a reconstruction's heights sitting a few
      centimetres high is what defeated the crossing. Measured against the
      pre-fix module directly: a clean parabola lifted by 5 cm was still found
      at every launch height tried, because a descending branch extrapolated
      forward keeps falling and reaches any height below it. The trigger was
      **distorted branch curvature**, which a reconstruction produces and a
      clean fixture does not.

      `CONTACT_TOLERANCE_M` is a **new** check and not a replacement for the
      crossing. The crossing was described as also refusing a trajectory that
      never touched, and it did not: handed an arc turning around 0.5 m above
      the table, the pre-fix code reported a contact with a restitution of
      0.943. One ball diameter, 40 mm, chosen as a physical bound and not by
      trying values against a recovery rate that was already known. Its cost
      runs the other way from the old behaviour and is recorded: a trajectory
      biased more than 40 mm high now loses its contacts, where the old code
      found them. Measured headroom is 15.8 mm on the tightest of 16 contacts,
      and `Bounce.contact_height_m` is reported so that margin is watchable.
      31 tests, up from 23, with the refusal checked by mutation
- [x] **How rally segmentation decides a frame is in play. Decided 2026-08-12:
      four physical vetoes and never a confidence.** The question was opened by
      measuring the detector on 15,017 frames of the three head clips before
      anything was designed, and the measurement closed it: the peak heatmap
      activation is at least 0.5 on 1762 of 1762 frames inside an annotated
      rally and on 13,193 of 13,255 outside one, so no threshold on it separates
      play from a crowd shot. A frame is in play only if its ray passes through
      the volume around the table, it did not move further than a ball can since
      the previous frame, it has not averaged more than a ball's speed over a
      fifth of a second, and it went somewhere over that window. Each is a veto
      and none is weighted against another, because a weighted combination would
      be a composite index with no ground truth, which hard rule 2 forbids.
      Retention inside a rally is 72.3 to 74.6 percent on all three clips and
      what it removes outside one is 10.8 to 48.9 percent, which is a property
      of the footage rather than of the rule
- [x] **The ball detector's visibility flag carries no information. Found
      2026-08-12.** `extract_position_torch_gaussian` writes
      `KEYPOINT_INVISIBLE` below its 0.1 threshold and then overwrites the field
      with `KEYPOINT_VISIBLE` at the end of the same loop body, on every path, so
      an all zero heatmap comes back flagged visible. `detections.visible` was
      being filled from it and section 11's denominator discussion assumed it
      could filter; both are corrected in place and migration `0005` states it in
      the schema. The peak activation now goes to `detections.confidence`, raw,
      unbounded above 1, and used by nothing. A test pins the upstream behaviour
      so a fix there surfaces as a failure rather than as a column silently
      changing meaning
- [ ] **Replays are rallies, and there is no shot change signal.** Rally
      segmentation flags slow motion replays as play, correctly in the sense
      that a replay is a rally, and wrongly for every purpose this project has.
      3 of 15 spans on video 10's head fall inside annotated `Begin SloMo`
      regions. Speed was measured as a discriminator and does not separate them,
      5.12 m/s live against 4.14 in replay with almost complete overlap, because
      a replay is both slowed and zoomed and the two cancel in pixels. Net
      crossings were measured too and separate nothing. The signal has to come
      from the camera, which means table keypoint detection, which is not built.
      **This bears on Phase 2b:** the 9.3x saving assumes detection runs only
      inside rally spans and that replays are outside them.
      **Phase 4 put a number on the cost, 2026-08-14, and it is not the number
      this item implies.** Over production caps `rally_boundary_precision` at
      **0.420** before placement quality enters at all, 476 produced boundaries
      against 200 labeled. But replays are only **12 of 383** false positives,
      3.1 percent, so the shot change signal is worth much less against replays
      specifically than the frame share argument in the item below predicted. The
      over production is mostly crowd shots, between points footage and merged
      spans
- [x] **The Phase 4 match tolerance is seeded, 2026-08-13.** A produced boundary
      matches a labeled one when it is the same kind, within 0.6 s, assigned one
      to one nearest first. Set while `eval_runs` was empty and
      `src/eval/harness.py` did not exist, which is what makes it a seeded
      threshold rather than a dial. The same kind clause is load bearing and was
      measured, not assumed: the smallest gap between adjacent boundaries of any
      kind is 32 frames, so kind blind matching at 30 frames is ambiguous on 4 of
      43 adjacent pairs, while the nearest same kind neighbour is 398 frames.
      Fixed rather than provisional; if it ever changes, both values and the
      reason go in `PROJECT-STATE.md` and prior figures are restated or
      withdrawn. See `docs/PROJECT-STATE.md`
- [ ] **Our rally end differs from TTHQ's by a median 15 frames, by definition.**
      Measured 2026-08-14 after the freeze, n=12, range -26 to -4. This project
      marks an end at the last contact the ball makes with a racket or the
      table; theirs appears to be where the ball goes dead, which is about 0.3 s
      of flight later. Starts agree exactly, median 0.0 over n=12, so this is a
      definitional difference rather than inconsistent labeling. **Nothing may
      compare this project's end offsets against a TTHQ derived figure without
      subtracting it.** Not correctable: the set is frozen and Phase 4's ground
      truth is these labels, not TTHQ's.
      **Phase 4 measured the third side of it, 2026-08-14.** The segmenter's ends
      were compared straight against TTHQ's, on footage this project's protocol
      cannot influence, and the two agree to **+2 frames**. So on ends **our
      protocol is the outlier of the three** and end recall of 0.600 is
      suppressed by a definition rather than by model error. On starts the
      reverse holds: our labels agree with TTHQ at a median 0.0 frames and the
      segmenter is displaced from both by the same -31, so there the model is the
      outlier. `scripts/annotation_agreement.py`. Still open because the choice
      of definition, and whether the product should display it, is undecided
- [x] **The Phase 3 throughput exit condition does not define its denominator.
      Decided 2026-08-14 by the project owner: missed and waived.** "200 rally
      boundaries labeled at 150+/hr" does not say what counts as active labeling
      time. Measured on the post-fix half of the session: 199.1 boundaries/hr at
      a 2 minute idle cut, 151.8 at 5 and 138.2 at 10. Running the whole
      distribution rather than three samples showed the rate is a **step
      function** turning on a single 6.0 minute gap, so the cut points were not
      independent readings. The owner took **138.2/hr post-fix and 129.6 over all
      200** at the plateau the distribution itself picks out, called the
      condition missed, and waived it rather than choosing a passing cut. First
      exit condition ever waived here; `CLAUDE.md` names it so it is not read as
      precedent. Quote no labeling rate without its idle cut
- [x] **Replay marks exist but nothing consumes them yet. Consumed 2026-08-14,
      and the prediction in this item is refuted.** Phase 3 labels a replay span
      with `payload.replay = true`, excluded from the gate, so that Phase 4 can
      report precision and precision excluding replays, both with denominators.
      This item expected replays to be the largest single cause of false
      positives, reasoning from replays being 7.6 percent of annotated frames
      against 7.5 percent for rallies. **Measured: 12 of 383 false positives sit
      on a labeled replay boundary, 3.1 percent.** Precision excluding them is
      93/464 = 0.2004 [0.1665, 0.2392] against 0.1954 as published, a move of
      0.005 that stays inside the original interval. Frame share did not predict
      false positive share. Bound worth stating: only 40 replay boundaries were
      labeled, so at most 40 false positives could ever be attributed to them and
      12 of 383 is a floor. The second figure is **not** in `eval_runs`, because
      `claim_gates` seeds no threshold for it and adding one after the number
      exists is what hard rule 3 forbids; whether that metric family should exist
      is an open decision recorded in `PHASE4-RESULTS.md`
- [ ] **`MIN_SPAN_FRAMES` is 10 and an argument from physics puts it near 20.**
      Ten frames is the flight time between the two bounces of a serve; a serve
      from strike to the receiver's side is closer to twenty, and every
      annotated rally in the corpus except one 6 frame artefact is at least 29.
      Raising it would remove the five short spans on video 10 that land on
      nothing. Its stated precondition now holds: frozen labels exist as of
      2026-08-14, so Phase 4 can decide it on evidence. It has not been raised,
      because the reason it came up is that
      those spans were seen, and a parameter changed after seeing what it
      removes is fitted to this footage whatever the argument for it sounds
      like.
      **Phase 4 ran on 2026-08-14 without touching it, and deciding it is now
      harder rather than easier.** The frozen labels were the stated
      precondition, but the evaluation has since been computed and read, so a
      change to this parameter now would be fitted to a measurement somebody has
      seen. Anyone raising it has to say in advance what they expect it to do and
      restate or withdraw every figure computed under the old value
- [ ] **Uplift's heights on broadcast footage are far worse than on synthetic
      trajectories, and `CONTACT_TOLERANCE_M` is where that shows up.** The
      entry above records the guard's cost as measured headroom of 15.8 mm on
      synthetic contacts. On real footage the cost is now paid: 3 of 14
      annotated bounces recovered across three rallies, at 0, -1 and 0 frames
      with no false positives, and the 11 misses have reconstructed heights from
      -0.722 to +0.630 m, four of them near floor level. The detections are
      sound, 0.8 to 0.9 px from TTHQ's annotated ball centres. **The guard is
      not to be widened**: it is a physical bound and widening it to improve a
      count is the exact move this project exists to avoid. What is open is
      whether uplift can be made accurate enough on broadcast footage for
      bounce placement to carry a number, and that is the largest question going
      into Phase 4
