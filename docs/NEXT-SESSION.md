# Handoff prompt for the next session

Copy everything below the line into a fresh session. Delete this file when the
phase closes; it describes one moment and will go stale like every other status
document in this repo.

Rewritten 2026-08-14 when Phase 4 closed and the README was written. The version
it replaces described a world with an empty `eval_runs` and no harness.

**Superseded again 2026-08-17 evening; read THIS block first, and note that
this file was deliberately NOT deleted.** The header above says to delete it
when the phase closes. The owner's words were "temporary closure", said while
moving to another project, and the checklist is genuinely incomplete, so
deleting this file would destroy the record of what is left. Delete it when
the phase is actually declared closed.

**THE PUBLIC SITE SHIPPED.** `https://edgeball.vercel.app`, root directory
`frontend`, with `NEXT_PUBLIC_PUBLIC_SITE=1` set and nothing else, so no
Supabase and no API environment reach the published build. Every decision,
trap and verification is in PROJECT-STATE's 2026-08-17 evening digest; read
that rather than the now-historical block below, which still describes the
deployment as an open question and proposes a shape the owner did not choose.

**What is actually outstanding, all owner account actions:**

- The GitHub repo **description** and **topics**, both still empty; `homepage`
  is already set to the Vercel URL.
- **Pinning** the repo to the owner's profile.
- The words "Phase 6 is closed", which have still not been spoken.
- Optional and deferred by the owner: `NEXT_PUBLIC_SITE_URL` in Vercel, so
  canonical and social URLs stop pointing at the per-deployment hostname.

**The exit condition was re-measured 2026-08-17** after the site shipped,
because the earlier walk tested a frontend that no longer exists: fresh clone,
`npm ci` 39.2 s, 174/174 frontend tests, clean build 20.3 s with no
`.env.local`, about 68 s against a byte-identical backend that measured 160 s.

---

**Superseded 2026-08-17 morning; everything below is HISTORY. The task WAS:
scope and, if the owner confirms, execute the deployment.** Phase 6's exit condition is met
and both publish commits are on main, pushed, CI green (9636d21 the
publish, 4a822a7 the media remake; the fresh clone was walked for real,
backend 160 s with cached torch, frontend 37 s, 157/157 in the clone).
The owner has not spoken the words "Phase 6 is closed"; what remains of
its checklist is the GitHub repo description, topics and pin, all owner
account actions, plus this file's own deletion when the phase is declared.

**The deployment decision, framed and waiting on the owner:**

- The one live remainder of the original stack diagram is its deploy row
  (Infisical, Vercel, Render; slide read 2026-08-17). Everything else was
  built or cut with recorded reasons; see the 2026-08-17 digest in
  PROJECT-STATE.
- **The trap that shapes the whole decision**: a hosted backend serves
  broadcast footage bytes over the public internet. That is corpus media
  republication, the thing hard rule 4 bans absolutely, at 13 GB scale.
  Do not propose uploading the corpus to any host.
- **The owner chose the shape on 2026-08-17: the published site is a
  marketing/hero page with no real features.** Not the dashboard, not the
  evidence surfaces; a landing page. The structural reference is the
  competitor's live site (tryprovision.vercel.app, read the same day):
  nav (wordmark, How it works, Features, Sign in), full-bleed hero with
  one headline and one subline, a numbered Process section at #how, a
  four-card Features grid, a CTA band, and a footer that names models.
  Take the structure, never the copy: their page claims SAM2/EgoX flows
  and "AI-powered coaching tips", which is the class this project refuses.
  Edgeball's landing says only what is built and measured, or says no
  numbers at all.
- Prerequisites to settle BEFORE anything goes live: whether Supabase
  public signups are enabled (decides who "any authenticated user" is;
  the owner was asked and has not answered), CORS origins via
  API_ALLOWED_ORIGINS if any API is ever exposed, and the three security
  hardening items below if the surface widens.

**A full-project security review ran 2026-08-16 night; do not redo it,
read its findings.** Posture held everywhere it was probed; four findings,
none blocking, in PROJECT-STATE's 2026-08-17 digest and in memory under
security-review-2026-08-16. The actionable trio, unimplemented and
offered: an absolute cap on media ticket lifetime (tickets slide forever
and appear in access logs), revoking TRUNCATE/TRIGGER/REFERENCES from the
web roles (TRUNCATE bypasses RLS), and rejecting path separators in
`source_ref` resolution (suffix-confined traversal, reachable via
PostgREST row inserts).

The 2026-08-16 evening block below still describes the surfaces correctly. The session
after the morning block below closed the UI consistency pass and the players
thread, and the project is at the Phase 6 gate. The full record is the
2026-08-16 afternoon digest entry in `PROJECT-STATE.md`; the short version:

