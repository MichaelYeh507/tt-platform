# CLAUDE.md

Handoff context for Claude Code on the table tennis broadcast analysis platform.
This file is the operating contract, not a summary of anything.

**Read `docs/PROJECT-STATE.md` first.** It is the single current-state document:
what phase the build is on, what is measured, what is broken, and what was
decided. Everything else is either a specification of intent or a record of a
phase as it was built, and several of those records describe a world that has
since changed. Then read `docs/TT-PLATFORM-SPEC.md` and
`docs/ENGINEERING-STANDARDS.md` before writing code.

Where the state lives, in order of precedence when two disagree:

1. `backend/migrations/` for the schema. It is what actually runs
2. `docs/PROJECT-STATE.md` for status, measurements and open items
3. `docs/TT-PLATFORM-SPEC.md` for intent
4. `docs/PHASE*-RESULTS.md`, `REPRO-RESULTS.md`, `FAILURE-MODES.md` for how a
   given result was arrived at. Historical by design; do not read them as status

---

## What this project is

Coach and analyst facing analysis of table tennis broadcast footage. Ball
trajectories, 3D reconstruction, rally structure, bounce placement, stroke
classification, player comparison.

The differentiation is **not** feature count. It is that every claim carries a
denominator, gating happens in the database and the API rather than in a
notebook, and the labeling tool is a product surface.

---

## Hard rules

1. **No number without a denominator.** Any rate the API returns must come from
   an `eval_runs` row with `denominator` and an interval, or must be returned in
   the gated shape `{gated: true, have: n, need: m}`. **There is no third way to
   return a rate.** A property test enforces this.

   The interval is Wilson for a proportion and an order statistic interval for a
   median. Anything rendering `eval_runs` reads `ci_method` rather than assuming
   Wilson, or it formats a median of +12.0 frames as 1200 percent.

   **A row whose interval does not exist returns `{kind: 'no_interval', n}` and
   no estimate.** Added 2026-08-14. This is not a third option, it is the
   absence of a claim: below n = 6 no rank bounds a median at 95 percent, so
   `median.py` returns null bounds rather than filling them with the min and the
   max, and a point estimate with nothing around it is the same trap one step
   later. Four strata of `rally_boundary_median_offset_frames` are this, two of
   them a median of one observation. The floor is binomial arithmetic and
   predates Phase 4, so it is not a threshold seeded after seeing a result and
   hard rule 3 is not engaged. Before it existed the route answered 500 while
   the suite stayed green.

2. **Never invent a metric.** If a value has no ground truth to check it
   against, it does not ship. Specifically banned: shot quality scores,
   technique efficiency, player similarity, any composite index. These are model
   inference rendered as measurement and they are the exact failure this project
   exists to avoid. **The banned list stays absolute and is not open to the
   exception below.**

   **One recorded exception, granted by the project owner 2026-08-14:
   `in_flight_speed` on the match analytics surface.** A median inter-frame speed
   per trajectory, with no ground truth, no seeded gate, and nothing checking it.
   It ships under three conditions, all of which are the reason it is an
   exception rather than a hole:

   - **It is not named for what a reader would assume.** The median across an arc
     is weighted toward its slow phases, so it is not peak stroke speed and is
     not called ball speed.
   - **The API declares it**, `unvalidated: ["in_flight_speed"]`, so the
     disclosure travels with the data rather than in a caption.
   - **It renders in a third visual state**, distinct from measured and from
     gated, because a gated card promises that labels would close the gap and
     counts how many. Speed cannot be labeled by eye, so that promise would be
     false.

   A second exception needs the same three conditions, the same owner decision,
   and the same entry in `PROJECT-STATE.md`. **Note what a second one costs**:
   the differentiator is "every number carries a denominator", and at two
   exceptions that becomes "most of them do". Raise that cost before granting
   one, not afterward.

3. **`claim_gates` thresholds are seeded before results are seen.** Never adjust
   a threshold after looking at a number. If a threshold seems wrong, say so and
   stop; do not edit it.

4. **Never commit corpus video, extracted frames, model weights, or `.env`.**
   Commit provenance (source refs, timestamps, frame ranges) and a fetch
   script. **Product assets this project created may be committed, at 10MB or
   less per asset**: generated images, a generated background loop, screen
   recordings of our own UI such as the Phase 6 demo GIF. Amended 2026-08-15
   by the project owner; before that the rule banned all video and images
   outright. The narrowing is deliberate and the ban on corpus media is not:
   broadcast footage is publicly *viewable* but not licensed for
   *redistribution*, and a public repo carrying it is republication. That
   distinction is why the amendment names what the project authored rather
   than what the project can access.

