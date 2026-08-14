# Handoff prompt for the next session

Copy everything below the line into a fresh session. Delete this file when the
phase closes; it describes one moment and will go stale like every other status
document in this repo.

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
backend\.venv\Scripts\python.exe directly.

AND CHECK THE RUNNING SERVER BEFORE BELIEVING A BACKEND FIX LANDED. The API was
found serving twelve hour old code under the system interpreter with no
--reload, which cost a round trip of "I fixed it" followed by "it still fails".
`curl` the behaviour you just changed before debugging anything else.

WHERE IT STANDS

Phase 3's labeling is done. The set is frozen, 2026-08-14T00:51:14Z, holding 240
labels of which 200 are rally boundaries and 40 are replay marks, across 5
sources and 4 distinct matches. 100 rally spans and 20 replay spans, every one
paired, no duplicate frames, no unclosed spans, no ambiguous marks, checked per
source. Immutability was proven rather than assumed: after freezing, an insert
and a delete were each refused by the trigger and the count re-read.

640 tests pass, 0 failed, 0 skipped. eval_runs is empty, frame_sets is empty,
src/eval/harness.py does not exist, and claim_gates is seeded with 5 rows and
must not be edited.

**Phase 3 is closed, 2026-08-14.** Two of its three exit conditions were met
outright. The third, throughput, was measured as a distribution rather than
sampled at three cut points, came out at **138.2 boundaries/hr post-fix and 129.6
over all 200** at the plateau the data itself picks out, and was therefore
**missed**. The project owner waived it so 2b could start. Do not reopen it: the
set is frozen, no further work can move the figure, and the waiver and its cost
are recorded in PROJECT-STATE.md. If you ever quote a labeling rate, quote the
11 second median between marks, which needs no idle cut, or attach the cut.

START HERE

1. **Phase 2b pass one is done, 2026-08-14.** `detect` and `rally` across all
   five examined extents: **78,943 detections over 78,948 frames in 5.89 GPU
   hours**, against a 5.86 estimate. All on AC, p50 between 239.0 and 292.0 ms,
   no stall. The segmenter produced **238 spans where 100 were labeled**, which
   is a shape check and not precision; no matching, no tolerance, no `eval_runs`
   row. Run it again with `python scripts/run_2b.py --kinds detect rally` and it
   will skip everything, which is how you check nothing regressed.

   **Pass two is done too, so Phase 2b is closed.** 242 rallies, 242
   trajectories, 167 bounces. 146 trajectories yielded no bounce, which is
   mostly the segmenter's over production rather than uplift: spans overlapping
   a labeled rally yield a bounce 65 of 93 times, spans that do not, 31 of 149.
   Do not read the 60 percent as a reconstruction failure. Uplift's 5 to 72 cm
   remains open and unmeasured at volume.

   **Next is Phase 4**, which is where all of this becomes numbers. Nothing in
   `eval_runs` yet and `src/eval/harness.py` still does not exist.

   **That blocker is closed, 2026-08-14.** Source 301 had no table keypoints of
   any kind and `rally.py` cannot run without a pose. Thirteen were hand labeled
   on frame 5,870 and passed all four checks: 2.06 px median coplanar
   reprojection and 11.56 px on the held out net tops, against TTHQ's own 1.49 to
   2.16 and 3.17 to 5.49. `301@1200-1800` reuses them, verified by drawing them
   onto three of its rally spans. Both files are in `backend/corpus/keypoints/`
   with `origin=manual` and are **not** in the TTHQ archive. All five extents are
   now calibratable, so nothing is dropped.

2. Then Phase 4. Two of its inputs are already fixed and must not be re-opened:
   the match tolerance, seeded before any result existed, and the five examined
   extents that the frozen frame set has to be built from.

BEFORE RUNNING ANYTHING ON THE GPU

Phase 2b is the first sustained inference since 2026-08-12 and three measured
facts about this machine decide whether its numbers mean anything.

Run plugged in. On battery the same work runs at 0.701 s/frame against 0.267 on
AC, a uniform 2.8x entirely in the GPU, and nothing in a job row records which
it was. A `power_source` column was proposed and declined, so the control is a
habit. What makes it recoverable after the fact is the distribution columns: an
unplugged run shows the whole distribution shifted with `compute_max_ms` close to
`compute_p50_ms`, and a p50 near 780 ms on this machine is an unplugged run
rather than a result.