- **Every dashboard surface is on the design language.** The one deliberate
  exception is the LabelTool interior (987 lines, old palette, hard rule 6
  inside): port it with the owner driving. The Settings model rows were
  corrected (b0 ships; b2/wasb are measured candidates; pose is
  keypointrcnn_resnet50_fpn).
- **Players is a real surface**: `match_players` (0007) links players to
  matches through the stored verbatim titles; portraits are WTT official
  headshots hotlinked as citations (0008/0009), owner-confirmed, with
  `players.ittf_id` filled at confirmation; hero pages at
  `/dashboard/players/[id]` with the pointer-tilted portrait card; compare
  leads with identity headers; match cards carry the broadcasts' own
  thumbnails from `videos.source_url`.
- **The homepage hero is a pointer-orbited camera**: `hero-orbit.mp4`
  (all-intra 720p, 1.9 MB, provenance in PROJECT-STATE) scrubbed by pointer
  X through a spring, resting on the shot's symmetric frame. Touch and
  reduced motion keep the old loop. Two traps are documented in
  `HeroStage.tsx`: drive `useSpring` SOURCES (setting the follower is
  version-ambiguous and silently no-ops), and key conditional `<video>`
  branches or React reuses the node and ignores the swapped `<source>`.
  Chrome's media pipeline also wedged once (readyState 0 forever, no error);
  a fresh navigation cleared it.
- **The repository is `github.com/MichaelYeh507/edgeball`** (old URL
  redirects, local remote updated). The local folder is still
  `C:\dev\tt-platform`; renaming it must happen OUTSIDE a session (it is the
  session cwd) and wants the memory directory copied to the new project key.
- **Owner-held items**: the nav wordmark is in the display voice for review
  (the mono fallback classes are in the DashboardNav comment); Higgsfield
  shot 2 (scroll push-in) is held because the composer priced it at 45
  credits after the free orbit take; the hero real-rally scrub needs a
  provenance call (committing a cited JSON excerpt of detector output); the
  label tool's DEFAULT_PROTOCOL is joined with "" and garbles the recorded
  note for any future set, fix changes what future sets record.

**THE TASK: Phase 6 publish.** README to its final form, the demo GIF
(non-negotiable, ten surfaces now worth recording), acknowledgements,
limitations, the migration list through 0009 in setup instructions, the
optional derivation chain documented (link_matches, derive_match_titles,
link_players, set_player_portraits; every one degrades to a designed empty
state when skipped), and the exit condition: a stranger's fresh clone runs in
five minutes. Tests 998 backend, 157 frontend, run each alone.

**Superseded again 2026-08-16; read this block second, the night block below
it third.** A long session closed four threads:

- **The detector swap question is answered: no swap.** b2 and wasb were
  measured under the identical seeded protocol over the same 1,485 frames
  (b2 88.35, wasb 86.60, b0 87.88, intervals overlapping). `eval_runs`
  holds **66 rows**; the candidate rows sit under `model=` strata so the
  headline stays the shipped detector's. A post hoc tail observation
  (wasb has the least mass beyond 20 px) is recorded and deliberately not
  acted on.
- **The 3D illustrative mode went through four shapes and is paused by the
  owner.** Quadratic fits sagged (median z 0.299 m against a 0.76 m
  table), ballistic heights soared (167 bounces over 242 rallies leave
  spans crossing unseen racket hits), the 3D flat trace inherited uplift's
  horizontal error, and the final form runs the competitor's own pipeline
  on our data: the 2D track, their verbatim 80 px deletion (disclosed),
  the pipeline's real calibration homography (now served on ball-track),
  splined with decorative capped arcs, gated to rally spans and the
  overlay toggle. Still judged inaccurate; the residual is the input
  data. Next levers if resumed: bounce labels (0 of 150) or measuring the
  per-video homographies against their annotated keypoints. Everything
  stays behind the off-by-default toggle with watermark and legend.
- **The match page is ported: V3 Stage and Rail** (the owner's pick; the
  port started as V2 off the documented lean and was corrected, so a
  lean is not a pick). Title plate floats on the footage, transport and
  readouts merged onto one glass console, the rail carries counts, a
  basis-labeled duration strip (`gap-px`, because 129 rallies of `gap-1`
  rendered zero-width bars), the real bounce map, and two REAL ClaimCards
  from /evidence/headline. The reconstruction section is collapsed by
  default by owner decision. Also shipped: opt-in auto-advance chip, the
  playhead ball driven from the video clock at display rate, skeletons
  filtered to the two largest figures with "2 drawn of N found"
  disclosure, the overlay toggle lifted to the page, and the overlay
  explainer folded into a details disclosure.
