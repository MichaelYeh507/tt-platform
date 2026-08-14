# Handoff prompt for the next session

Copy everything below the line into a fresh session. Delete this file when the
phase closes; it describes one moment and will go stale like every other status
document in this repo.

Rewritten 2026-08-14 when Phase 4 closed. The version it replaces described a
world with an empty `eval_runs` and no harness.

---

Continuing the table tennis broadcast analysis platform. Repo is at
C:\dev\tt-platform on Windows, published at github.com/MichaelYeh507/tt-platform.

Read docs/PROJECT-STATE.md first, and its "Resume here" section before the rest.
It is current as of 2026-08-14 and is the single current-state document. CLAUDE.md
is the operating contract and gives the precedence order when documents disagree.
Migrations are what actually runs.

RUN COMMANDS WITH THE VENV. `python fetch.py` against the system interpreter
fails at the first import with ModuleNotFoundError: No module named 'psycopg',
which reads like a missing dependency rather than the wrong interpreter. Either
activate .\.venv\Scripts\Activate.ps1 from backend\, or call
backend\.venv\Scripts\python.exe directly. Most scripts also need TTHQ_ANN_DIR.

AND CHECK THE RUNNING SERVER BEFORE BELIEVING A BACKEND FIX LANDED. The API was
found serving twelve hour old code under the system interpreter with no
--reload, which cost a round trip of "I fixed it" followed by "it still fails".
`curl` the behaviour you just changed before debugging anything else.

WHERE IT STANDS

Phases 0, 0.5, 1, 2a, 3, 2b and 4 are all closed. **Phase 5 is next and none of
it exists** beyond /dashboard/label. 816 tests pass, 0 failed, 0 skipped.

**Phase 4 closed 2026-08-14 and this project now has rates.** `eval_runs` holds
54 rows where it held zero.

| Metric | Value | 95 percent interval | n |
|---|---|---|---|
| rally_boundary_recall | 0.465 | 0.397 to 0.534 | 93 / 200 |
| rally_boundary_precision | 0.195 | 0.162 to 0.233 | 93 / 476 |
| rally_boundary_median_offset_frames | +12.0 | 8 to 15 | 93 |

Both seeded gates ask for 100 and both denominators clear it. The evaluation
frame set is frozen at 78,953 frames over the five examined extents, digest
e3a56baa...9b33, and the database digest agrees with src/eval/frame_set.py.

THREE THINGS THAT CONSTRAIN HOW THOSE NUMBERS MAY BE QUOTED

1. **Recall is a joint test and cannot be split.** The segmenter opens spans a
   median 18 frames early and closes them 15 late, and both offsets are the size
   of a definitional gap this project recorded **before** the run: the start
   protocol was settled against a named failure mode of "a median near -18 at 50
   fps, the flight time of a legal toss", and the TTHQ check found our ends a
   median 15 frames earlier than theirs by definition. So 0.465 measures whether
   the segmenter found the rally **and** whether it agrees about the instant.
   Never quote it as the first alone. Two numbers agreeing is consistency, not
   mechanism, and nothing shows the segmenter triggers on a toss.

2. **Precision is bounded at 0.420 by over production.** 476 productions against
   200 labels caps it whatever the placement, and it reached 46.5 percent of that
   ceiling. The cap is the missing shot change signal. Improving placement cannot
   move it.

3. **Video 03 carries 40 percent of the label set and returns the worst recall**,
   0.263, with zero of its 40 rallies matched on both boundaries. The cause is
   span length, not detection: 36 of its 40 labeled rallies sit wholly inside a
   produced span. The pooled figure is weighted toward the source the segmenter
   handles worst, so 0.465 is not a per source expectation.

Per rally, 23 of 100 rallies had both boundaries found and 47 had exactly one.
Hard rule 10 is why that is reported: a start and its end are not independent
draws and the pooled interval overstates the evidence on its own.

START HERE

Phase 5: analytics and the frontend. Spec section 9 lists eleven routes and only
/dashboard/label is built. The exit condition is that a stranger loads a match
and sees gated analytics.

