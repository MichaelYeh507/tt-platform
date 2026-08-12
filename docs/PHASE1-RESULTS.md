# Phase 1 Results: Foundation

Schema, row level security, the corpus fetcher, and the job worker. Written
2026-08-11 on machine **M1** (`RTX 4060 Laptop GPU, 8188 MiB, Windows 11`).

Phase 0.5 is closed: PCK reproduced, preprocessing at 1.71x, outliers
characterised. This phase builds the infrastructure that lets a number be stored
rather than only computed.

---

## Exit condition

Spec section 13: *`python fetch.py` rebuilds the corpus; a job runs end to end
and writes rows.*

| Half | Status |
|---|---|
| `python fetch.py` rebuilds the corpus from an empty directory | **Met.** Rebuilt from empty, and the 743 frame reproduction returns the same numerators against it: 556 / 645 / 675 / 700 |
| A job runs end to end and writes rows | **Met 2026-08-11.** A `detect` job ran against Supabase and wrote 299 `detections` rows, frame_idx 1 to 299 |

**Phase 1 is closed.** Both halves hold. The second half was blocked on
credentials when this document was first written on 2026-08-11, and was met
later the same day once two Supabase projects existed.

Everything below this line is the record of the phase as it was built, and is
kept rather than rewritten. It describes a state in which no database existed,
so its test counts and its "what is needed" section are historical. **For current
state read `PROJECT-STATE.md`**, which supersedes this document and records what
the first run against real Postgres found: seven defects in code that had only
ever been parsed.

---

## Task 0: the split grain problem, resolved

### The requirement

An `eval_runs` row must be able to name exactly which frames it was computed
over, permanently and unambiguously, and the 743 frames pinned by
`test_tthq_split.py` must be expressible.

### The measurement that decided it

Before choosing an encoding, the shape of the data was measured rather than
assumed. Reconstructing both TTHQ ball detection splits from the annotation
archive:

| Split | Video | Frames | Maximal contiguous runs | Mean run length |
|---|---|---|---|---|
| test | 01 | 461 | 239 | 1.93 |
| test | 03 | 85 | 50 | 1.70 |
| test | 10 | 197 | 121 | 1.63 |
| **test** | **all** | **743** | **410** | **1.81** |
| val | all | 742 | 406 | 1.83 |

And the two splits interleave: of the 1484 adjacent annotated frame pairs within
a video, **761 flip between test and val**. Slightly more than half of all
neighbouring annotated frames belong to different splits.

That is what a `RandomState(0)` shuffle produces, and it is fatal to the obvious
encoding.

### Recommendation, and what was implemented

**A frozen, digested frame set with explicit per frame membership, referenced by
`eval_runs`.** Two tables:

```sql
frame_sets(id, name, purpose, ground_truth, recipe, frame_count, digest, frozen_at)
frame_set_members(frame_set_id, video_id, frame_idx)   -- primary key on all three
```

with `eval_runs.frame_set_id not null`, and a trigger refusing any row whose
frame set is not frozen.

Four properties, each doing work:

1. **Enumerable.** One row per frame, so "which frames" is answered by a query
   rather than by rerunning the split reconstruction and hoping numpy's shuffle
   has not changed.
2. **Immutable.** `freeze_frame_set()` computes the count and digest from the
   rows themselves, and triggers reject inserts, updates and deletes on a frozen
   set. A count someone typed is a claim; a count taken from the rows is a fact.
3. **Verifiable.** The digest is sha256 over `source_ref:frame_idx` lines,
   sorted. Computed from `videos.source_ref` rather than a database uuid, so the
   same membership has the same digest in any database, including one a stranger
   rebuilds in Phase 6. Drift becomes **detectable**, not merely forbidden.
4. **Anchored.** `frame_set_members.video_id` is `on delete restrict`, so a video
   named by a frozen evaluation set cannot be deleted out from under the number
   it produced.

The digest is implemented twice, in `frame_set_digest()` in SQL and `digest_of()`
in `src/eval/frame_set.py`, and a test asserts the two agree on the same
membership. Two implementations that must match is a cost; the alternative is a
Python harness and a database that each believe they know what the test split is.

