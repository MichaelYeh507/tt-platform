# Handoff prompt for the next session

Copy everything below the line into a fresh session. Delete this file when the
phase closes; it describes one moment and will go stale like every other status
document in this repo.

Rewritten 2026-08-14 when Phase 4 closed and the README was written. The version
it replaces described a world with an empty `eval_runs` and no harness.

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

Phases 0, 0.5, 1, 2a, 3, 2b, 4 and 5 are all closed. **Phase 6, publish, is
next.** 904 backend tests and 30 frontend tests pass, 0 failed, 0 skipped.

All ten spec section 9 surfaces are built as of 2026-08-14. What Phase 6 needs
from them is a demo GIF, which ENGINEERING-STANDARDS calls non-negotiable and
which now has nine working surfaces to record rather than one.

Phase 4 closed 2026-08-14 and produced the first rates in the project.
`eval_runs` holds 54 rows where it held zero.

| Metric | Value | 95 percent interval | n |
|---|---|---|---|
| rally_boundary_recall | 0.465 | 0.397 to 0.534 | 93 / 200 |
| rally_boundary_precision | 0.195 | 0.162 to 0.233 | 93 / 476 |
| rally_boundary_median_offset_frames | +12.0 | 8 to 15 | 93 |

Both seeded gates ask for 100 and both denominators clear it. The evaluation
frame set is frozen at 78,953 frames over the five examined extents, digest
e3a56baa...9b33, and the database digest agrees with src/eval/frame_set.py.

A root README now exists, written 2026-08-14. It was absent until then because
hard rule 9 forbids writing a result before the measurement exists, and none did.
Every figure in it is read from a measurement already in docs/. **It is missing
one thing on purpose: the demo GIF ENGINEERING-STANDARDS calls non-negotiable.**
That needs a screen recording of the labeling tool, which is the only working
product surface, and nobody has made one. Do not add a placeholder for it.

FOUR THINGS THAT CONSTRAIN HOW THOSE NUMBERS MAY BE QUOTED

1. **Recall is a joint test and cannot be split.** Uncensored, the segmenter
   opens spans a median 31 frames early and closes them 19 late against a
   30 frame tolerance, so about half the starts fall outside by definition
   rather than by failure. 0.465 measures whether the segmenter found the rally
   AND whether it agrees about the instant; never quote it as the first alone.

   The two halves have different owners, measured by comparing three annotations
   pairwise with scripts/annotation_agreement.py. On STARTS our labels agree with
   TTHQ's independent annotation at a median 0.0 frames and the segmenter is
   displaced from TTHQ by the same -31 it is displaced from us, so the segmenter
   is the outlier. On ENDS TTHQ and the segmenter agree with each other to +2
   frames and both sit about 15 after ours, so our protocol is the outlier, by
   the deliberate choice of "last contact" over "ball goes dead". n is 11 to 12.

   **Always use the uncensored pairing for anything comparative.** A matched
   offset exists only inside the tolerance, so its median is pulled toward zero.
   Reading the censored median as the distribution's produced two wrong findings
   on 2026-08-14, both since withdrawn: a spurious agreement with a toss flight
   time, and a spurious source 01 anomaly.

2. **Precision is bounded at 0.420 by over production, and the false positives
   decompose exactly.** Every produced boundary that matched nothing is one of
   two things:

       476 produced - 200 labeled = 276  surplus, nothing to match under any
                                         definition
       200 labeled  -  93 matched = 107  missed on placement
                                    383  false positives

   So **a perfect boundary definition is worth at most 2.15x and lands at
   0.420**, and **72 percent of the false positives are beyond the reach of any
   definition change, offset correction or re-centring.** By footage: 93 sit on a
   labeled rally, 34 on a labeled replay, 256 on neither, and 128 of 238 produced
   spans overlap nothing a human marked.

   Replays are NOT the cause, against a prediction the spec made in advance from
   their frame share: 12 of 383 by the strict boundary test, 34 by the loose span
   test, and excluding them gives 0.2004 against 0.1954, inside the original
   interval.

   **The labeling is complete and that was checked against an external number**,
   which is what makes the 276 real rather than a labeling gap. Labeled rallies
   cover 11.5 percent of the examined footage against the 10.7 percent measured
   for broadcast footage on 2026-08-11, before any of this. The segmenter claims
   34.1 percent. All of it reproduces from
   `python scripts/run_phase4.py --dry-run`.