5. **Contamination guard.** Any video with `in_tthq_split = 'train'` is excluded
   from evaluation. Enforced in code and asserted in a test.

6. **The labeling UI does not render model predictions while a label set is
   open.** Seeing predictions while labeling anchors the labeler and inflates
   accuracy. Freezing the set is a precondition for running the harness.

7. **No em dashes in prose**, in code comments, docs, or commit messages.

8. **Never echo a secret back.** Not a password, not a connection string, not an
   API key, in any form: plain, percent encoded, partially masked, or "for your
   records". This includes repeating a value the user just supplied, printing one
   in command output, and putting one in a summary. Write secrets to
   `backend/.env` and refer to them by variable name only. When a value must be
   transformed, do the transformation inside a script that reads and writes the
   file, and report only that it was done. If a check needs to prove something
   about a secret, print a property rather than the value: a length, a boolean,
   a hash prefix, or which characters need percent encoding.

9. **Do not write README results, resume bullets, or any specific number before
   the measurement exists.** Placeholder brackets in a document are a known
   failure mode here; do not create new ones.

10. **A boundary is one event, a start or an end, not a rally.** Settled
    2026-08-12 from section 11, which asks for "median boundary offset in
    frames", a quantity computed per boundary point, and from the gates being
    named `rally_boundary_recall` and `rally_boundary_precision` rather than
    `rally_recall`. A rally contributes two boundaries. 200 boundaries is
    therefore about 100 rallies. Starts and ends inside one rally are not
    independent draws, so report per rally as well as in aggregate; do not
    redefine the unit to deal with that.

---

## Stack

- Backend: FastAPI, Python 3.12, psycopg
- Worker: separate process, claims jobs via `FOR UPDATE SKIP LOCKED` on the
  `jobs` table. No Celery, no Redis.
- DB: Supabase Postgres, RLS on all user-owned tables
- Models: torch.hub, `segformerpp_b0` / `segformerpp_b2` / `wasb`. **Never
  ViTPose, never mmcv.**
- Frontend: Next.js 16 App Router, TypeScript, Tailwind v4, Recharts. Added in
  Phase 5: Radix primitives with cva/clsx/tailwind-merge, lucide, next-themes,
  react-query, framer-motion, and three via @react-three/fiber for the
  trajectory viewer and, since 2026-08-17, for the homepage hero.
  **animejs added 2026-08-17** (MIT, no runtime deps) for the hero's stepped
  assembly timing: framer drives React bound springs, anime drives geometry
  timelines, and the split is the reason both are present. **Never
  ultralytics**: AGPL-3.0 on a public repo.

  **Third party 3D models are not in the stack and the hero is procedural for
  that reason.** A downloaded mesh from Sketchfab or free3d carries a per model
  licence, and hard rule 4's amendment covers only assets this project created;
  a branded model carries its owner's trademark regardless of the mesh licence.
  Free to download is not licensed to redistribute. Build the geometry.
- Tests: pytest, and vitest for the frontend

---

## Layout

```
backend/src/api/routes/      HTTP surface
backend/src/api/services/    business logic
backend/src/engines/         torch.hub wrappers, swappable by config
backend/src/worker/          job claim loop
backend/src/eval/            wilson.py, median.py, harness.py, phase4.py, frame_set.py
backend/tests/               pytest
frontend/src/app/dashboard/  all ten routes per spec §9
frontend/src/components/     Claim.tsx is the one that renders a measurement
frontend/src/components/charts/  ChartFrame takes `n` as a required prop
frontend/src/components/ui/  the primitive layer: Card, Button, Badge, Stat,
                             Skeleton, AmbientBackdrop, and the motion pair
frontend/src/lib/claim.ts    the measured | gated | no_interval union
frontend/src/lib/overlay.ts  the ball overlay arithmetic, with no canvas in it
```

**`components/ui/` is the primitive layer and everything visual is built from
it.** Added 2026-08-14, because it did not exist and one hand written panel
string had been copied fifteen times and the fifteen copies had drifted. Colour
is addressed by role, never by a Tailwind shade: `bg-surface-1` because it is a
panel, and the two themes swap in one place in `app/globals.css`. Adding a
variant there is right; hand writing a panel at a call site is how the fifteen
copies started.

**`Stat` refuses a rate with no denominator**, throwing in development rather
than rendering it. It is hard rule 1 at the component layer: `ClaimCard` already
made a bare number unrepresentable for measured claims, and `Stat` was the other
door into the same building.

**`components/Claim.tsx` is the only component that renders a measured number**,
and `lib/claim.ts` is hard rule 1 expressed so the compiler checks it. A card
cannot be handed a bare rate because the union has nowhere to put one. Anything
new that displays a number goes through it rather than around it.

