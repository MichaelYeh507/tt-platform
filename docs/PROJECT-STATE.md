# Project State

Where the build actually is. Every number here was measured in the session
dated beside it, on machine **M1** (`RTX 4060 Laptop GPU, 8188 MiB, Windows 11`),
and carries its denominator. Nothing is projected, rounded up, or carried over
from a document that did not measure it.

New in this file as of 2026-08-11: the whole file. It did not exist before, and
the state it records lived in chat transcripts, which is the reason it now does
not.

Updated 2026-08-12: the 2.2x throughput gap resolved, the footage budget
corrected, the two Phase 2 definition questions decided, uplift built, and a
defect in bounce detection found by feeding it a reconstruction and fixed.

---

## Phase status

| Phase | State |
|---|---|
| 0 unblock | Closed |
| 0.5 reproduction | Closed. PCK reproduced, preprocessing at 1.71x, failure modes characterised |
| 1 foundation | **Closed 2026-08-11.** Both exit conditions met, below |
| 2a pipeline on one clip | **In progress.** Both blockers cleared. Calibration, bounce detection and uplift built, rally segmentation next |
| 3 labeling tool | Not started |
| 2b pipeline at volume | Not started. Deliberately after Phase 3, for the 9.3x saving |

**Phase 2 was split on 2026-08-12**, into proving the pipeline on one clip and
running it at volume once boundaries are labeled. Rallies are 10.7 percent of
broadcast footage, so detection restricted to labeled rally spans is a 9.3x
saving, and labeling needs no GPU. Nothing about Phase 3 moves; this is a split,
not a reorder.

**Both things blocking 2a were cleared on 2026-08-12.** The worker's main
connection now survives the pooler closing it, and `compute_s` is a distribution
rather than a sum. Both are recorded below.

**Where 2a stands.** Spec section 13 orders the pipeline detection, calibration,
uplift, bounce detection, rally segmentation.

| Step | State |
|---|---|
| detection | Built in Phase 1, runs end to end |
| calibration | **Built.** Homography, camera pose, 55 tests |
| uplift | **Built 2026-08-12.** Upstream's model, our windowing, 41 tests |
| bounce detection | **Built** against 3D input, 31 tests. Fed a reconstruction for the first time on 2026-08-12, which found and fixed a defect in how it locates a contact |
| rally segmentation | **Next.** Nothing else needs building before it |

Bounce detection was built before uplift because its input contract is fixed by
physics and its tests are synthetic, so nothing about it waits on uplift. It had
never seen a reconstructed trajectory, and closing that gap found a defect in
how it located a contact, fixed the same day and recorded in the uplift section
below.

**Phase 1 exit condition, from spec section 13:** *`python fetch.py` rebuilds the
corpus; a job runs end to end and writes rows.*

Both halves now hold. The corpus half was met earlier. The second half was
blocked on credentials from 2026-08-10 and was met on 2026-08-11: a `detect` job
ran against Supabase and wrote 299 `detections` rows.

---

## Database

Two Supabase projects, both Postgres 17.6, both **us-east-1**, reached through
the session pooler on port 5432.

**Region is a measurement decision, not a preference.** The main project was
first created in us-west-2. Measured from this machine, 10 round trips each:

| Project | Region | Connect | Query median |
|---|---|---|---|
| main, as first created | us-west-2 | 540 ms | 76.6 ms |
| main, after the move | us-east-1 | 362 ms | 15.2 ms |
| scratch | us-east-1 | 212 ms | 13.3 ms |

`jobs.wall_clock_s` is wall clock around the handler and therefore includes
every round trip the handler makes. A database on the far side of the country
puts geography inside a latency number, and nothing downstream can subtract it.
Both projects were recreated in us-east-1 while they were empty, which is the
only cheap moment to do it. `jobs.db_region` now records the answer in the row,
for the same reason `hardware` is recorded.

**Direct connections are not available.** `db.<ref>.supabase.co` does not
resolve for either project, which is current Supabase behaviour without the IPv4
add-on. The session pooler is required rather than merely preferred. The
transaction pooler on 6543 is still wrong, for the reason SETUP-GUIDE gives:
it discards session state, and psycopg prepares a statement once a query
repeats, which the claim loop does by design. `FOR UPDATE SKIP LOCKED` is **not**
the reason; a row lock lives inside a transaction and works under either mode.

### Migrations applied

`0001_init.sql`, then `0002_rls.sql`, then `0003_compute_percentiles.sql`, by
name and never by globbing, so `0000_local_auth_shim.sql` cannot be picked up.
`test_migrations.py` pins the list as an exact tuple, so adding one requires
editing that assertion, which is the moment anyone would notice 0000 appearing.

**0003 applied to both projects on 2026-08-12.** Scratch gets it from the test
fixture, which rebuilds the schema every session. Main was applied by hand and
verified by reading `information_schema.columns` and `pg_constraint` back: four
new columns and five new constraints. It had to be applied rather than deferred,
because `finish()` writes those columns on every job and would otherwise raise
`UndefinedColumn` against main.

| Check | scratch | main |
|---|---|---|
| `claim_gates` rows | 5 | 5 |
| `pg_policies` in schema `public` | 17 | 17 |
| Tables in schema `public` | 17 | 17 |
| `eval_runs`, `claim_gates`, `frame_sets`, `frame_set_members` | one SELECT policy each, no write policy | same |
| `auth.uid()` reads `request.jwt.claims` | yes | yes |
| `service_role` can INSERT `eval_runs` | yes | yes |

**The shim has never run against either project.** Confirmed by reading
`auth.uid()`'s `prosrc` from `pg_proc` on both: each references
`request.jwt.claims`, which is Supabase's implementation. The shim's reads only
a session GUC. This check now runs automatically in the test fixture rather than
by hand, so a future application of the shim fails the session loudly instead of
turning every RLS assertion vacuous.

---

## Tests

**359 collected. 359 passed, 0 failed, 0 skipped** against the scratch project
on 2026-08-12, with `TEST_DATABASE_URL` and `TTHQ_ANN_DIR` both set. It was 212
at the Phase 1 close and 310 earlier the same day; the 49 added since are 41
for uplift, split between pure index and metre arithmetic that runs anywhere
and a `needs_hub` group that skips without the torch.hub cache, and 8 for the
bounce contact fix.

**With no database and no annotation archive, 236 passed, 74 skipped, 0
failed.** Measured on 2026-08-12 by clearing `TEST_DATABASE_URL` and
`TTHQ_ANN_DIR`, and **not re-measured since the 49 tests added after it**, so
it describes a 310 test suite and is carried here as the last measurement rather
than as the current figure. Torch is still importable in that run, so it is not the CI
figure: it is the closest thing measurable on this machine without building a
second venv. The Phase 1 CI shaped figure of 148 passed and 64 skipped came from
`requirements-ci.txt` in a fresh venv and has not been re-measured since; the
next CI run is what will replace it. Skips say why rather than vanishing.

**Calibration and bounce detection need neither.** Both are pure geometry
against synthetic fixtures, so the 86 tests covering them run everywhere.

The 53 database tests ran against real Postgres for the first time on
2026-08-11. They found seven defects, listed below. Before that date they had
never executed.

---

## The seven findings, and what each was

Three were real defects in the migrations, one was a grant, three were tests
asserting the wrong mechanism. Two further defects were found while fixing them.