3. **Video 03 carries 40 percent of the label set and returns the worst recall**,
   0.263, with zero of its 40 rallies matched on both boundaries. The cause is
   span length, not detection: 36 of its 40 labeled rallies sit wholly inside a
   produced span. The pooled figure is weighted toward the source the segmenter
   handles worst, so 0.465 is not a per source expectation.

4. **The segmenter's start displacement roughly doubles off its development
   set**, 17.5 frames against TTHQ on the head clips and about 31 past them. Any
   future threshold work has to be validated off the development set, and there
   is currently no third split to do that with.

Per rally, 23 of 100 rallies had both boundaries found and 47 had exactly one.
Hard rule 10 is why that is reported. Measured, four of five sources sit on
independence and so does the pooled view, so the Wilson interval is not obviously
overstating what it has; 03 is the exception and goes the other way.

START HERE

**A design pass, before Phase 6.** Phase 5 built all ten surfaces and the owner
then reviewed them in a browser and judged that the site looks like a mess. That
is a verdict on the visual design and not on correctness: the gating, the numbers
and the tests were not the complaint. Phase 6's demo GIF would otherwise record a
product that looks like a prototype, so the design pass comes first.

**The cause is measured, not a matter of taste.** `rounded-xl border
border-zinc-200` is hand written **15 times**, `border-zinc-200` appears **36
times**, six radius values are in use with no scale, and
`frontend/src/components/ui/` does not exist. No primitive layer, so a card was
copied fifteen times and fifteen cards drift.

**Do these in order. The first one makes the rest cheap.**

1. Tokens, a radius and elevation scale, and `Card` / `Button` / `Badge` / `Stat`
   primitives, then refactor the 15 hand built cards onto `Card`. `cva`, `clsx`
   and `tailwind-merge` are already installed and unused.
2. Dark by default. Re-validate the sequential chart ramp against the new
   surface; it was checked against `#ffffff` and `#09090b` and is monotonic in
   relative luminance, 0.743 down to 0.038.
3. **The video page as hero, including the two things spec section 9 asked for
   and Phase 5 did not build**: a trajectory overlay on the video and bounce
   markers. `/dashboard/matches/[id]` has a player, a rally timeline and a
   separate 3D scene below it, and nothing drawn on the footage.
4. Motion: page transitions, card entrances, timeline scrub feedback.
5. Sweep the remaining pages onto the primitives.

**The overlay is real data and is already in the database, unused.** 80,936 ball
detections carry `x_px` and `y_px` per frame on 1920x1080 footage, frame indices
1 to 29,999. Drive it from `video.currentTime * fps -> frame -> detection`. Where
a frame has no detection, draw nothing: do not interpolate something plausible.

**The design tool is `open-design.ai`, chosen 2026-08-14.** It is local first and
Apache-2.0, and **drives the coding agent already running here rather than
generating in a cloud**, writing real runnable files straight into the project
directory. So the usual worry, unportable output against Next 16 and Tailwind v4,
matters less: the agent can read `frontend/AGENTS.md` and
`node_modules/next/dist/docs/`.

**The risk inverts instead: it writes into this repo directly.** Three guards.

  1. Point it at `CLAUDE.md`. Generated dashboards otherwise arrive carrying
     shot quality, similarity and win probability, all banned by hard rule 2.
  2. `components/Claim.tsx`, `lib/claim.ts` and `components/charts/` are off
     limits to it. Their logic is the product; only classNames may change.
  3. It advertises "152+ design systems". Tell it to extend the tokens already in
     `app/globals.css` rather than installing a second system beside them.

The design brief to give it is at the end of this file.

**The guard.** `Claim.tsx` and `lib/claim.ts` keep their logic and only their
classNames change. Every metric card needs four slots: value, n as `93 / 200`,
interval, and method label. Three visually distinct states: measured, gated with
`have of need` plus its rationale, and unvalidated in amber. **If a claim test
fails during a styling change, the change is wrong.**

**One framing correction worth carrying.** I argued for "an instrument, not a
highlight reel" and for restraint. The owner rejected that and wants it to look
the part. The framing was a false choice: looking impressive and every number
carrying a denominator are not in tension, because the constraint is on what a
card claims and not on how it looks.

THEN PHASE 6: publish. README to Part 1, demo GIF, acknowledgements, limitations,
architecture decision, test count, Part 3 checklist. The exit condition is a
fresh clone by a stranger running in five minutes. Nine working surfaces now
exist to record the GIF from rather than one.

**Phase 5 closed 2026-08-14.** Its exit condition was restated to a **signed in**
stranger rather than met by opening the tables: `0002_rls.sql` gives the four
evidence tables a select policy of authenticated only and gives anon none, so an
anonymous read returns zero rows rather than an error and would render as a
project with no measurements. Recorded in PROJECT-STATE with its cost, which is
that the deployed demo sits behind a login.