- **The homepage is a cinematic hero.** Generated arena loop
  (`frontend/public/hero-loop.mp4`, 0.9 MB, provenance in PROJECT-STATE:
  Higgsfield Seedance 2.5 free generation, re-encoded HEVC to H.264 and
  ping-ponged), Bebas Neue as `--font-display` for the wordmark (the mono
  stays the voice of measured values), title-card copy only, matches
  before the demoted claims strip. **4 free Higgsfield generations remain
  on the owner's account and expire about 24h from 2026-08-16 08:00; the
  staged prompt is in the site's composer.**

Tests **968 backend, 157 frontend**, each run alone. New traps paid for:
**two uvicorns were found racing on :8000** (one system-interpreter; kill
both, relaunch from the venv, verify by HTTP); **fast refresh can silently
miss a class change**, so hard-reload before believing a style fix landed;
and **the suite cannot see layout collapse**, the zero-width duration bars
were found only by driving the rendered page (the Chrome extension can now
do this signed in). Open next: the stroke plus bounce **labeling tool
design** (raise before building), **Phase 6 publish** (the demo GIF is
newly unblocked by the match page), the homography check, and the parked
owner decisions (nav wordmark font, bounded rejection, repo rename,
Higgsfield generations).

**Superseded again 2026-08-15 night; read this block second.** Poses ship end
to end: engine, migration 0006 (applied to main), worker handler, a full run
over all produced rally spans (**finished: 242 of 242 succeeded, 0 failed,
133,992 pose rows, worker stopped**), the `pose-track`
route, and skeletons drawn on the footage with the K toggle. The 3D scene
breaks at real bounces and frame gaps with strays drawn as points, and the
owner still finds it not presentable. The b2/wasb measurement has since run,
2026-08-15 later night: neither separates from b0 at the seeded 5 px (b2
88.35, wasb 86.60, b0 87.88, intervals overlapping), so **no swap** and the
remaining lever is the owner's open bounded-rejection decision. Details in
PROJECT-STATE beside ball_detection_rate.
Three match page variants sit on the MagicPath canvas under Court Under
Lights; the owner leans V2, asked for and received V3 (stage plus honest
analytics rail); the pick and the port under the claim guard are the open
design work. The 21st MCP is configured in `.mcp.json` with the key set at
user level and connects on the next session start. Servers run detached with
logs: uvicorn on 8000 **without reload** (restart it after backend changes;
this bit once), next dev on 3000, `backend/api-server.log` and
`frontend/dev-server.log`. Tests 965 backend, 120 frontend. Check
`git status`: several staged-line batches may be uncommitted.

**Partially superseded 2026-08-15 evening.** Of the three things the START HERE
section names, the visual layer is largely done rather than pending: the
material treatment was designed on the MagicPath canvas, approved, and ported
into the Card primitives with the claim guard held. Also new since this file
was written: a homepage at `/`, coach first nav, visible video transport
controls, the product named **Edgeball** in the UI only, hard rule 4 amended
for authored product assets, the `ambient-arena.webp` backdrop, the torchvision
pose engine built with wiring outstanding, and fal.ai video generation
researched and deferred with the script at `backend/scripts/fal_generate.py`.
Backend tests 940, frontend 107. The 3D scene section below is unchanged and
still current. Read the product layer session block in `PROJECT-STATE.md`
before this file's own priorities.

---

Continuing the table tennis broadcast analysis platform. Repo is at
C:\dev\tt-platform on Windows (folder rename to edgeball pending, see the top
block), published at github.com/MichaelYeh507/edgeball (renamed 2026-08-16
from tt-platform; the old URL redirects).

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
`eval_runs` held 54 rows where it held zero, and **holds 58 since 2026-08-15**,
when `ball_detection_rate` was added.

| Metric | Value | 95 percent interval | n |
|---|---|---|---|
| rally_boundary_recall | 0.465 | 0.397 to 0.534 | 93 / 200 |
| rally_boundary_precision | 0.195 | 0.162 to 0.233 | 93 / 476 |
| rally_boundary_median_offset_frames | +12.0 | 8 to 15 | 93 |
| ball_detection_rate | 0.879 | 0.861 to 0.894 | 1305 / 1485 |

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

**Three things, from a visual review by the owner on 2026-08-15.** Read
`docs/PROJECT-STATE.md` for the measurements behind each.

**1. The 3D scene is visibly wrong, and the cause is settled.** Not a rendering
fault. 11.0 percent of consecutive reconstructed points are further apart than
the fastest recorded smash allows, 212 of 242 paths carry at least one, and
pairing each 3D step with the 2D pixel step underneath it showed **nine in ten
impossible steps sit on a detector that jumped**, p50 300 px against 12.9 px
under a plausible step. `ball_detection_rate` then put a number on the detector:
**87.88 percent** within one ball diameter, 1305 of 1485, and **5.59 percent of
frames land beyond 20 px**. Doubling that, because a lone bad frame makes two
impossible steps, gives 11.2 against the 11.0 measured.