### Real defects

**1. `labels_are_immutable_after_freeze()` raised on every label write.** The
function declared a PL/pgSQL variable `target`, and `label_sets.target` is a
column, so `where id = target` resolved ambiguously and raised `AmbiguousColumn`.
The effect was not a bad error message: **no label could be inserted at all**,
frozen or open, which is a Phase 3 blocker. The identical function over
`frame_sets` was correct only because that table happens to have no such column.
Fixed by prefixing every declared variable with `v_` in all five PL/pgSQL
functions in `0001_init.sql`, not only the two that were broken.

**2. `eval_runs_need_a_frozen_frame_set()` reported the caller's visibility, not
the set's state.** Not `security definer`, so its `frame_sets` lookup was
filtered by RLS. An anon session, which has no select policy there, found
nothing and was told a frozen set "is not frozen". Fixed with `security definer`
and `set search_path = pg_catalog, public`, without which a definer function
lets the caller choose which `frame_sets` it reads. The two error cases were
also merged into one message, because a definer function that distinguishes
"does not exist" from "not frozen" is an existence oracle for a caller who
cannot select the table.

**3. `service_role` had no table privileges.** `BYPASSRLS` exempts a role from
policies, not from grants; those are separate checks and the role was passing
the first and failing the second. Supabase provisions its grants at project
creation and the fixture's schema drop removes them. Fixed by granting the four
measurement tables to `service_role` in `0002_rls.sql`, deliberately next to the
policy definitions rather than in the grants block, because reading the policies
alone gives the wrong impression of what is enforced.

**Found while fixing 3: `eval_runs_exclude_train_footage()` had defect 2 and
failed open.** The contamination guard, which enforces hard rule 5, joins
`frame_set_members` to `videos`. Under RLS or a missing grant that join returns
nothing, which the function read as "clean". It would have passed a contaminated
frame set precisely when the caller could not see the videos contaminating it.
Now `security definer` with a pinned `search_path`.

**Found while running the job: `python -m src.worker.runner` registered no
handlers.** The module never imported `src.worker.handlers`, so the
`@register("detect")` decorator never ran and every claimed job failed with
"no handler registered". The documented command could not perform the documented
task. Fixed with an import inside `main()`, kept out of module scope because
handlers pulls in torch and cv2 that the queue tests do not want.

### Tests asserting the wrong mechanism

All three named a specific exception class, which is why they failed honestly
rather than passing on the wrong guard. **BEFORE ROW triggers run ahead of the
RLS WITH CHECK, ahead of CHECK constraints and ahead of NOT NULL**, because a
trigger can rewrite the row and constraints must see the final version. Each
test was written expecting a later mechanism to be the one that rejects.

**4.** `test_frame_set_members_are_readable_and_not_writable` used a frozen set,
so the immutability trigger denied before RLS was consulted. Given an `open_set`
fixture instead. The assertion was right and the fixture was wrong.

**5.** `test_a_pck_row_without_eligible_n_is_refused` passed a denominator of
100 against a 10 frame set, so the trigger's frame count check fired before the
CHECK constraint. Given a 100 frame set.

**6.** `test_eval_runs_requires_a_frame_set` expected `NotNullViolation`, which
**no input can produce** while that trigger exists. Split in two rather than
loosened: one test reads `attnotnull` from `pg_attribute` and proves the
constraint is declared, the other asserts the trigger's specific error. The NOT
NULL stays as the backstop if the trigger is ever reordered or removed, and the
split makes each test say which mechanism it is describing.

### A vacuous pass, treated as a defect

`test_an_authenticated_user_cannot_edit_a_number` passed by asserting an update
matched zero rows. That is correct Postgres behaviour, since RLS filters the
USING clause silently, but it cannot distinguish "denied" from "absent". Rewritten
for it and its delete and `claim_gates` counterparts: write as `service_role`,
assert the row is there, attempt the change as `authenticated`, assert zero rows
affected, then re-read as `service_role` and assert the value is unchanged. The
`claim_gates` version previously had no re-read at all.

This needed a `switch_role` helper, because `as_role` opens its own transaction
and rolls it back on exit, so a row written in one block does not exist in the
next.

### Confirmed by mechanism, not by assumption

After the fixes, an anon and an authenticated insert into `eval_runs` against a
genuinely frozen set both fail with `new row violates row-level security policy`.
The trigger now passes and RLS is what refuses, which is the behaviour the tests
claim to be describing.

---

## Instrumentation

**`compute_s` and `db_region` added to `jobs`.** `compute_s` is inference only
and is reported by the handler, which is the only layer that can tell model time
from decode and database time. It stays null when a handler does not report it,
because a compute figure silently equal to the wall clock is worse than none.

**`db_ms` was considered and dropped.** The decision was made by counting round
trips inside the timed window before writing anything. `_flush` batches at
`BATCH_ROWS = 500` through `executemany`, which psycopg pipelines, so a job makes
one lookup, one flush per 500 rows, and one commit. The 299 frame job below made
**3 round trips**; a 743 frame job would make 4. At 15.2 ms that is about 60 ms
against a job measured in minutes, and the end to end run confirms it: 9.13 s
separates `wall_clock_s` from `compute_s`, and that gap is video decode and model
load, not the database. A column measuring 0.03 percent of a job is not worth the
schema.

**Naming: the column is `wall_clock_s`, not `duration_s`.** No `duration_s`
exists and none should be added.

---

## The end to end job

One `detect` job, video 01, frames 0 to 300, on 2026-08-11.

| Field | Value |
|---|---|
| `status` | succeeded |
| `wall_clock_s` | 182.609 |
| `compute_s` | 173.481 |
| `hardware` | RTX 4060 Laptop GPU, 8188 MiB, Windows 11 |
| `db_region` | us-east-1 |
| `peak_mem_mb` | 1400.31 |
| `peak_mem_source` | cuda_allocated |
| `attempts` | 2 |
| detections written | 299, frame_idx 1 to 299 |

Inference is 95.0 percent of wall clock.

**Heartbeat: 37 distinct `heartbeat_at` values** at even 5 second intervals
across the full 188 seconds, sampled once a second from a separate connection.
The row updated throughout rather than only at the start, which is what the fix
had to prove. `Heartbeat._beat` now holds one connection for the life of the job
instead of opening one per beat, which cost a full handshake every time,
measured at 540 ms against us-west-2 and 362 ms against us-east-1 on an interval
whose floor is 1 second. A failed beat drops the connection so the next beat
builds a fresh one, because the risk in this direction is a stale socket rather
than an immediate error.

**`attempts = 2` is not noise.** The first run of this job was interrupted mid
flight, leaving a claim its worker could not release. The lease expired and
`requeue_expired_jobs()` picked it up on the next pass, which is the crashed
worker path working without being tested for separately.

### Claim path audit

No advisory locks, no explicit `PREPARE` or `DEALLOCATE`, no temp tables, no
cursors, no `LISTEN`/`NOTIFY` and no session GUCs anywhere in `src/`. The only
session scope dependency is psycopg's automatic prepared statements, which is
exactly the reason session pooling is required. Three long lived connections:
`runner.py:276` and `handlers.py:37` and `:105`.

---

## Known open, not fixed

**The worker's main connection was not resilient to the pooler closing it.
Fixed 2026-08-12**, and moved here from the open list. What follows is the
diagnosis; the fix is in the section after it.

