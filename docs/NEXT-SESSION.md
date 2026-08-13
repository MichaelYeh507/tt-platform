# Handoff prompt for the next session

Copy everything below the line into a fresh session. Delete this file when the
phase closes; it describes one moment and will go stale like every other status
document in this repo.

---

Continuing the table tennis broadcast analysis platform. Repo is at
C:\dev\tt-platform on Windows, published at github.com/MichaelYeh507/tt-platform.

Read docs/PROJECT-STATE.md first, and its "Resume here" section before the rest.
It is current as of 2026-08-13 and is the single current-state document. CLAUDE.md
is the operating contract and gives the precedence order when documents disagree.
Migrations are what actually runs.

RUN COMMANDS WITH THE VENV. `python fetch.py` against the system interpreter
fails at the first import with ModuleNotFoundError: No module named 'psycopg',
which reads like a missing dependency rather than the wrong interpreter. Either
activate .\.venv\Scripts\Activate.ps1 from backend\, or call
backend\.venv\Scripts\python.exe directly. This cost real time last session.

WHERE IT STANDS

Phase 3 is in progress and is the only irreplaceable work in the project. The
tool, the API and the footage are all done. What is left is a human marking
rally boundaries, and the exit condition is 200 boundaries at 150+ per hour with
the set frozen.

11 labels exist in one open internal set called "rally boundaries": 4 complete
rallies, 1 replay span, and one start with no end. 278,073 labelable frames are
fetched, re-encoded and registered across 11 videos, all owned by the labeler's
profile, worth 288 boundaries at the pessimistic density and 356 at the
optimistic. 630 tests pass, 0 failed, 0 skipped.

eval_runs is empty, frame_sets is empty, and src/eval/harness.py does not exist.
claim_gates is seeded with 5 rows and must not be edited.

START HERE

Support the labeling and do not get ahead of it. Phase 4 cannot start until the
set is frozen, and CLAUDE.md says do not start a phase before the previous exit
condition holds. Concretely, in order:

1. Ask what is impeding labeling and fix that. The transport was rebuilt last
   session as a shuttle and the tool now has undo, replay and let marks, but it
   has had about twenty minutes of real use and that is not much.

2. Seed the Phase 4 match tolerance, which is the one Phase 4 decision that
   should be made now rather than later. Recall and precision need a rule for
   when a produced boundary counts as matching a labeled one.
   scripts/segment_clip.py says so in terms: a recall "needs a matching rule
   fixed in advance and a denominator that includes the boundaries nothing
   matched, which is Phase 4's job". Hard rule 3's reasoning applies to it
   exactly as to a claim_gates threshold, so the honest moment to fix it is now,
   while no result exists to tune it against. Raise it, argue it from the
   footage rather than from a result, and record it before anything is measured.

3. Only once the set is frozen: the frozen frame_set, then the harness.

THE TRAP THAT MATTERS MOST HERE

The protocol is fixed and recorded on the label set itself, which is what spec
section 8 asks for. Do not reopen it mid-set and do not let it drift. A start is
the racket contact that serves the ball into play. An end is the last contact
the ball makes with a racket or the table. A replay is not a rally, is marked
with R, and never reaches the gate. A service let is a rally, is marked with N,
and does count. Ambiguity is flagged with A rather than guessed.

Second trap: labels must come from footage past the head clips. The first 7,851
frames of 01, 871 of 03 and 6,301 of 10 are rally segmentation's development set.
The API refuses those frames with a 422, so this is enforced rather than trusted,
but do not weaken that check to make something convenient.

Third trap, from hard rule 6 and its reasoning: the labeling UI does not render
model predictions, and GET /label-sets hides external sets by default so the
labeler cannot see TTHQ's boundaries on footage they are about to label. Both
are defaults rather than filters somebody remembers to pass. Keep them that way.

DECIDED, DO NOT REOPEN

A boundary is one event, a start or an end, so 200 boundaries is about 100
rallies; hard rule 10. The rally start is the racket contact, matching TTHQ,
decided after measuring that their Begin sits a median of 7 frames before the
first bounce where a toss release predicts 23 and a strike 5; the rules-correct
toss release was chosen first and reversed, because the segmenter fires at the
toss and labeling there would have made its boundary offset look good for a
reason about the definition. Replays are marked but never gated, because there
is one calibration per video and a replay is a different camera. A label can be
removed while its set is open, which reads spec section 8's "append-only" as
"immutable once frozen"; the delete is refused the moment a set is frozen.
Entry 301 is a fourth clean source and its cleanliness argument is that the ball
detector never trained on it.

The 150 per hour throughput target is a number to MEASURE, not to assert. It
does not go in any document until it has been measured on a real human.

TRAPS CARRIED FORWARD

The set has a start at frame 11249 of source 01, the same frame as the preceding
end, which is almost certainly a double tap of K. Ask before removing it; it is
the labeler's to judge.

Uplift's heights on broadcast footage are 5 to 72 cm out at annotated contacts,
which is the largest open question going into Phase 4; do not widen
CONTACT_TOLERANCE_M, it is a physical bound. There is still no shot change
signal, so the segmenter cannot tell a replay from live play, and replays are
7.6 percent of annotated frames against 7.5 percent for rallies. Two
immutability triggers still read under the caller's RLS. The database password
is unrotated by a deliberate recorded decision. MIN_SPAN_FRAMES has a physics
argument for being twice its value and was deliberately not raised.

A range fetch is a different video with its own source_ref, because its frame 0
is not the cut's frame 0, and its sidecar records the frame count a refetch has
to reproduce. Do not delete NN_full.mp4 from the data directory: asking the
server for a range directly fails repeatedly on this network, which is why the
whole source is kept.

DO NOT BUILD THE DASHBOARD

Phase 3 before Phase 5 is deliberate. A Next.js app exists now, which is not
permission to build the analytics surface. Spec section 9 lists eleven routes
and only /dashboard/label is built. If the two look like one job, say so rather
than absorbing Phase 5 into this one.

TESTS

Write them alongside the code. Never adjust an assertion to match an
implementation: fix the fixture, and prove which mechanism made a test pass by
reverting the fix and watching it fail. That mutation check found real things
last session, including that the API's RLS tests pass for the wrong reason if
the role switch is removed, which fails silently open rather than erroring.

RULES IN PLAY

No number in any document before it is measured, and every rate carries a
denominator. Never invent a metric. Never echo a secret, including in commit
messages. Give me a one-line commit message plus the staging command and I run
the commit myself. Raise rather than silently do, and push back on weak
reasoning; two of my confident claims last session were wrong and were caught by
measuring rather than reasoning.