### The tradeoff, stated plainly

**Storage is linear in frames scored: one row per frame.** 743 rows today. A full
ten minute 50 fps video scored end to end would be about 30,000, and ten of those
300,000. Range encodings and bitmaps are far cheaper and neither can express this
split. At this project's scale, one machine and tens of videos, low millions of
rows is comfortable for Postgres. If it ever is not, a compressed encoding can be
added behind the same digest, which stays the source of truth either way.

A second cost, smaller and worth naming: the digest is a canonical form, and any
change to it invalidates every stored digest. It is pinned by fixed test vectors
for that reason.

### The two alternatives, and why not

**Frame ranges.** The natural first idea and the one the measurement rules out.
410 ranges to express 743 frames is not a compression, it is an obfuscation, and
even then a range table cannot say which of two adjacent annotated frames is test
and which is val. Ranges are the right encoding for contiguous data. This is a
shuffle.

**Split identity on `label_sets`, with `eval_runs` pointing at it.** Closer, and
rejected for a reason that only shows up in the reproduction case. A label set is
a labeling protocol: who labeled what, under which instructions, frozen when.
Frame membership is a different fact, and the reproduction number has no internal
label set at all, because its ground truth was published with the dataset.
Overloading one to carry the other would have forced a fabricated label set for
every reproduction row. Instead `label_sets` gained an honest `origin`
(`internal` or `external`) with a constraint that external sets cite their
source, and membership went to its own table.

### What happened to `videos.in_tthq_split`

It stays, narrowed to the job it does correctly. Its vocabulary changed from
`('train','test','none')` to `('train','holdout','none')`: calling a video
`test` implies it holds only test frames, and none of videos 01, 03 or 10 do.
Hard rule 5 names only `train`, so the contamination guard is unaffected, and it
is now enforced in the database as well as in code: a trigger refuses an
`eval_runs` row whose frame set contains any video marked `train`.

---

## Task 1: schema and row level security

### Migrations

| File | Contents |
|---|---|
| `0000_local_auth_shim.sql` | **Local Postgres only.** Minimal `auth.users`, `auth.uid()`, `auth.role()` and the three Supabase roles, so 0001 and 0002 apply unchanged to a bare Postgres and the RLS tests can run without a network. Skipped automatically when the real `auth` schema is present |
| `0001_init.sql` | Full schema: 17 tables, 8 PL/pgSQL functions, 5 triggers, the seeded `claim_gates` |
| `0002_rls.sql` | RLS on all 17 tables, 4 ownership helper functions, 17 policies, and the grants those policies depend on |

The shim exists because without it the RLS policies could only be tested against
a live Supabase project. Making the security surface untestable offline seemed a
worse trade than one clearly labelled file that must never be run in production.

### What the policies say

Owners read and write the rows they created. Pipeline output is reached through
the video it came from, so ownership flows `videos.created_by -> jobs ->
detections` and `videos -> rallies -> bounces`, through `security definer` helper
functions so the join is not itself filtered by RLS.

**`eval_runs`, `claim_gates`, `frame_sets` and `frame_set_members` have a
`select` policy and no write policy at all.** With RLS enabled, a command with no
permissive policy is denied regardless of the grant. The harness writes them
under the service role, which bypasses RLS. Nothing holding a browser session
can write a number, edit a threshold, or change what a number was computed over.

Both `anon` and `authenticated` are granted full table privileges in 0002, on
purpose. Without the grant a refused write proves only that the grant was
missing. With it, the policies are the only thing between a browser session and
a row, which is what the tests need to be testing.

### Gates

Seeded verbatim from spec section 6, unchanged. Hard rule 3 forbids adjusting a
threshold after seeing a result, and no result has been seen; `test_migrations.py`
pins all five values so a later edit shows up as a failing test rather than as a
line in a diff.

### Tests