`loop()` held one connection across jobs and idle polls. First observed after a
job finished, when continued idle polling ended in
`OperationalError: server closed the connection unexpectedly`.

**Observed a second time on 2026-08-12, and it cost a job rather than an idle
poll.** A `detect` job for video 01 frames 0 to 300 was claimed at 05:33:51 and
its worker was still heartbeating at 07:41:15, two hours and seven minutes into
a workload whose steady state is 80 seconds. Both connections in the process
were idle for that entire window and both were gone when it ended: the handler's
own connection failed first, and `finish()` then failed on the runner's
connection while trying to record the failure. The job was left `status =
'running'` with no `wall_clock_s`, no `compute_s`, no `error` and zero
`detections` rows written, and only the lease expiry could recover it.

Two things this establishes that the first observation did not. The failure is
not confined to idle polling; a long enough job leaves both connections idle
long enough to be reaped. And **the failure path cannot record its own
failure**, because `finish()` writes on the same connection that just died. A
worker that loses the pooler produces a job row that is indistinguishable from a
worker still working, which is exactly the state the heartbeat and lease exist
to disambiguate and here they could not, since the heartbeat has its own
connection and kept beating throughout.

The two hour duration is not explained. It is consistent with the machine level
stall described below at a scale two orders of magnitude larger, but nothing
measured here identifies the two as the same phenomenon. The row was reset by
hand rather than by waiting out the lease, so the automatic recovery path was
not the thing exercised.

### The fix, and why it is three changes rather than one

**The diagnosis is a contrast, not a hypothesis.** Both connections the worker
held were idle for the whole two hours and both were reaped. The heartbeat's
connection, which runs an `update` every 5 seconds, was in the same process
against the same pooler for the same window and survived. Idle is what gets
closed, so reconnecting more cleverly treats the symptom.

| Change | What it does |
|---|---|
| `handlers.detect` | Writes on a connection opened after inference rather than one held across it. Nothing is idle for the length of a job |
| `runner.loop` | Rebuilds its connection on `OperationalError` rather than ending the process |
| `runner.finish` | Retries once on a fresh connection, so a worker can always record that it failed |

The handler change is the root cause and the other two are the backstop. The
write is still **one transaction**, which is the property that matters on retry:
a job that fails partway writes nothing, so a requeued attempt cannot duplicate
rows the first attempt inserted, and `detections` has no unique constraint that
would catch it if it did. Rows are held in memory until the end, about single
digit megabytes for a ten minute clip against the 1400 MiB the model takes.

`finish` retries **once** and then raises. If the database is genuinely gone the
lease is the recovery path and a failing process should not spin.

**Five tests, each checked by mutation.** `tests/test_worker_resilience.py`. The
retry, the reconnect and the handler's loop shape were each reverted in turn and
the matching test failed with the error the fix addresses; the structural test
was additionally run against the committed handler and reported the defect. A
test that passes is not evidence until the thing it describes has been seen to
break it.

One thing the tests had to fix about themselves: `runner` and `handlers` build
connections from `DATABASE_URL`, which is the main project, while the fixtures
use `TEST_DATABASE_URL`. Without pointing the code under test at the scratch
database, a test about reconnection updates zero rows in **main** and fails for
an unrelated reason. That fixture is autouse in the new module.

**`compute_s` was a bare sum, so a machine stall was charged to throughput.
Fixed 2026-08-12 by migration 0003.** A job row could not distinguish 299
triplets at 265 ms from 298 triplets at 265 ms and one at 94 seconds. Those were
the same number and they mean opposite things, and it is how the 2.2x gap below
was manufactured. `jobs` now carries `compute_n`, `compute_p50_ms`,
`compute_p95_ms` and `compute_max_ms` beside the total, which is the shape
section 11 asks for: median and range, never one number.

**`compute_max_ms` is not an extra.** The stall that started this was one
triplet in 299, which is the 99.7th percentile, so p95 sails straight past it. A
percentile pair describes the body of a distribution and is blind to precisely
the event that corrupts the mean. It is also half the range section 11 asks for.

Five check constraints, because these are producer properties rather than
workload properties: durations are non negative, p50 does not exceed p95, p95
does not exceed the max, and percentiles cannot be written without
`compute_n`. That last one is hard rule 1's shape applied to the schema, so a
distribution cannot reach a row without its denominator. All columns are
nullable and a handler reporting none of them leaves them null, for the same
reason `compute_s` is null when unreported: a fabricated distribution is worse
than an absent one.

`compute_s` is kept. The total is still the right numerator for what a job cost
and is what `wall_clock_s` is compared against. What it stops being is the
throughput figure.

**Three triggers still read tables under the caller's RLS.**
`frame_set_members_are_immutable_after_freeze` and
`labels_are_immutable_after_freeze` do existence checks that a caller who cannot
see the parent row will read as "not frozen". Neither is currently exploitable,
because the write is refused anyway, but both carry defect 2's shape. Making
them definer changes what they can see and deserves its own decision rather than
being folded into this batch.

---

## Decisions overruled, with their cost

**The database password was echoed into a chat transcript and was not rotated.**
The same password was used for both projects, was supplied in plain text, and
was then echoed back in an encoded form in a summary. The instruction not to
echo secrets is now hard rule 8 in CLAUDE.md, so the mechanism will not repeat.

The cost is recorded rather than absorbed: **the credential protecting both the
main and scratch Postgres instances exists in a conversation log and has not
been changed.** Anyone with that log has write access to the database holding
every measurement this project will produce, including the ability to alter
`eval_runs` rows, which is the exact class of edit the schema forbids the UI
from making. Rotation was declined deliberately and knowingly. The window closes
when the password changes, and until then the RLS guarantees hold against a
browser session but not against the transcript.

---

## Continuous integration

**Green on a clean checkout, first run**, 2026-08-11. Repository published at
`github.com/MichaelYeh507/tt-platform`, branch `main`, commit `f07a3f5`.
Workflow run 31535214109, every step succeeded including
`pip install -r backend/requirements-ci.txt` on a clean ubuntu-latest runner.

That install is the part local verification could not establish. A fresh venv on
this Windows machine shares its pip cache and its wheel availability with the
machine that built the lock file; the runner shares neither, so it is the only
thing that proves `requirements-ci.txt` resolves from PyPI alone with the CUDA
wheels stripped.

Locally, in a CI shaped venv, that same file gives 212 collected, 148 passed,
64 skipped, 0 failed. The runner's per test counts are not recorded here because
reading them needs an authenticated log download, and no number enters this file
that was not measured. The step conclusions were read from the public jobs API.

---

## The 2.2x throughput gap, resolved 2026-08-12

The end to end job recorded 0.580 s/frame where `REPRO-RESULTS.md` section 3
profiled 0.263. Both were run on M1 in the same configuration. The gap decided
every footage budget below, so it was measured before anything was decided.

**It is not the code path. The same job, re-run unchanged, is 2.2x faster.**

| | 2026-08-11 | 2026-08-12 replay |
|---|---|---|
| `wall_clock_s` | 182.609 | **90.423** |
| `compute_s` | 173.481 | **79.684** |
| s per frame | **0.580** | **0.267** |
| detections | 299 | 299 |
| `peak_mem_mb` | 1400.31201171875 | 1400.31201171875 |
| `attempts` | 2 | 1 |