Everything below this line is retained because it still constrains how the
Phase 4 numbers may be quoted. The Phase 5 guidance that follows was acted on
and is kept as the record of why the surfaces look the way they do.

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
1200 percent. Get this right first; it is ugly to find later.

**Per source and per kind rows exist and every one is below the gate of 100.**
That is the gate working. Do not surface a stratum by bypassing it.

ONE DECISION PHASE 5 HAS TO MAKE

Rally durations rendered in the UI are short at both ends, by definition rather
than by error. The labeled start is the racket contact, about 0.36 s after the
toss release the rules call "in play"; the labeled end is the last contact, about
0.3 s before the ball goes dead, and TTHQ and the segmenter both agree with the
later instant. So a rally as displayed is roughly 0.66 s shorter than a coach
would describe it.

**Both constants are measured and were recorded before Phase 4 ran, so using them
in the display layer is not contaminated by it.** PROJECT-STATE already
anticipated half of this: "The 0.36 s of toss is not lost. It is a measured
constant, so Phase 5 can add it back if a coach facing rally duration should be
rules correct."

This is a display decision and it touches no eval_runs row. Changing what the
product shows is legitimate; changing what the metric measures is not.

DO NOT REOPEN THESE

The match tolerance. Seeded 2026-08-13 while eval_runs was empty and the harness
did not exist, applied unchanged: same kind, within 0.6 s, one to one nearest
first. Any figure recomputed under a different value has to be restated or
withdrawn rather than quietly replaced.

The five examined extents and the frozen frame set built from them. 301@1200-1800
stops at frame 9,971 of 30,000 because labeling stopped when the 200th boundary
landed, which helps precision and is recorded rather than hidden.

The labeling throughput waiver, and the frozen label set. No second label set.

MIN_SPAN_FRAMES. The spec has an argument from physics for raising it from 10
toward 20 and said Phase 4's frozen labels were the precondition. The labels
exist, but the evaluation has now been computed and read, so a change would be
fitted to a measurement somebody has seen. Deciding it is harder now, not easier.

THREE OPEN DECISIONS THAT BELONG TO THE PROJECT OWNER

Whether recall should be measured against a definition corrected boundary.
Re-centring the tolerance turns a seeded threshold into a dial; restating the
protocol needs relabeling against a frozen set; a second seeded metric has to be
seeded before anyone has seen what it would give, which is no longer true of
anything now measured.

Whether rally_boundary_precision_excluding_replays should exist as a metric. The
spec asked for it in advance and it is computed, 0.2004 against 0.1954, but
claim_gates seeds no threshold for it and adding one now would be seeding a gate
after the number exists. It moves nothing: the figure sits inside the published
interval.

Whether to invest in a shot change signal. It is the only thing that can move
precision's 0.420 ceiling, and it needs table keypoint detection. It is also
where the headroom actually is: 276 of the 383 false positives are surplus
productions that no boundary redefinition can touch. But per source counts say it
is not a general fix: four sources over produce by 2.29x to 4.62x, while 03
UNDER produces at 0.88x because it merges rallies, and 03 carries 40 percent of
the label set and the worst recall. **Expect it to move precision and not recall,
and say so before starting rather than after.**

STILL OPEN, UNCHANGED

Uplift's heights on real broadcast footage are 5 to 72 cm out at annotated
contacts, against 2.7 cm on synthetic input, and Phase 4 measured nothing about
them because rally boundaries were the only labeled ground truth. It is now the
largest open question with no measurement attached. Do not widen
CONTACT_TOLERANCE_M; it is a physical bound and widening it to recover a count is
the thing this project exists to not do.

Two immutability triggers still read under the caller's RLS. The database
password is unrotated by a deliberate recorded decision.

IF ANYTHING TOUCHES THE GPU

Run plugged in. On battery the same work runs at 0.701 s/frame against 0.267 on
AC, a uniform 2.8x entirely in the GPU, and nothing in a job row records which it
was. An unplugged run is recoverable after the fact only from the distribution
columns: the whole distribution shifts with compute_max_ms close to
compute_p50_ms, and a p50 near 780 ms on this machine is an unplugged run rather
than a result. This machine also stalls, three times observed, once for 128
seconds inside a single triplet. The cause is outside this project's code. Launch
multi hour runs detached with Start-Process, because a run started from the
session dies with it.