This machine also stalls, three times observed, once for 128 seconds inside a
single triplet and once turning a 90 second job into over two hours. The cause is
outside this project's code and is not established. It is why `compute_s` is
never the throughput figure on its own: `compute_p50_ms`, `compute_p95_ms` and
`compute_max_ms` exist so a stall reads as a max far above the median and a
throttle reads as the whole distribution moving.

The footage is not in the repo and never should be. Annotations and about 13 GB
of video live in C:\dev\tt-platform-data; ffmpeg needs FFMPEG_DIR set; do not
delete the _full.mp4 archives, because every range was cut from them locally and
re-fetching ranges from the network failed repeatedly.

Budget: detection over every frame of the corpus is 24.3 GPU hours, against 2.6
restricted to labeled rally spans. That 9.3x is the whole reason 2b sits after
Phase 3.

WHAT PHASE 4 INHERITS, ALREADY DECIDED

The match tolerance is seeded and fixed, not provisional. A produced boundary
matches a labeled one when it is the same kind, within 0.6 s (30 frames at 50
fps, 18 at 30), assigned one to one nearest first. It was set while eval_runs
was empty and src/eval/harness.py did not exist, which is the property that
makes it a threshold rather than a dial. The same kind clause is load bearing
and was measured: the smallest gap between adjacent boundaries of any kind is 32
frames, so kind blind matching at 30 is ambiguous on 4 of 43 pairs, while the
nearest same kind neighbour is 398 frames. If it ever changes, both values and
the reason go in PROJECT-STATE.md and prior figures are restated or withdrawn.

The frozen frame set is built from five examined extents, not five whole
sources. Four sources were labeled end to end; 301@1200-1800 stops at frame
9,971 of 30,000 because labeling stopped the moment the 200th boundary landed.
Precision's denominator is what the segmenter produced inside footage a human
actually watched, and a production in unwatched footage is not a false positive.
Ending an extent at the last mark is not neutral, it helps precision, and that
is recorded rather than hidden.

Report per source as well as per rally. Hard rule 10 already requires per rally
because a start and its end are not independent draws. Per source is new, and
the reason is in the next section.

THREE FINDINGS THAT CONSTRAIN HOW PHASE 4 IS READ

Our rally end differs from TTHQ's by a median 15 frames, n=12, range -26 to -4.
This project marks an end at the last contact with a racket or the table; theirs
looks like where the ball goes dead, about 0.3 s of flight later. Starts agree
exactly, median 0.0 over n=12, which settles by measurement the decision to mark
a start at the racket contact rather than the toss release. Nothing may compare
this project's end offsets against a TTHQ derived figure without subtracting the
15 frames. Not correctable and not a defect: the set is frozen, the protocol was
fixed in advance, and Phase 4's ground truth is these labels.

Source 01 cuts between a close up and the wide angle at the moment the serve is
struck, which is the exact frame the start protocol names. 03 holds one camera.
So 01's starts are suspected late, and the segmenter's offsets are predicted to
be worse on 01 than on 03. That prediction is on record before anything is run,
which is worth much more than saying it afterwards.

Uplift's heights on real broadcast footage are 5 to 72 cm out at annotated
contacts, against 2.7 cm on synthetic input. It cost 11 of 14 bounces on the
three rallies the pipeline has produced. This is the largest open question going
into Phase 4. Do not widen CONTACT_TOLERANCE_M; it is a physical bound and
widening it to recover a count is the thing this project exists to not do.

DO NOT BUILD THE DASHBOARD

Spec section 9 lists eleven routes and only /dashboard/label is built. Phase 5
comes after Phase 4. If a task seems to need the analytics surface, say so
rather than absorbing Phase 5 into another phase.

TESTS

Write them alongside the code. Never adjust an assertion to make a test pass:
fix the fixture, and prove which mechanism made it pass by reverting the fix and
watching it fail. That mutation check found real things in this project and did
so again on 2026-08-13.

One class of defect this suite is structurally unable to see, found the hard
way: TestClient calls the app directly and sends no CORS preflight, so a route
can be fully tested and still be impossible for the browser to call. DELETE was
in that state for the whole of the labeling build. If a capability is reached
through the product rather than through pytest, exercise it that way at least
once.

RULES IN PLAY

No number in any document before it is measured, and no rate without a
denominator. Never invent a metric. Never echo a secret, including in commit
messages. Give me a one line commit message plus the staging command and I run
the commit myself. Raise rather than silently do, and push back on weak
reasoning: several confident calls in this project were wrong and were caught by
measuring rather than by reasoning.