Same video, same frame range, same handler, same worker, same database, same
`config` with no engine flags in it, so both runs used the `float32 + cache`
defaults. `peak_mem_mb` is equal to the last digit, which is the check that the
same model ran at the same input size in the same precision; a configuration
difference between the two runs would have to leave the allocator untouched to
survive it. The replay is within 1.5 percent of the profiled 0.263.

### What was ruled out, and how

`scripts/profile_throughput.py` runs a copy of `detect`'s loop with tuple cache
keys, no `torch.cuda.synchronize`, and every triplet counted from the first, and
asserts against the handler's source that the copy has not drifted. 3000 frames
of video 01, one cold process, 2998 triplets:

| Triplets | n | mean ms | median ms | min | max | SM MHz | temp C |
|---|---|---|---|---|---|---|---|
| 1 | 1 | 944.1 | 944.1 | 944.1 | 944.1 | | |
| 2 | 1 | 362.9 | 362.9 | 362.9 | 362.9 | | |
| 3 to 5 | 3 | 316.7 | 316.8 | 315.3 | 318.0 | | |
| 6 to 10 | 5 | 279.9 | 276.1 | 271.9 | 295.5 | | |
| 11 to 25 | 15 | 277.2 | 274.9 | 266.3 | 296.4 | 1552 | 42.5 |
| 26 to 50 | 25 | 283.1 | 282.6 | 268.7 | 299.1 | 1630 | 45.0 |
| 51 to 100 | 50 | 275.3 | 272.7 | 263.7 | 304.8 | 1775 | 48.2 |
| 101 to 250 | 150 | 270.4 | 270.1 | 255.9 | 311.0 | 1816 | 54.1 |
| 251 to 500 | 250 | 269.4 | 268.2 | 256.4 | 305.5 | 1801 | 59.8 |
| 501 to 1000 | 500 | 269.3 | 268.6 | 253.6 | 296.4 | 1830 | 61.3 |
| **1001 to 1500** | 500 | **582.7** | 265.9 | 228.7 | **128292.2** | 1803 | 62.2 |
| 1501 to 2000 | 500 | 263.9 | 261.5 | 240.8 | 336.2 | 1918 | 64.3 |
| 2001 to 2500 | 500 | 261.7 | 259.6 | 247.1 | 307.9 | 2015 | 65.0 |
| 2501 to 2998 | 498 | 260.6 | 257.9 | 246.6 | 294.8 | 1958 | 65.3 |

**Warmup is 1.0 seconds in total**, not 95. One triplet at 944 ms, one at 363,
three at 317, and steady from the sixth. Over 299 triplets that is 0.003
s/frame, and it cannot produce a 0.317 s/frame difference.

**The cache is hit through the handler's `keys` path.** 5994 hits against 3000
misses, a 66.6 percent hit rate, which is the exact 2 in 3 a three frame sliding
window over a 4 entry LRU predicts. The handler keys on `(source_ref, index)`
and the bench keys on an int; both repeat correctly. The 118 triplet cold run
that preceded this gave 234 hits and 120 misses, the same ratio.

**Thermals do not degrade it.** Temperature rose from 42 C to 65 C across the
run and per triplet time fell monotonically, 275.3 ms in the 51 to 100 bucket
against 260.6 in the last, as the SM clock climbed from 1775 to 1958 MHz. The
laptop is ramping up under sustained load, not throttling.

### What it is

**One triplet took 128.3 seconds.** Its bucket carries 158 s of excess over the
run's median, and the other nine buckets carry essentially none: every bucket
maximum outside it is between 294 and 336 ms against a 265 ms median. Total
`compute_s` for the run was 955.1 s where 2998 triplets at the median is 795.4,
and the difference is that one window.

A stall of that size fits the 2026-08-11 job arithmetically. 299 triplets at the
replay's 0.267 s/frame is 79.8 s against the 173.481 s recorded, leaving 93.8
seconds unaccounted for in a job whose real work is 80.

**It is not the only thing that fits, and the second mechanism was measured a
few hours later. See the power section below.** A bare sum cannot tell one 94
second stall from a run that was uniformly 2.2x slow, which is the entire reason
migration 0003 exists. The specific attribution to a stall is therefore recorded
as consistent rather than as established, and it is not recoverable from the row.

The stall's own cause is not established and is not a property of this code. The
machine produced a far larger one on 2026-08-12, when a 90 second job took over
two hours, and Windows logs Modern Standby transitions three seconds into that
job's claim. Modern Standby is not confirmed as the mechanism: the replay that
produced 0.267 ran inside a window whose last logged transition was an unpaired
506 two minutes earlier, so the event pairs on this machine do not track the
throttled state closely enough to be used as evidence. What is established is
that the stalls exist, that they are large, and that they are outside the
project's code.

### Power source is worth 2.8x, and it is not a stall

Measured 2026-08-12, immediately after migration 0003 shipped, by the columns it
added. A replay job came back at 0.701 s/frame with **p50 789 ms, p95 814 ms,
max 1178 ms**: the max is 1.49x the median, so nothing stalled. The run was
uniformly slow, which the old bare sum could not have distinguished from the
2026-08-11 job at all.

`Win32_Battery.BatteryStatus` was 1, discharging. The same 120 frame profile was
then run on battery against the identical run on AC earlier the same day:

| | On AC | On battery |
|---|---|---|
| ms per triplet after 50 | **261.1** | **724.5** |
| median ms per triplet | 260.2 | 778.3 |
| SM clock, sampled | 1530 to 2070 MHz | 1132 to 1470 MHz |
| GPU power draw | 23.7 to 25.3 W | 13.8 to 17.2 W |
| stalls over 3x median | 0 | 0 |
| GPU peak allocated | 1400 MiB | 1400 MiB |
| cache hit rate | 65.8 % | 66.1 % |

**2.8x, uniform, and entirely in the GPU.** The CPU stages barely move:
preprocess 42.9 to 44.9 ms, assemble 89.5 to 96.8 ms. The stage that waits on
the GPU goes from 95.8 ms to 503.1 ms, 5.2x. Identical peak memory and identical
cache behaviour rule out a different configuration.

Three consequences.

**Every throughput figure in this file is an on AC figure**, including the 0.267
the footage budget uses. A number measured on battery is a number about the
power adapter.

**The first thing the new columns did was distinguish the two failure modes**,
on their first real job, which is what they were added for. A stall shows as a
max far above the median; a throttle shows as the whole distribution shifting
with the max close to the median. The sum shows both as one number.

**A `power_source` column was raised and declined on 2026-08-12.** `jobs` records
`hardware` and `db_region` so a latency number travels with its machine and its
distance, and power state is a 2.8x factor of the same kind. The decision was to
run plugged in from now on and not to add the column.

The cost, recorded rather than absorbed: **nothing in a job row can tell a run
made on battery from one made on AC**, and the two differ by more than any
optimisation in this project has produced. The control is a habit rather than a
schema, so it holds exactly as well as the habit does. What limits the damage is
that the distribution columns make the failure legible after the fact even
though its cause is not recorded: an unplugged run shows as the whole
distribution shifting with `compute_max_ms` close to `compute_p50_ms`, which is
how this one was caught. A row with a p50 near 780 ms on M1 should be read as an
unplugged run and not as a result.

### What follows