| Assertion | Where | Runs |
|---|---|---|
| A `pck%` row without `eligible_n` is refused | `test_schema.py` | needs a database |
| `denominator` cannot exceed `eligible_n` | `test_schema.py` | needs a database |
| A number cannot name an unfrozen frame set | `test_schema.py` | needs a database |
| A frame set containing train footage cannot be evaluated | `test_schema.py` | needs a database |
| The SQL digest equals the Python digest | `test_schema.py` | needs a database |
| Membership is immutable after freeze | `test_schema.py` | needs a database |
| Labels are immutable after freeze | `test_schema.py` | needs a database |
| A user cannot read another user's videos, matches, labels or detections | `test_rls.py` | needs a database |
| Neither anon nor authenticated can insert, update or delete an `eval_runs` row | `test_rls.py` | needs a database |
| The service role can | `test_rls.py` | needs a database |
| Two workers never claim the same job | `test_jobs_db.py` | needs a database |
| A crashed worker's claim is released and reclaimed | `test_jobs_db.py` | needs a database |
| Every migration parses under the real Postgres and PL/pgSQL grammars | `test_migrations.py` | always |
| Every table has RLS enabled | `test_migrations.py` | always |
| No evidence table has a write policy | `test_migrations.py` | always |
| The seeded gates match the spec | `test_migrations.py` | always |

---

## Task 2: fetch.py

`backend/fetch.py`, with provenance in `backend/corpus/manifest.json`. All 20
`video_list.txt` entries: source URL, format code, cut range, resolution, frame
rate, expected frame count, TTHQ split role, and whether frame alignment has been
verified. No media, no frames, no weights. Hard rule 4.

```
python fetch.py --split test     the 3 videos the ball detection test split needs
python fetch.py --only 01,03,10  named entries, whole cut
python fetch.py                  all 20, whole cut
python fetch.py --verify         probe what is on disk against the manifest
python fetch.py --register       write videos rows, needs DATABASE_URL
```

`--split test` fetches heads rather than whole cuts, because the highest frame
index the split needs in each video is known from the annotations before anything
is downloaded. That is the difference between 171 MiB and several gigabytes.

### Rebuilt from an empty directory

`C:\dev\tt-platform-data\videos-rebuild` was created empty and rebuilt from the
committed manifest alone:

| Entry | Requested | Frames on disk | Highest frame the split needs | fps | Resolution | Size |
|---|---|---|---|---|---|---|
| 01 | head, 157 s | 7851 | 7573 | 50.0 | 1920x1080 | 98.6 MiB |
| 03 | head, 29 s | 871 | 693 | 30.0 | 1920x1080 | 8.1 MiB |
| 10 | head, 126 s | 6301 | 6038 | 50.0 | 1920x1080 | 64.5 MiB |

All three matched the manifest on frame rate and resolution. Total 171 MiB, 3 of
20 entries.

### The reproduction runs against it, to the same numerators

This is the check that matters. A fetcher that produces plausible video but
different frames would pass every test above and quietly invalidate the only
measured number the project has.

The full 743 frame protocol was rerun against the rebuilt corpus, same model,
same engine, same channel order:

| Tolerance | Rebuilt corpus | `REPRO-RESULTS.md` section 1 | Difference |
|---|---|---|---|
| 2 px | **556 / 743** | 556 / 743 | none |
| 5 px | **645 / 743** | 645 / 743 | none |
| 10 px | **675 / 743** | 675 / 743 | none |
| 20 px | **700 / 743** | 700 / 743 | none |

Not just the same percentages: the same numerators, so the same frames were
counted correct. Predictions flagged visible 743 of 743, as before. Median error
1.1196 px against 1.12, mean 31.808 px against 31.81.

Frame alignment was rechecked rather than assumed, since a corpus off by one
frame is the failure this is guarding against:

| Video | Offset 0 median, rebuilt | Within 5 px, rebuilt | Section 1 |
|---|---|---|---|
| 01 | 1.29 px | 84.2 % | 1.29 px / 84.2 % |
| 03 | 0.81 px | 89.4 % | 0.81 px / 89.4 % |
| 10 | 0.88 px | 91.9 % | 0.88 px / 91.9 % |

**This was not the same download.** `fetch.py` computes head length from the
annotations, and asked for 157 s, 29 s and 126 s where the Phase 0.5 fetch used
165 s, 40 s and 135 s. Different byte counts, different files, a fresh transfer
from YouTube, and identical predictions on all 743 frames. Cost: 348.2 s wall
clock, 1401.5 MiB GPU peak, against 350.1 s and 1402 MiB before.