**The gating is the point, not the charts.** Every rate the API returns comes
from an eval_runs row with a denominator and a Wilson interval, or comes back as
{gated: true, have: n, need: m} against claim_gates. There is no third option and
a property test enforces it. Three of the five seeded gates have nothing behind
them at all: bounce_placement_rate, stroke_side_accuracy and ball_detection_rate
have no labels, so those surfaces are gated by construction and must render as
gated rather than be left out.

**The median offset row is not a proportion.** ci_method is 'order_statistic',
numerator is null, and config.unit is 'frames'. Anything rendering eval_runs has
to read ci_method rather than assume Wilson, or it will format 12.0 frames as
1200 percent.

**Per source and per kind rows exist and every one is below the gate of 100.**
That is the gate working. Do not surface a stratum by bypassing it.

DO NOT REOPEN THESE

The match tolerance. Seeded 2026-08-13 while eval_runs was empty and the harness
did not exist, applied unchanged: same kind, within 0.6 s, one to one nearest
first. Any figure recomputed under a different value has to be restated or
withdrawn rather than quietly replaced.

The five examined extents and the frozen frame set built from them. 301@1200-1800
stops at frame 9,971 of 30,000 because labeling stopped when the 200th boundary
landed, which helps precision and is recorded rather than hidden.

The labeling throughput waiver, and the frozen label set. No second label set.

THE OPEN QUESTION PHASE 4 RAISED AND DID NOT ANSWER

The measurement cannot separate finding a rally from agreeing about its instant.
Three routes exist and none is available unilaterally: re-centring the tolerance
turns a seeded threshold into a dial; restating the protocol needs relabeling
against a frozen set; a second seeded metric carrying an offset correction is
legitimate but has to be seeded before anyone has seen what it would give, which
is no longer true of anything now measured. **This belongs to the project owner.**

STILL OPEN, UNCHANGED

Uplift's heights on real broadcast footage are 5 to 72 cm out at annotated
contacts, against 2.7 cm on synthetic input, and Phase 4 measured nothing about
them because rally boundaries were the only labeled ground truth. It is now the
largest open question with no measurement attached. Do not widen
CONTACT_TOLERANCE_M; it is a physical bound and widening it to recover a count is
the thing this project exists to not do.

There is still no shot change signal, so the segmenter cannot tell a replay from
live play. Two immutability triggers still read under the caller's RLS. The
database password is unrotated by a deliberate recorded decision.

IF ANYTHING TOUCHES THE GPU

Run plugged in. On battery the same work runs at 0.701 s/frame against 0.267 on
AC, a uniform 2.8x entirely in the GPU, and nothing in a job row records which it
was. An unplugged run is recoverable after the fact only from the distribution
columns: the whole distribution shifts with compute_max_ms close to
compute_p50_ms, and a p50 near 780 ms on this machine is an unplugged run rather
than a result. This machine also stalls, three times observed, once for 128
seconds inside a single triplet. The cause is outside this project's code.

The footage is not in the repo and never should be. Annotations and about 13 GB
of video live in C:\dev\tt-platform-data; ffmpeg needs FFMPEG_DIR set; do not
delete the _full.mp4 archives, because every range was cut from them locally and
re-fetching ranges from the network failed repeatedly.

TESTS

Write them alongside the code. Never adjust an assertion to make a test pass:
fix the fixture, and prove which mechanism made it pass by reverting the fix and
watching it fail. Phase 4 ran 26 mutants and two of them found real defects
rather than confirming a fix: a source guard that could never fire because the
caller already partitioned by source, and a determinism test whose fixture
contained no tie for the tie break to decide.

One class of defect this suite is structurally unable to see, now found five
times: nothing executes the thing. A column name in a query no test ran. A code
path no test reached. A resume rule older than the rows it claimed to cover. A
route fully tested through TestClient, which sends no CORS preflight, and
therefore impossible for a browser to call. And generate_series(%s, %s), which
raises AmbiguousFunction because psycopg sends a small int as int2, caught only
because a test executed the statement. If a capability is reached through the
product rather than through pytest, exercise it that way at least once.

RULES IN PLAY

No number in any document before it is measured, and no rate without a
denominator and a Wilson interval or the gated shape. Never invent a metric.
Never echo a secret, including in commit messages. Give me a one line commit
message plus the staging command and I run the commit myself. Raise rather than
silently do, and push back on weak reasoning: several confident calls in this
project were wrong and were caught by measuring rather than by reasoning.