**0.263 to 0.267 s/frame is the figure to budget with, on AC power**, reproduced
four times on 2026-08-12 across a 78 triplet run, a 118 triplet cold run, a 2998
triplet run and a real job through the worker. The footage table below uses it
and no longer carries a second column. On battery the same work runs at 0.701,
measured, so the budget assumes the machine is plugged in.

**A per frame figure derived from a `compute_s` sum is not a throughput figure**
until the sum is separated from its tail. This is recorded as open above rather
than fixed here.

### Where the remaining time goes, and one surprise

Stage totals from the same run, wrapped around the engine's own methods. **These
are not synchronised**, so `forward` is kernel launch time and the wait for the
GPU lands in `extract`, which is the first stage to touch the result. They
attribute CPU time between stages and are not a claim about GPU time.

| Stage | ms per triplet | calls per triplet |
|---|---|---|
| preprocess | 49.9 | 3.00 |
| assemble | 90.1 | 1.00 |
| forward + extract | 168.1 | 1.00 |

Decode, which the caller pays and `compute_s` excludes, is 5.1 ms per frame.

**`assemble` is now the largest single CPU stage**, at 90 ms of a 265 ms
triplet. `REPRO-RESULTS.md` section 2 profiled the concatenate at 69.0 ms when
every input was float64; the float32 work halved the bytes flowing into it and
it did not get proportionally cheaper. The 9 channel concatenate and the
contiguous copy in `_assemble` are where the next preprocessing saving is, not
the normalise. Recorded, not acted on: section 3 of `REPRO-RESULTS.md` declined
further preprocessing work on the grounds that clip scale does not need it, and
that reasoning is unchanged.

---

## Phase 2a: table calibration, started 2026-08-12

`src/api/services/calibration.py`, 25 tests in `tests/test_calibration.py`, no
database and no torch except one check that skips without the hub cache.

**Two of the 13 table keypoints are not on the table.** Keypoints 9 and 10 are
the net's top corners, 0.1525 m above the playing surface. A homography maps a
plane to a plane, so only the other 11 may take part in the fit. `COPLANAR` is
derived from the z column rather than written out, so a keypoint added above the
surface cannot quietly join.

**Fitting all 13 costs 12.8 cm.** Measured on a synthetic pinhole camera, worst
case over the 11 surface keypoints, against 4e-7 m for the coplanar fit. Nine of
the 11 are past 6 cm. On a table whose half is 1.37 m that is a tenth of a half,
which moves bounces between placement thirds, and OpenCV returns the matrix
without complaint. This is the failure spec section 12 describes as corrupting
every spatial number while nothing looks wrong, and it is now a test.

The test camera is a real pinhole projection of the real 3D keypoints rather
than a 2D homography applied to 13 points. That distinction is load bearing: had
the fixture been built the second way, the net top corners would satisfy the
model by construction and the trap would be invisible.

**Reprojection residual is asserted at 1e-3 px**, three orders of magnitude
finer than the 2 px tolerance ball detection is evaluated at. Observed is about
4e-5 px, which is 4e-7 m. That floor is OpenCV's least squares DLT rather than
float64 conditioning: the forward projection into metres and the reverse into
pixels carry the same magnitude, so the matrix inversion is not the source.

**Off table points are excluded, never clamped**, and a detection that does not
project at all comes back non finite rather than raising. Projection runs once
per detected frame, so raising would end a job over one bad detection; every
comparison against NaN is False, so `is_on_table` rejects it either way.

**`table_outline_px` is the physical prior that replaces the fitted y band.**
`FAILURE-MODES` section 4a records that 330 to 715 is the observed y range of
correct predictions on the 743 evaluation frames, so any filter carrying it is
reported on its own training data. An outline derived from the calibration is
fitted to nothing.

### Camera pose, and the 7 cm bias it removes

A plane homography is right for a point on the surface and wrong for everything
else, because a point above the plane projects to where its ray meets the plane.
Measured on the synthetic camera: a ball 30 cm over the net lands 1.24 m down
the table and one at 60 cm lands 2.93 m away, off the table entirely.

**Bounce placement was biased by 6 to 8 cm and the correction takes it to zero.**
At contact the ball centre sits one radius, 20 mm, above the surface, and
detection reports the centre. Projecting it as though it were on the surface
displaces it **away from the camera every time**, so it is a bias and averaging
over a rally does not remove it. Against 91 cm placement thirds it is about 8
percent of a cell.

| Contact | Projected onto the surface | Error | Projected at ball radius |
|---|---|---|---|
| (0.0, 0.0) | (0.072, 0.000) | 7.2 cm | exact |
| (1.0, 0.0) | (1.081, 0.000) | 8.1 cm | exact |
| (-1.0, 0.0) | (-0.937, 0.000) | 6.3 cm | exact |
| (1.2, 0.6) | (1.283, 0.605) | 8.3 cm | exact |

**Pose comes from the homography plus an assumed principal point.** Focal length
is solved from the two constraints that the first two columns of `K^-1 G` are
orthonormal. Both are used as a least squares pair, and that is not caution:
each degenerates in a different camera pose. Looking down the length of the
table drives the orthogonality coefficient to 1.5e-04 while the equal length
coefficient is 3.8e+03, and a high oblique view reverses it exactly. Together
they recover focal length to better than 0.001 percent and camera position to
under 0.03 mm across five poses including a long lens.

**Keypoints 9 and 10 pay for themselves.** Barred from the homography for being
off the plane, they are also held out of the pose fit, so reprojecting them is
an independent check rather than a restatement. Measured: 1 px of keypoint noise
gives about 2.5 px of residual and 26 mm of placement error, and assuming a
principal point 300 px wrong gives 9.8 px of residual and 99 mm. The residual is
a readable proxy for the error a caller cares about, at roughly 10 mm per pixel
at this pose.

**The bias is worth correcting because it exceeds the noise.** 70 mm of
systematic displacement against 26 mm of scatter from a pixel of keypoint noise.

**The volume filter is a necessary condition, not a sufficient one.** It tests
whether a pixel's ray passes through a box around the table, which keeps
airborne balls the outline would reject and rejects the lighting rig and the
floor. It cannot reject anything lying along a ray that passes through the
volume: a spectator 4 m past the end line is geometrically indistinguishable
from a ball in play to one camera. Trajectory continuity is the other half and
is not built. **No figure for how much it removes on real footage exists, and
none should be quoted until it is measured.**

---

## Phase 2a: bounce detection, 2026-08-12

`src/api/services/bounce.py`, 31 tests in `tests/test_bounce.py` against
synthetic parabolas with exact contact times. Spec section 12 test 6.

**Built against a 3D trajectory, not image space, which follows the spec's own
Phase 2 order.** Section 13 orders it detection, calibration, uplift, bounce
detection. That is right: a bounce is a fact about height, and in image space a
ball moving away from the camera rises up the frame while descending in the
world, so an extremum in image y conflates two motions. An earlier plan in this
session put bounce detection before uplift; the spec was correct and the plan
was not.

**A contact is a corner, not a smooth minimum**, because the vertical velocity
reverses and loses magnitude. The two free fall branches are therefore fitted
separately and the contact is where they meet. Fitting one parabola through the
minimum rounds the corner off and is measurably late; the test asserts the two
branch fit is at least three times closer.

**"Where they meet" was what this section claimed and not what the code did.
Found and fixed 2026-08-12**, when uplift first fed it a reconstruction. See the
uplift section below for the measurement and the correction to the first
diagnosis.