**`README.md` at the root carries measured numbers and nothing else.** It was
absent until 2026-08-14 because hard rule 9 forbids writing a result before the
measurement exists and none did. Every figure in it is read from a measurement
already in `docs/`. Do not add one that is not, and do not add a placeholder for
one that is coming.

**Media never resolves to a source file directly.** A `source_ref` names footage
and is not always a manifest key: a `--range` fetch produces `01@600-end`, a
separate video whose frame 0 is not the cut's frame 0. Anything mapping footage
to a path goes through `src/api/services/media.py`, and the labeling UI is served
the short keyframe interval copy rather than the source, never the other way
round.

**The API sets the caller's identity and lets RLS decide.** It does not check
ownership itself. `DATABASE_URL` connects as `postgres`, which owns the tables
and is exempt from their policies, so `set local role authenticated` is what
makes `0002_rls.sql` apply at all. Removing it does not fail loudly; it silently
grants everything.

---

## Phase order, and what "done" means

Do not start a phase before the previous exit condition holds.

**This rule has been set aside once, deliberately and by name.** Phase 3's
throughput condition was missed at 138.2 boundaries/hr against the 150 it asks
for, and the project owner waived it on 2026-08-14 so that Phase 2b could start.
The set is frozen, so no further work could have lifted the figure, and nothing
downstream reads it. The waiver is recorded in `docs/PROJECT-STATE.md` with what
it costs. Do not treat it as a precedent for a condition that gates a
measurement; this one gated nothing.

| Phase | Exit condition | State as of 2026-08-14 |
|---|---|---|
| 0 unblock | Overlay renders on one clip; `video_list.txt` entries resolve | Closed |
| 0.5 reproduction | Not in the original plan. Published PCK reproduced on the recovered TTHQ test split | Closed |
| 1 foundation | `python fetch.py` rebuilds corpus from empty dir; a job runs end to end and writes rows | Closed |
| 2a pipeline on one clip | One clip produces rallies, bounces in table coordinates, 3D trajectories | **Closed 2026-08-12.** Video 10 produced 4 rallies, 4 trajectories and 3 bounces through the queue |
| 3 labeling tool | 200 rally boundaries labeled at 150+/hr, set frozen | **Closed 2026-08-14, two of three met and the third waived.** 200 rally boundaries and 40 replay marks across 5 sources and 4 matches; set frozen 00:51:14Z and immutability proven. The rate is **138.2/hr post-fix, 129.6 over all 200**, at the 6.0 to 19.9 min plateau the gap distribution picks out, so the 150 was **missed**. Waived by the project owner rather than resolved by choosing a passing cut. Quote no rate from this without its idle cut |
| 2b pipeline at volume | The same pipeline run across the labeled corpus | **Closed 2026-08-14.** Both passes across all five examined extents: 78,943 detections in 5.89 GPU hours, then 242 rallies, 242 trajectories, 167 bounces. Scope was the whole examined extent, not the labeled rally spans, because precision has no denominator otherwise |
| 4 measurement | Three numbers exist in `eval_runs` with intervals | **Closed 2026-08-14.** 54 rows. Rally boundary recall **0.465** [0.397, 0.534] on 200 labeled boundaries, precision **0.195** [0.162, 0.233] on 476 produced ones, median offset **+12 frames** on 93 matched pairs. Frame set frozen at 78,953 frames. Read `PHASE4-RESULTS.md` before quoting any of it: recall is a joint test of finding the rally and agreeing about the instant, and precision is capped at 0.420 by over production |
| 5 analytics + frontend | A **signed in** stranger loads a match and sees gated analytics | **Closed 2026-08-14.** All ten section 9 surfaces built. The condition was restated from "a stranger" because the four evidence tables have no anon select policy, so an anonymous read returns zero rows rather than an error and renders as a project with no measurements. Restatement and cost in `PROJECT-STATE.md` |
| 6 publish | Fresh clone by a stranger runs in five minutes | **Exit condition met and re-measured 2026-08-17; the owner placed the phase on TEMPORARY CLOSURE, which is not a declaration that it is closed.** Re-walked after the public site shipped, because the 2026-08-16 walk tested a frontend that no longer exists: fresh clone `npm ci` 39.2 s, 174/174 frontend tests, clean build in 20.3 s with no `.env.local`, about 68 s against a backend byte-identical to the walk that measured 160 s. Still outstanding: repo description, topics and pin, all owner account actions. A first-time torch download is ~2.4 GB and can exceed the five minutes on its own; that is network, not path friction |

