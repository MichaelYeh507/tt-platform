# Project State

Where the build actually is. Every number here was measured in the session
dated beside it, on machine **M1** (`RTX 4060 Laptop GPU, 8188 MiB, Windows 11`),
and carries its denominator. Nothing is projected, rounded up, or carried over
from a document that did not measure it.

New in this file as of 2026-08-11: the whole file. It did not exist before, and
the state it records lived in chat transcripts, which is the reason it now does
not.

---

## Phase status

| Phase | State |
|---|---|
| 0 unblock | Closed |
| 0.5 reproduction | Closed. PCK reproduced, preprocessing at 1.71x, failure modes characterised |
| 1 foundation | **Closed 2026-08-11.** Both exit conditions met, below |
| 2 pipeline | Not started |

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

`0001_init.sql` then `0002_rls.sql`, by name and never by globbing, so
`0000_local_auth_shim.sql` cannot be picked up.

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

**212 collected. 212 passed, 0 failed, 0 skipped** against the scratch project,
with `TEST_DATABASE_URL` and `TTHQ_ANN_DIR` both set. Repeated across two
consecutive drop and recreate cycles with identical results, which is what
proves the migration restores the grants the schema drop removes.

**On a CI shaped environment, 212 collected, 148 passed, 64 skipped, 0 failed.**
That is `requirements-ci.txt` installed into a fresh venv with no torch, no
database and no annotation archive. Skips say why rather than vanishing.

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

**The worker's main connection is not resilient to the pooler closing it.**
`loop()` holds one connection across jobs and idle polls. Observed once: after a
job finished, continued idle polling ended in
`OperationalError: server closed the connection unexpectedly`. Nothing was lost,
because an expired claim is requeued, but the deployed shape is a process that
polls forever and this will end it. Not fixed in this pass.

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

## Not done, and why

**`requirements.txt` carries three lines that will not resolve from PyPI.**
`torch`, `torchvision` and `torchaudio` are pinned at `+cu124` local version
tags. The file says so and gives the `--index-url` command. `requirements-ci.txt`
has those three stripped, which is the only difference between the two.