Recovered on clean synthetic input: contact time to under 4 ms, position to
under 1 cm, restitution to 0.05.

**A bug the synthetic tests caught.** The lowest sample sits at the bottom of the
bounce and can fall on either side of the true contact, so putting it in the
descending fit corrupts that branch about half the time. It lost two of five
contacts. Both branches now exclude it.

**Free fall determines a contact whose own frames are missing**, since two clean
parabolas meet in one place, and the detector recovers it. That is a real
property and it is pinned by a test. It is also a hazard: a gap wide enough to
hide a whole arc would have the same confidence while reporting a bounce that
never happened, and `residual_m` cannot catch it because each branch on its own
is clean. A bracket wider than 6 frames is therefore declined, trading recall
for precision on the same grounds as excluding rather than clamping.

**Off table contacts are reported and flagged, not dropped.** A ball hitting the
floor is an event, and discarding it silently would make the count of contacts
disagree with the count of bounces for a reason nothing recorded.

**`bounces.x_m` said "metres from near-left corner" and the code uses metres
from the table centre. Fixed 2026-08-12** by migration
`0004_coordinate_frame_comments.sql`. Centre origin is upstream's convention, is
what the keypoints use, and makes `side` the sign of x. `0001_init.sql` is
applied to both projects so it was not edited; the frame is stated in column
comments on `bounces.x_m`, `bounces.y_m`, `bounces.side`,
`trajectories.points`, `calibrations.homography` and `calibrations.keypoints`,
which is additive metadata and needs no schema change. Applied to both projects
and read back from `pg_attribute`.

---

## Phase 2a: uplift, 2026-08-12

`src/engines/uplifter.py` for the borrowed model, `src/api/services/uplift.py`
for the windowing, `src/eval/synthetic.py` for the fixtures, 41 tests in
`tests/test_uplift.py`, measurements in `scripts/repro_uplift.py`.

**The model is upstream's and was not rebuilt.** The repository is named for
this component and `torch.hub` exposes it, so building one first would repeat
the mistake Phase 0.5 exists to avoid. `full_pipeline()` is not the entry point
used: it constructs four detectors, two of which exist only to feed the two
detector trajectory filter that is still an open question below, and it runs
table detection that the TTHQ ground truth keypoints make unnecessary. The
uplift model is loaded alone, which leaves the undecided question undecided.

### Contamination: the uplift model has never seen TTHQ

Read from `uplifting/train.py` line 63 and the dataset classes rather than
assumed. The released checkpoints train on the synthetic MuJoCo corpus,
`uplifting/data.py::TableTennisDataset`, which is the only training set.
`RealInferenceDataset` asserts `mode in ('val', 'test')` and `TT3DDataset` reads
an evaluation directory, so both real datasets are evaluation only.

**Hard rule 5 therefore does not tighten, and it does not loosen either.** The
clean corpus is still videos 01, 03 and 10, for the unchanged reason that the
**ball detector** trained on every other annotated video. Uplift consumes those
detections, so it inherits the exclusion whatever its own training set was.

### Their published number cannot be reproduced here, and that is stated rather than worked around

`repro_balldetection.py` reproduces a published PCK because the TTHQ test split
is on this machine. The uplift equivalent is not available: upstream evaluates
on TT3D and TTST, `paths.py` ships `data_path` as the literal string
`<your_data_directory>`, and both dataset classes read from it. So no figure
from their paper is repeated in this project's documents as though it had been
checked here.

What replaced it is a synthetic measurement, and the trade is explicit. It is
stronger in that a generated trajectory has exact 3D ground truth where TTHQ has
none at all, since TTHQ annotates the ball in the image and never in space. It
is weaker in that clean free fall through an exact pinhole camera is not
broadcast footage, and **the gap between the two is unmeasured and must not be
assumed small.**

### The 0.76 m frame question, settled by measurement

The model emits the **floor** frame, the one `uplifting/helper.py::table_points`
is written in, where the playing surface is the plane z = 0.76. The same
prediction scored against the same trajectory written both ways: **29.8 cm mean
against floor frame truth, 97.9 cm against surface frame truth**, n=30. The
difference is the table height. `engines/uplifter.to_surface_frame` subtracts it
and a test fails by about 0.76 m if it stops.

### Accuracy is not uniform, and it tracks the contact

The finding the design rests on. Pooled over 5 poses and 3 fixtures, scored
against exact ground truth, distance measured in frames to the nearest true
contact:

| Frames from contact | n | mean cm | p50 cm | p95 cm | max cm |
|---|---|---|---|---|---|
| 0 to 2 | 80 | **2.7** | 2.3 | 5.6 | 8.1 |
| 3 to 6 | 120 | 5.2 | 3.9 | 15.0 | 27.2 |
| 7 to 12 | 185 | 15.2 | 10.2 | 45.0 | 85.8 |
| 13 or more | 125 | **41.1** | 39.6 | 75.6 | 101.9 |

**It is the contact and not the position in the window.** The same trajectory
sampled so the contact falls at index 20.7, 10.7 and 2.7 of a 30 frame window
gives 2.3, 2.4 and 3.4 cm within four frames of the contact, while the first
four frames of the same three windows give 93.4, 24.7 and 3.2 cm. The accurate
region moves with the contact.

That is what one would expect rather than a defect. One camera does not measure
depth. What pins it is the ball touching a plane whose position is known from
the table; away from a contact the depth comes only from the curvature gravity
puts into the track, which over a few frames is a fraction of a pixel.

**Two consequences.** Bounce placement is asked exactly at a contact and is the
accurate case, which is the good news for Phase 2a. A ball speed averaged over
an arc or an apex height is asked where the reconstruction is weakest, and no
such number should be reported without its own measurement.

### Borrow or build, decided by measuring both

A gravity constrained 3D parabola is six unknowns and every sample gives two
equations, so three samples determine an arc and it is one linear least squares
solve. It was implemented, `src/eval/synthetic.py::fit_gravity_parabola`, and
measured on the same fixture as the model, on the ascending branch after a
contact where one parabola is the whole truth, which is the case most
favourable to it.

| Detection noise | physics fit, mean cm | uplift model, mean cm |
|---|---|---|
| 0 px | **0.0000** | 29.8 |
| 0.5 px | 164.3 | 29.9 |
| 1.0 px | 516.6 | 30.3 |
| 2.0 px | 803.3 | 30.6 |

20 draws per noisy level, 1 at zero because it is deterministic.

**The fit is exact on exact pixels and unusable on realistic ones.** Exactness
at zero noise is a tautology, since the fixture is a gravity parabola and so is
the fitted model, and it is kept for what it does prove: the camera, the frame
conversion and the fixture agree before any learned model is involved. The
collapse is the real result and it is a property of one camera and a short arc
rather than of the implementation. **This is the measured argument for borrowing
the model**, and it is asserted as a test so that a change in conditioning shows
up rather than passing quietly.

### Reprojection is a weak proxy for 3D error

The predicted 3D reprojected onto the pixels it was given, n=30 per pose:

| Pose | reprojection mean px | p95 px | 3D mean cm |
|---|---|---|---|
| side, 10 m, 58 deg | 5.61 | 15.01 | 29.8 |
| oblique, 12 m, 50 deg | 1.89 | 2.80 | 19.0 |
| behind near end, 11 m, 40 deg | 2.16 | 6.12 | 20.9 |
| high side, 14 m, 65 deg | 2.47 | 4.42 | 14.1 |
| low and close, 6 m, 25 deg, outside training | 11.65 | 42.32 | 21.3 |

The model is broadly consistent with its input, at 1.9 to 5.6 px against the
2 px tolerance ball detection is evaluated at. **It does not rank the poses the
way 3D error does**, so reprojection residual is not a usable stand in for
accuracy on real footage, where it is the only check available. Recorded because
the temptation to use it is obvious.

### What upstream's own pipeline raises on

`uplifting/model.py` line 540 accepts a padding mask that is either 0/1 or
-1e9/0 and raises otherwise. A window in which every sample is valid makes the
mask all ones, whose min and max are both 1, satisfying neither branch:

    ValueError: wrong format for masks. Should be 0, 1 or -1e9, 0.

This is reachable through upstream's documented path.
`inference/utils.py::_uplifting_transform` builds `torch.ones` for the mask
whenever a shot has 50 or more valid detections, so `TableTennisPipeline.predict`
raises on any such shot. Our windows are therefore capped at **49**, and a test
asserts upstream raises at 50 so that a future fix upstream shows up as a
failing test rather than as a silently different code path.

### Placing windows on the contacts was built, measured and removed

If accuracy is best near a contact, put each contact at the centre of a window.
A first pass found the contacts and a second re-windowed around them. Over a 200
frame span, n=200 samples per pose:

| Pose | near contact, pass 1 to 2 | whole span, pass 1 to 2 |
|---|---|---|
| side, 10 m, 58 deg | 2.6 to 2.9 cm | 62.8 to 62.5 cm |
| oblique, 12 m, 50 deg | 1.9 to 2.4 cm | 59.5 to 59.5 cm |
| behind near end, 11 m, 40 deg | 1.8 to 2.1 cm | 59.2 to 57.4 cm |

Slightly worse near contacts at all three poses, for the cost of a second full
inference pass. The measurement that motivated it says why in hindsight: what
moves the accurate region is the contact, and position in the window is the
variable already shown not to matter. Removed rather than kept and disabled.
`uplift_span` still takes `anchors`, which is what made the measurement possible.

### Bounce detection on a reconstruction, and the defect it found

Bounce detection had only ever seen exact parabolas. Fed the model's
reconstruction of trajectories whose contacts are known exactly, over 4 poses
and 3 fixtures:

**Before the fix below: 10 of 16 contacts recovered within 3 frames, Wilson
0.386 to 0.815. After it: 16 of 16, Wilson 0.806 to 1.000.** These are numbers
about synthetic trajectories and an exact camera. There is no `eval_runs` row
behind either and neither is a claim about footage.

**All 6 misses were one mechanism.** Every one still had a descend then ascend
turn, so the trajectory shape survived. `bounce._refine` located a contact by
asking when each fitted free fall branch crossed an **absolute** height of
`BALL_RADIUS` = 0.02 m and declined when a branch never reached it.

### The fix, and the correction to the first diagnosis

The contact is now where the two branches **intersect each other**, which is
what `bounce.py`'s own description of a corner always said and what its code did
not do. That change alone recovers all 16.

**The first diagnosis was half wrong and the correction matters.** It was
recorded that the old crossing failed because a reconstruction's heights sit a
few centimetres high. Measured directly against the pre-fix module: a clean
parabola lifted by 5 cm was still found, at every launch height tried, because a
descending branch extrapolated forward keeps falling and reaches any height
below it. What actually defeated the old code was **distorted branch curvature**,
which a reconstruction produces and a clean fixture does not. A constant offset
was never the trigger.

**The second half of the fix is a new check rather than a replacement.** The old
crossing was also described as refusing a trajectory that never touched the
table. It did not: handed an arc turning around 0.5 m up, the pre-fix code
reported a contact, at a plausible time, with a restitution of 0.943. Nothing
asked whether a contact happened near the table. `CONTACT_TOLERANCE_M` now does,
at **one ball diameter, 40 mm**, chosen as a physical bound and not by trying
values against the recovery rate.

**That guard has a cost the old code did not have**, and it is the opposite
direction: a trajectory biased more than 40 mm above the surface now loses its
contacts entirely. Measured headroom is finite. The branches met between 0.0022
and 0.0442 m across the 16 contacts, so the tightest cleared the bound by
**15.8 mm**. Note that this is not the same quantity as the lowest sample, which
ran 0.0218 to 0.0659 m: the branches meet at the corner **about 17 mm below the
lowest sample**, which is why the shallowest cases pass a bound their sampled
minima would not. Misreading those two as the same quantity is what produced an
incorrect prediction that the guard would decline the shallowest contact.
`Bounce.contact_height_m` is now reported so this is watchable rather than a
silent loss of recall.

**Recovery quality, n=16.** Frame offset median 0.14, range 0.01 to 0.49.
Placement median 2.8 cm, range 0.8 to 11.5 cm. That range is not uniform and the
split is the point: the 12 contacts that the old code already found sit at
median 1.9 cm, range 0.8 to 4.1, and the 4 shallow "flat drive" contacts the fix
recovers sit at median 8.5 cm, range 7.0 to 11.5. **The newly recovered contacts
are the least accurate ones**, which is expected, since a shallow bounce gives
both branches the least curvature to fit. Against 91 cm placement thirds all of
them are still well inside one cell.

31 tests in `tests/test_bounce.py`, up from 23. The 23 that existed pass
unchanged, which is the evidence that behaviour on exact input did not move. The
new refusal is checked by mutation: the pre-fix module reports a contact for the
arc turning around 0.5 m up, and widening only `contact_tolerance_m` brings it
back, so the guard is what rejects rather than the fit failing elsewhere.

### The ordering conflict, and how it is resolved

`trajectories.rally_id` is `not null` and references `rallies`, while rally
segmentation is step 5 of Phase 2a and uplift is step 3. No trajectory row can
legally exist yet.

**Resolved by uplift not writing rows.** `uplift_span` is a pure function
returning a `Trajectory` in memory, persistence belongs to the job handler, and
the handler cannot run until a rally exists. The schema is unchanged, no column
was made nullable, and no whole video rally was fabricated to satisfy a foreign
key, which would have put a row that is not a rally into the table rally
segmentation is later measured against.

The upstream contract supports this rather than merely tolerating it.
`TableTennisPipeline.predict` documents its input as "exactly one shot of a
table tennis rally" and the model's sequence length is 50, so the unit it was
trained on is a shot inside a rally. A trajectory that is not inside a rally is
not a thing the model has an opinion about, and `trajectories.rally_id` being
`not null` reads as correct rather than as an obstacle.

### Carried, not claimed

The model also returns a spin vector and `trajectories.spin` exists to hold it.
It is stored unmodified and **never reported as a rate, a score or a
classification**, because nothing here has checked it against anything. It is
not a banned metric under hard rule 2: the TTHQ event annotations carry
`Topspin` and `Backspin` labels, so it is checkable in principle. It is a
Phase 4 question and there is no number for it.

---

## Phase 2 sizing, measured 2026-08-11

Read from the TTHQ event annotations directly. No inference was run to produce
any number in this section.

**Rally density: median 730 frames between rally starts**, n=107 begin-to-begin
gaps across the annotated corpus, which is 14.6 seconds of 50fps footage per
rally.