### One honest difference from upstream

`video_list.txt` downloads each video whole and re-encodes the range with
`h264_nvenc`. `fetch.py` asks the server for the range directly, which is far
cheaper and is exact when the range starts at 00:00:00 on a keyframe. Frame
indices are what matter, not bytes.

That holds for the three entries the test split uses, all of which start at
00:00:00, and it was verified rather than assumed. The other 17 entries carry
`frame_alignment_verified: false` in the manifest and a test asserts that flag is
true only where a cut starts at zero. Any frame indexed work on those must verify
alignment first.

---

## Task 3: jobs and the worker

`backend/src/worker/`. Queue is the `jobs` table. No Celery, no Redis.

Two database functions carry it. `claim_job(worker, kinds)` takes the oldest
queued job under `FOR UPDATE SKIP LOCKED`, so a second worker walks past a
contended row rather than blocking on it. `requeue_expired_jobs()` returns
anything whose heartbeat has gone stale.

**A crashed worker is handled by not relying on it.** No cleanup runs on the way
down, because a killed process runs none. Nothing about the design asks it to.
The claim carries a lease, the worker heartbeats on its own connection while it
works, and a job whose heartbeat is older than its lease goes back to the queue.
Every worker calls the reaper at the top of its loop, so one worker recovers its
own crashed predecessor and there is no separate reaper process to keep alive.
An attempt ceiling turns a job that kills every worker it touches into a `failed`
row rather than an infinite loop that looks like a busy queue.

**Recorded on every run, whether it succeeds or fails:** `wall_clock_s`,
`peak_mem_mb` with `peak_mem_source`, `hardware` from `HARDWARE_LABEL`,
`model_name`, `model_version` and `config`. Deployment cost is one of the three
numbers in spec section 11, and a cost that only exists for successful runs is a
biased cost.

`peak_mem_source` is new and not in spec section 6. Peak CUDA allocation and peak
host resident set are different quantities, and a column holding whichever one
was available is not a measurement. `src/worker/resources.py` prefers CUDA when
the job allocated on the GPU and falls back to host RSS, and says which.

Transitions are enforced by a trigger and mirrored in `src/worker/state.py` so
the worker can reason about them without a round trip. A test parses the trigger
body out of the migration and asserts the two tables agree, which is what
notices if either is edited alone.

One handler ships, `detect`, which runs the ball detector over a frame range and
writes `detections` rows. The other five job kinds are deliberately not stubbed:
a registered handler that silently does nothing lets a job succeed without
producing anything, and a succeeded job with no rows is worse than a failed one
because nothing looks wrong.

---

## Task 4: carried forward

Into spec section 16, so they stop living in scratch files:

- **Fused normalise pass, unexplored.** Folding `x / 255`, `x - mean`, `x / std`
  into one pass removes two passes over the largest array in the pipeline, on top
  of the 1.71x already measured. Not attempted because it changes the operation
  order and therefore the rounding, so the bit for bit equivalence argument in
  `REPRO-RESULTS.md` section 3 would have to be rebuilt rather than reused.
  Unexplored, not rejected.
  **Since closed as declined, 2026-08-11.** The rounding objection above does not
  hold, because the float32 change already changed the rounding and shipped on
  evidence. The operative reason is priority: Phase 2 processes clips, so 1.71x
  is sufficient. See `REPRO-RESULTS.md` section 3 and spec §16.
- **Table geometry as an outlier factor, untested.** Only **2 of the 43**
  outliers and 3 of the 700 others carry any table keypoint annotation. Untested,
  not a null result.
  **Since closed, 2026-08-11, as unanswerable rather than answered.** n=2 supports
  nothing either way, so there was no judgement call pending. Reopens in Phase 2
  if keypoints exist for those frames. See `FAILURE-MODES.md` section 2.