**A fourth metric was added on 2026-08-15, outside the phase order.**
`ball_detection_rate` is **0.879** [0.861, 0.894] on **1305 / 1485** annotated
frames, at a 5 px tolerance which is about one ball diameter, measured against
TTHQ's own ball annotations on holdout videos 01, 03 and 10. **Its tolerance
was fixed after the ladder of candidate tolerances had been computed**, which
is the wrong order; the row carries every tolerance in its config and a flag
saying so, and 5 px is not the flattering choice. Read the section in
`PROJECT-STATE.md` before quoting it.

`eval_runs` holds **66 rows** since 2026-08-16: `segformerpp_b2` and `wasb`
were measured under the identical seeded protocol (88.35 and 86.60 percent
against b0's 87.88, intervals overlapping, so **no swap**) and their rows sit
under `model=` strata so the stratum-null headline stays the shipped
detector's. Do not quote a candidate row as the product's rate.

Phase 0.5 was inserted deliberately: reproduction fidelity was the cheapest
number on the board, needing no labeling and no database, so it went ahead of
Phase 1. The status column is a summary. `docs/PROJECT-STATE.md` is the source.

**Phase 2 is split, and 2b sits after Phase 3.** Decided 2026-08-12. Rallies are
10.7 percent of broadcast footage, measured, so running detection only inside
labeled rally spans is a 9.3x saving: 24.3 GPU hours across the corpus against
2.6. Boundaries are labeled by a human with no GPU involved. Proving the
pipeline needs one clip and the exit condition says so. This is a split, not a
reorder: nothing about Phase 3 moves.

**That saving does not apply to the footage Phase 4 measures, found 2026-08-14.**
`rally_boundary_precision`'s denominator is what the segmenter produced inside
footage a human examined, so segmentation must cover the whole examined extent;
restricting it to labeled rally spans empties the denominator by construction and
measures recall on input that was told where to look. 2b therefore ran over
**78,948 frames and 5.89 GPU hours**, not 9,108 and 0.68. The saving is real and
still applies to corpus footage that is not being evaluated. Do not quote the
9.3x for evaluation footage.

**Phase 3 before Phase 5 is deliberate.** Labeling is the only irreplaceable
work. If asked to reorder so the frontend comes first, flag that the risk row
changes before doing it.

**Phase 4 is the checkpoint.** If the schedule collapses, stopping after Phase 4
leaves a defensible project. Stopping mid-Phase-5 leaves nothing.

---

## Test priorities

Write tests alongside the code that produces numbers, not afterward.

1. Wilson implementation against hand-computed values
2. Claim gating: no endpoint can emit a rate without a denominator
3. Homography and coordinate projection on a synthetic table
4. Heatmap binning; off-table bounces excluded, not clamped
5. Rally boundaries: no rally, one continuous rally, adjacent with no gap
6. Bounce detection on synthetic parabolas
7. Label set immutability after freeze
8. Contamination guard
9. Job state machine; crashed workers release claims
10. Stroke classifier including the facing-away left/right swap
11. Routes, auth, RLS

The original target was 60 to 80. **998 backend and 174 frontend as of
2026-08-17**, after the public site shipped: 9 tests locking the marketing
page's no-numbers rule and 8 asserting the hero assembly is mirror symmetric
about both axes, added because the same lopsidedness bug was found by eye
three times. 998 and 157 on 2026-08-16 evening, after the players thread
(match links, portraits,
hero pages, compare identity headers) and the UI consistency pass; 968 and
157 that morning after the candidate detector measurement, the V3 match page
port and the illustrative trace work; 965 and 120 the night before when
the pose pipeline shipped end to end, 940 after the pose engine alone,
904 and 30 at the Phase 5 close, 840 at the Phase 4 close
and 412 at the Phase 2a close, and the target is
retired rather than restated: it was a floor for "enough tests exist", and items
3, 6, 8 and 9 turned out to need many small cases each rather than one. Do not
read the count as progress. `pytest -q` output goes in the README at Phase 6.

Do not write tests for the borrowed detector. That is what reproduction fidelity
measures.

---

## Attribution

Acknowledge in the README, at the top, not in a footnote:
- UpliftingTableTennis (Kienzle, Ludwig, Lorenz, Satoh, Lienhart, WACV 2026)
- TrackNet (yastrebksv)

Cite the paper. Never imply a downloaded detector was trained here.

---

## Things to raise rather than silently do

- A threshold in `claim_gates` looks wrong
- A metric is requested that has no ground truth
- The spec and the code disagree
- A phase exit condition cannot be met as written
- Anything that would put a number in a document before it is measured