**That median must not be used to size footage, and it was. Corrected
2026-08-12.** The gap distribution is strongly skewed: median 730, **mean 1718**,
p90 4689, max 16418. Rallies arrive in bursts separated by timeouts, replays,
towel breaks and between-game intervals. Footage required is a sum over gaps and
therefore tracks the mean, not the median, and the two differ by 2.35x.

The figure to plan with is the whole corpus divided by what it contains:
**201,676 annotated frames holding 123 rally starts, so 1640 frames per rally**,
32.8 seconds of 50fps footage. That is 67.2 minutes of annotated footage in
total, which is itself a useful bound: the entire TTHQ event corpus is about an
hour of video.

**Rally duration: median 105 frames**, n=117 pairs, 2.1 seconds; mean 185. This
replaces the median 130 at n=62 recorded on 2026-08-11, which could not be
reproduced from the annotations. Five of the 117 spans exceed 500 frames and the
longest is 2852, which at 57 seconds is not a rally; those are begins closed on
a much later end after their own end was missed, and they inflate the mean.

Footage required to accumulate rally boundaries, at 1640 frames per rally:

| Target | Boundaries | Frames | Footage | GPU hours at 0.267 s/frame, on AC |
|---|---|---|---|---|
| `rally_boundary_recall` gate | 100 | 164,000 | 54.7 min | 12.2 |
| Phase 3 target | 200 | 328,000 | 109.3 min | 24.3 |

This table reads a boundary as a rally, which is the reading still open below.
The rows it replaces said 24.3 and 48.7 minutes, understating footage by 2.25x
because they used the median gap.

The 0.580 s/frame column that stood here was removed on 2026-08-12. It came
from a job whose `compute_s` had a machine stall summed into it, and the figure
did not reproduce; see the section above. These GPU hours are inference over
every frame of the footage, which is the number to beat rather than the number
to plan with, since detection only inside rally spans is a 9.3x saving and is
available once boundaries are labeled.

Three consequences.

**Clips, not full matches.** Phase 2's exit condition names "a video", singular,
and one clip satisfies it. Full matches are not required and are not affordable
at the measured throughput.

**Rallies are 10.7 percent of broadcast footage**, 21,655 rally frames inside
201,676 annotated frames, counted directly rather than inferred from two
medians. The rest is replays, crowd shots, serve preparation and dead time.
Running detection only inside rally spans is a **9.3x saving**, far larger than
anything left in preprocessing and larger than the 5.6x this file previously
recorded, which came from dividing the median span by the median gap. It is only
available once boundaries are known, and labeling boundaries is a human watching
video with no GPU involved. That argues for splitting Phase 2 into proving the
pipeline on one clip, and running it at volume after Phase 3, rather than
reordering the phases. The correction strengthens that argument: full corpus
detection is now 24.3 GPU hours where rally-only detection is 2.6.

**The corpus binds harder than the compute.** The entire annotated TTHQ corpus
holds **123 `Begin` events and 136 `End` events**, in total, not per video, over
19 videos. The currently fetched heads hold **16 rally starts** across videos
01, 03 and 10. `fetch.py --split test` pulls heads by design, which was correct
for the 743 frame reproduction and is not sufficient for Phase 3 or Phase 4.
Whole cuts will be needed for at least some videos.

**Corrected 2026-08-12, from 124 and 137.** The earlier count globbed
`*_events.csv` in the annotation directory, which includes
`old_10_cut_events.csv`, a superseded copy of video 10 carrying one `Begin` and
one `End`. Counting it adds a rally that does not exist and double counts one
that does. `Begin SloMo`, `Begin Cut` and their `End` counterparts are separate
event types and were correctly excluded by both counts.

**`Begin` and `End` do not pair up, and the shortfall is not small.** Walking
each video's events in frame order and closing a `Begin` on the next `End` gives
**117 clean pairs** from 123 begins and 136 ends: 6 begins with no end, 19 ends
with no begin. Eleven of the 19 videos are affected, and video 09 alone has 4
ends with no begin against 8 begins. These are rallies whose start falls before the
cut or is cut away to a replay, so a corpus of 123 annotated rally starts is not
a corpus of 123 usable rally spans.

That also does not reconcile with the **n=62 begin/end pairs** the rally
duration median above was computed over. 117 pairs exist by the walk described
here, and the duration median over them is 105 frames rather than 130. The
n=62 figure and its 130 frame median are withdrawn. The 730 frame density
figure at n=107 reproduces exactly, being begin to begin.

**Contamination cuts the annotated corpus to a fifth, and this is the binding
constraint.** `dataset.py` line 311 sets `val_test_vids = [1, 3, 10]`, so the
ball detector was trained on **every annotated video except 01, 03 and 10**.
Hard rule 5 excludes train footage from evaluation, and a rally boundary
detector that consumes ball detections inherits that exclusion, because
detections on footage the detector trained on are optimistic and any rate
computed from them is optimistic by an unmeasured amount.

What survives the guard:

| | All 19 annotated videos | Videos 01, 03, 10 only |
|---|---|---|
| `Begin` events | 123 | **28** |
| `End` events | 136 | **30** |
| Paired spans | 117 | **27** |
| Boundary events, begins plus ends | 259 | **58** |

**58 clean boundary events against a seeded gate of 100.** Neither reading of
"boundary" reaches the gate from TTHQ's annotations, let alone the Phase 3
target of 200. The annotations are not the source of Phase 3 ground truth; they
are at most a check on it.

This is not as bad as it looks, and the reason is in `video_list.txt`.
Entry 01 is `ffmpeg -ss 00:00:00 -to 00:10:00` over a full match on YouTube, so
the annotated cut is the first ten minutes of a much longer source. Footage
beyond the cut, from sources 01, 03 and 10, is outside the detector's training
set for the same reason the cut is, and is bounded by match length rather than
by TTHQ. Spec section 11 asks for "200+ boundaries across 3+ videos", and three
is exactly how many clean sources exist.

**Decided 2026-08-12: a boundary is one event, a start or an end.** Section 11
asks for "median boundary offset in frames", computed per boundary point, and
the gates are named `rally_boundary_recall` and `rally_boundary_precision`
rather than `rally_recall`. 200 boundaries is therefore about 100 rallies, which
at 1640 frames per rally is 164,000 frames and 54.7 minutes of footage. Now hard
rule 10 in `CLAUDE.md`, recorded in section 11 of the spec.

The cost of this reading, stated rather than absorbed: a start and its end share
failure modes, so 259 events across 117 rallies are not 259 independent trials
and a pooled Wilson interval overstates the evidence. Handled by reporting per
rally alongside the pooled figure, not by redefining the unit.

**Decided 2026-08-12: Phase 3 footage comes from longer cuts of sources 01, 03
and 10.** They are the only annotated videos outside the detector's training
set, `video_list.txt` cuts them at ten minutes from full matches, and footage
past the cut is clean for the same reason the cut is. `fetch.py` needs a longer
cut mode; today it pulls heads.

---

## Not done, and why

**`requirements.txt` carries three lines that will not resolve from PyPI.**
`torch`, `torchvision` and `torchaudio` are pinned at `+cu124` local version
tags. The file says so and gives the `--index-url` command. `requirements-ci.txt`
has those three stripped, which is the only difference between the two.