Into `FAILURE-MODES.md` as section 3a, stated as a principle rather than as a
note about one video: **median error and outlier rate can rank the same sources
in opposite orders, so the choice between them decides which data looks usable
and has to be made before the ranking is read.** Video 03 is the worked example,
best median at 0.81 px and worst outlier rate at 10.59 percent. The section draws
out the three consequences: a single quality number cannot rank sources, the
statistic has to be fixed in advance the same way a gate threshold is, and
downstream purpose decides which one is right.

---

## Tests

**195 collected. 142 pass with no database; the remaining 53 need one and skip
cleanly without it**, saying why rather than silently vanishing.

> Superseded 2026-08-11. The suite is now **212 collected, 212 passed, 0
> skipped** against the scratch project. The counts below are the state before
> any database existed. See `PROJECT-STATE.md`.

Measured with `TTHQ_ANN_DIR` pointing at the annotation archive and
`TEST_DATABASE_URL` unset. Without `TTHQ_ANN_DIR` a further 11 skip, for a
different reason and with a different message, so a bare `pytest -q` on a fresh
clone reports 132 passed and 63 skipped rather than a failure.

| Module | Tests | Needs a database |
|---|---|---|
| `test_worker_state.py` | 28 | no |
| `test_wilson.py` | 24 | no |
| `test_schema.py` | 21 | yes |
| `test_db_guard.py` | 19 | no |
| `test_corpus.py` | 17 | no |
| `test_rls.py` | 17 | yes |
| `test_jobs_db.py` | 15 | yes |
| `test_frame_set.py` | 15 | no |
| `test_migrations.py` | 14 | no |
| `test_eval_run.py` | 13 | no |
| `test_tthq_split.py` | 6 | no |
| `test_ball_detector.py` | 6 | no |

`test_db_guard.py` is new since the phase was written. It tests the decision to
connect rather than anything the connection does, which is why it needs no
database: the guard has to be correct on a machine that has never reached one.
See the note below.

Against the spec's target of 60 to 80 at this surface area, 176 is over. That is
not padding: 53 of them are the database contract, which did not exist before
this phase, and the schema is where the project's central claim is enforced.

Spec section 12 priority coverage after Phase 1: 1 Wilson, 2 partially (the
`eval_runs` shape is enforced; the API gated shape is Phase 4), 7 label set
immutability, 8 contamination guard, 9 job state machine and crashed workers, 11
RLS. Priorities 3 to 6 and 10 are Phase 2 work and are untouched, as they should
be.

---

## Departures from the spec, none of them silent

Spec section 6 is now kept in step with `backend/migrations/`, and a note at the
top of that section says the migration wins if they disagree.

| Change | Why |
|---|---|
| `videos.in_tthq_split`: `test` becomes `holdout` | No video in the corpus holds only test frames. See Task 0 |
| `videos.created_by` added | Every other subject table has one, and RLS on the pipeline tables has to reach an owner from a video row |
| `videos` provenance columns and a unique index on `(source_kind, source_ref)` | Written by `fetch.py`; the index is what makes `--register` safely re-runnable |
| `frame_sets`, `frame_set_members` added | Task 0 |
| `eval_runs.frame_set_id` added, `not null` | Task 0 |
| **`eval_runs.label_set_id` relaxed to nullable** | The reproduction row measured in Phase 0.5 cannot be stored otherwise: its ground truth was published with the dataset and there is no internal label set to name. The invariant it protected is now carried by `frame_set_id`, which is `not null` and must be frozen |
| `label_sets.origin` and `source_ref` added | So ground truth we did not produce cannot be mistaken for our own labeling work |
| `jobs` claim, lease and attempt columns added | The claim loop needs them |
| `jobs.peak_mem_source` added | See Task 3 |

---

## Items to raise

1. **Match sharing is specified in one clause and has no table.** Spec section 6
   said a profile reads "rows it created, plus rows on matches shared with it".
   Nothing expressed the second half. RLS is implemented as own rows only.
   Inventing a sharing model means deciding invite flow, roles and revocation,
   which is product design rather than Phase 1 plumbing. **Raised, not built.**

   **Resolved 2026-08-11 in favour of the implementation: owner only.** The
   clause is deleted from spec section 6 and replaced by an explicit statement of
   the limitation, so that two coaches being unable to open the same match is a
   documented boundary rather than a missing feature. An unguessable public link
   was considered and rejected: it carries the same test burden as real sharing
   while moving the failure mode from "cannot share" to "shared with everyone".