**Nothing has been done about it and the options are not equal.** Smoothing,
clamping to the table footprint or dropping impossible steps would make the
surface look correct and is the substitution of appearance for measurement this
project exists to avoid. A physically bounded rejection, marking points whose
inter-frame step exceeds a published maximum ball speed, is a different thing
from a fitted filter and may be legitimate, but it is a metric definition
decision and belongs to the owner. `FAILURE-MODES.md` section 4a already warns
against a filter fitted to the evaluation set; read it before proposing one.

**2. The visual layer still needs work, and the tool is now MagicPath.** The
token layer and the primitives landed and zero `zinc-` utilities remain, but
eleven panels are still hand built and the material treatment was deliberately
left for the tool.

**`docs/DESIGN-TOOL-SETUP.md` is the file to read.** It carries which tool and
why, the three guards, and the brief. In short: the skill is installed at
`.agents/skills/magicpath`, the CLI is `npx -y magicpath-ai`, and **the owner is
already authenticated** as of 2026-08-15. Open Design and Claude Design were both
tried and set aside; the doc records why so nobody re-derives it.

**The flow that fits is not `add`.** Prebuilt registry components are not what
these domain specific surfaces need. What fits is bringing this repository's UI
**onto** the MagicPath canvas, restyling it where it can be seen, and bringing it
back at 1:1 fidelity; the skill documents that under "Bring an existing
repository into MagicPath" and
`references/using-magicpath-designs-in-local-code.md`.

**Start with the evidence page.** Making a gated card look deliberate rather than
empty is the hard design problem and the one that most defines the product. The
match page is the more impressive demo and a reasonable alternative.

**Two risks.** The skill install reported Socket 1 alert and Snyk Med Risk, so it
was read before use; its mitigations are an `allowed-tools` constraint to
`Bash(npx -y magicpath-ai *)` and a published npm CLI rather than arbitrary
scripts. And **`add` installs npm dependencies**, so run `--dry-run` and show the
owner before anything lands in `package.json`.

**The measured gap to close**, from reading ProVision's stylesheet: seven layers
per surface against this project's two. Translucency, backdrop blur, an inset
specular, an inner accent glow, a drop shadow, a top sheen and a gradient border
via `mask-composite: xor`. Plus 0.5px hairlines and accent tinted shadows rather
than neutral grey. It belongs in the `Card` variants in `components/ui/card.tsx`,
which is what the primitive layer was built for.

**3. The overlay is "semi working", the owner's phrase.** Three measured reasons,
none of them a defect in the overlay code:

  - bounded by the segmenter, recall 0.465 and precision 0.195, so it draws
    nothing on a rally the segmenter missed
  - the marker is the detector's output, 87.9 percent within one ball diameter,
    so about one frame in eight it is not on the ball
  - it covers only footage a detect job has run over

**WHAT EXISTS NOW**

`eval_runs` holds **58 rows** across **four** metrics. 931 backend tests and 96
frontend, both suites clean when run alone.

| Metric | Value | 95 percent interval | n |
|---|---|---|---|
| rally_boundary_recall | 0.465 | 0.397 to 0.534 | 93 / 200 |
| rally_boundary_precision | 0.195 | 0.162 to 0.233 | 93 / 476 |
| rally_boundary_median_offset_frames | +12.0 frames | 8 to 15 | 93 |
| **ball_detection_rate** | **0.879** | 0.861 to 0.894 | 1305 / 1485 |

**Read the `ball_detection_rate` section before quoting it.** Its 5 px tolerance,
about one ball diameter, was fixed **after** the ladder of candidate tolerances
had been computed, which is the wrong order. The row carries every tolerance in
its config and a flag saying so, and 5 px is not the flattering choice: 20 px
scores 6.5 points higher.

**TWO TRAPS THIS SESSION WALKED INTO**

**Two concurrent `pytest` runs cannot both pass.** The fixture truncates a shared
scratch schema, so a second run mid flight produces a spray of psycopg errors
that look exactly like a regression. Seen twice in one session, once after
writing the warning down. Run it once and alone before believing a failure.

**The worker's documented command registered no handlers**, for the second time
in this project's life and by a different mechanism: `handlers.py` reached the
registry through `src.worker.runner` while the runner was `__main__`, so Python
built a second copy of the module and the decorators filled the wrong dict. The
registry now lives in `src/worker/registry.py`, which can never be `__main__`,
and `main()` exits non zero on an empty registry.
`tests/test_worker_entrypoint.py` runs the real command in a subprocess.

**The guard for anything that touches the frontend.** `Claim.tsx`, `lib/claim.ts`
and `components/charts/` keep their logic and only their classNames change. Every
metric card needs four slots: value, n as `93 / 200`, interval, and method label.
**If a claim test fails during a styling change, the change is wrong.**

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