The footage is not in the repo and never should be. Annotations and about 13 GB
of video live in C:\dev\tt-platform-data; ffmpeg needs FFMPEG_DIR set; do not
delete the _full.mp4 archives, because every range was cut from them locally and
re-fetching ranges from the network failed repeatedly.

TESTS

Write them alongside the code. Never adjust an assertion to make a test pass:
fix the fixture, and prove which mechanism made it pass by reverting the fix and
watching it fail. Phase 4 ran 38 mutants and three of them found real defects
rather than confirming a fix: a source guard that could never fire because the
caller already partitioned by source, and a determinism test whose fixture
contained no tie for the tie break to decide.

One class of defect this suite is structurally unable to see, now found six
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
project were wrong and were caught by measuring rather than by reasoning,
including two in the Phase 4 write up that had to be withdrawn the same day.


---

## DESIGN BRIEF, to paste into open-design.ai

Copy from here down.

---

**Product.** A table tennis broadcast analysis platform for coaches and analysts.
Ball trajectories, 3D reconstruction, rally structure, bounce placement. The
differentiator is not feature count: it is that **every number on screen carries
the denominator it was computed over**, and anything not yet measurable says so
rather than being hidden.

**Look.** Dark by default, cinematic, high production value. The footage is the
hero. This should feel like a professional analysis instrument that a broadcast
team would use, not a generic admin dashboard and not a restrained data tool. Use
depth, motion and a committed accent colour. Numbers should feel authoritative.

**Stack, which already exists and must be extended rather than replaced.**
Next.js 16 App Router, React 19, TypeScript, Tailwind v4 **CSS first with
`@theme inline` in `app/globals.css` and no `tailwind.config.js`**, Radix
primitives, `cva` + `clsx` + `tailwind-merge`, lucide icons, next-themes with the
class strategy, Recharts, three.js via `@react-three/fiber`, framer-motion. All
installed. There is no `components.json`, so do not run a `shadcn init`.

**What to design, in priority order.**

1. **The match page**, `/dashboard/matches/[id]`. This is the main attraction and
   the weakest page today. Full bleed video as the hero, a **ball tracking
   overlay drawn on the footage**, bounce markers, a live readout strip that
   updates with playback, and a rally timeline beneath. There are 80,936 real
   per frame ball positions to drive the overlay.
2. **The evidence page**, `/dashboard/evidence`. Every number in the system with
   its denominator and interval. The hard part: make a **gated** card, one that
   says "0 of 150 labels", look deliberate and premium rather than like an empty
   state. If gated cards look like the best thing on the page, the product's
   whole argument lands.
3. **The analytics page**, distributions and a bounce heatmap drawn on a table
   shaped grid.
4. **The shell**: nav, elevation model, dark ground.

**The card contract. Every metric card has four slots and they are never
optional:** the value, `n` written as `93 / 200`, the confidence interval, and
the interval method label. Design three visually distinct states:

  measured      a real number, e.g. 46.5%  ·  93 / 200  ·  39.7% to 53.4%
                ·  95% Wilson
  gated         no value at all. Shows "0 of 150 labels" and a one line reason.
                This is a first class state, not an error.
  unvalidated   a value with no ground truth behind it. Amber. Must not look
                like the gated state.

**Real numbers to design against, so nothing is invented:**

  rally boundary recall        0.465   93 / 200    [0.397, 0.534]  95% Wilson
  rally boundary precision     0.195   93 / 476    [0.162, 0.233]  95% Wilson
  median boundary offset       +12.0 frames  n = 93  [8, 15]  order statistic
  bounce placement accuracy    GATED   0 of 150 labels
  stroke side accuracy         GATED   0 of 200 labels
  ball detection rate          GATED   0 of 500 labels
  242 rallies · 136 bounces on the table, 31 excluded off table
  4 matches · 45 jobs, 5 failed · 6.19 hours of wall clock

**Note the median is in FRAMES, not a percentage.** A card that renders +12.0 as
1200% is the single worst failure available here.

**Banned, absolutely.** Do not invent or display: shot quality scores, technique
efficiency, player similarity, matchup recommendations, win probability, form
ratings, or any composite index. Do not display any rate without its
denominator. Do not fill empty space with plausible looking metrics. If a panel
has no data, design the empty state rather than inventing content for it.

**Also true and worth designing around:** there are no player names in this
corpus, so the players page is legitimately empty and needs an empty state that
reads as deliberate. 22.6 percent of reconstructed 3D points fall below the floor
and the trajectory viewer draws them rather than hiding them, so it needs a
visual language for "this is wrong and we are showing you".