2. **`players` is owned, not shared.** A consequence of item 1. Two analysts
   currently cannot see the same player row, which is almost certainly wrong for
   the product but is the honest reading of the spec as written. It should be
   decided together with item 1 rather than guessed at separately.

   **Resolved with item 1 and inherits its answer.** Owned, not shared. This is
   the least comfortable consequence of that decision and it is the reason the
   limitation is stated in the spec rather than only in the migration: a reader
   who wants shared player rows should find out from the specification, not from
   an empty result set.

3. **The SQL has been parsed, not executed.** Every migration parses under the
   real Postgres grammar and every PL/pgSQL body under the real PL/pgSQL parser,
   which caught one genuine defect during this phase: `OLD.field` inside an
   INSERT trigger raises rather than returning null, so two freeze triggers were
   rewritten to branch on `TG_OP`. Parsing is not running. Semantics, policy
   behaviour and the claim loop are covered by 53 tests that cannot run yet.

   **Resolved 2026-08-11.** They ran. Parsing had proved the SQL was
   well formed and nothing more: the first execution against real Postgres found
   seven defects, three of them real, including a trigger that raised on every
   label write and a contamination guard that failed open. Recorded in
   `PROJECT-STATE.md`.

4. **The reproduction now resolves media through the manifest.**
   `repro_balldetection.py` no longer hardcodes `01_head.mp4`, so it runs against
   a corpus rebuilt in either shape, whole cut or head. Behaviour is otherwise
   unchanged.

5. **ffmpeg is a hard dependency of `fetch.py` and was not on PATH here.** yt-dlp
   needs it for any partial download and its own error arrives late and reads
   like a network fault. `fetch.py` now preflights and says what to set. Worth
   remembering for Phase 6, where a stranger's fresh clone has to work in five
   minutes.

---

## What is needed

**Met 2026-08-11, and kept here as the record of what was needed.** Two Supabase
projects now exist and both halves of the exit condition hold. The original text
follows.

**Supabase credentials.** With `TEST_DATABASE_URL` pointed at a scratch database,
53 tests unlock and the second half of the exit condition is one command:

```bash
cd backend
python fetch.py --split test --verify --register
python -m src.worker.runner
```

The scratch database must be separate from the real one. The fixture drops and
recreates the public schema, which is why it reads its own variable and not
`DATABASE_URL`.

**That separation is now enforced rather than trusted.** A differently spelled
variable is a convention, and a convention does not survive one paste into the
wrong line. `scratch_database_url` in `tests/conftest.py` compares the two URLs
and raises before any DDL runs, and because it is called while the module is
imported the session stops during collection with no test having executed.
`tests/test_db_guard.py` covers it in 19 tests that need no database.

The comparison is on the Supabase project ref, not the host, and the distinction
matters more with the pooler than without it:

| Pair | Same database | Would a host comparison say so |
|---|---|---|
| Session and transaction pooler, one project | yes | no, the port differs |
| Direct and session pooler, one project | yes | no, the host differs |
| Session pooler, two different projects | no | **yes, and wrongly** |

The last row is the one that matters. Every Supabase project in a region reaches
the session pooler through the same hostname,
`aws-0-<region>.pooler.supabase.com`, and the ref is carried in the username as
`postgres.<ref>`. A host comparison would reject a correctly configured pair,
which is how a guard gets switched off. Where neither URL yields a ref the check
falls back to host, port and database name and treats an unresolvable pair as the
same database, because a refused test run is cheaper than a dropped schema.

**Still not covered.** The guard compares the scratch URL against `DATABASE_URL`.
It cannot help if `DATABASE_URL` is unset and the main connection string is
pasted into `TEST_DATABASE_URL` alone, because then nothing in the environment
says what the main database is. Closing that would mean refusing to drop a schema
that contains rows in `eval_runs`, which is a check on the target rather than on
the environment. Worth doing and not done here.
