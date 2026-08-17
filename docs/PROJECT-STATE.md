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

Updated again 2026-08-12, later still: **Phase 3 started.** The API surface and
the labeling tool exist where neither did before, browser frame identity was
measured rather than assumed, a fourth clean source was added after the footage
budget turned out not to reach 200 boundaries, and `fetch.py` was found to accept
truncated downloads silently.

Updated 2026-08-14: **Phase 3 closed.** The labeling throughput was re-measured
as a distribution rather than as three cut points, which showed the rate to be a
step function turning on a single 6.0 minute gap, and the third exit condition
was decided by the project owner as missed and waived. `scripts/labeling_rate.py`
makes every figure in that section reproducible where the originals came from an
inline query.

Updated again 2026-08-14, before any of Phase 2b ran: three findings that change
what 2b is. The 9.3x saving does not apply to the footage Phase 4 measures, so
the budget is 5.86 GPU hours rather than 0.68. Source 301 has no table keypoints
and rally segmentation cannot run on it without them. And the keypoint selection
would have calibrated 01's whole extent through a close-up camera, which is fixed
and was mutation checked. See the Phase 2b section.

Updated again 2026-08-14, latest: **Phase 4 closed and the first rates in this
project exist.** `eval_runs` holds 54 rows where it held zero. Rally boundary
recall is **0.465 on 200 labeled boundaries** and precision is **0.195 on 476
produced ones**, both with Wilson intervals, under the tolerance seeded on
2026-08-13. The segmenter's boundaries are systematically displaced, starts early
and ends late, and a three way comparison against TTHQ's independent annotation
says the two halves have different owners. **Two readings first written in this
file on the day were then corrected**, both because a median conditioned on
matching is conditioned on the tolerance. See the Phase 4 section and
`PHASE4-RESULTS.md`.

Updated again 2026-08-15, night: **poses ship end to end and the 3D scene is
segmented at real contacts, and the owner's verdict on it stands.** The
`pose-track` route exists with the composite-frame trap tested (a frame's
people must all come from one job); skeletons draw on the ball overlay's
canvas and clock in chalk with no score threshold and a documented asymmetry
(not gated to rally spans, because a person claim is checkable by eye where a
ball marker is not). A full pose run over all 240 produced rally spans with
media, 27,410 frames, was launched detached with a per-process model cache;
it finished the same night: **242 of 242 jobs succeeded, 0 failed, 133,992
pose rows**, about 1.15 GPU hours, and the worker was stopped after the last
job. Every produced rally span with media now carries skeletons.

Reading ProVision's 3D from source settled how a competitor "has a working
reconstruction": they do not. Their showpiece is a browser physics simulator;
their real-data view filters the 2D pixel track (deleting points more than
80 px from both neighbours), fits CatmullRom splines, calls a screen-space
local maximum a bounce, and maps pixels to table coordinates by stretching
the interquartile range onto the table width. No homography, no metric depth,
no disclosure. The one takeable idea, applied here at the display layer only:
**trajectories now break at this project's real detected bounces and at frame
gaps**, so a detector jump renders as a stray point rather than a false
stroke. `bounce_frames` travels with each trajectory, the arithmetic lives in
`frontend/src/lib/trajectory3d.ts` under the property "breaking is allowed,
removing is not" (every input point must appear in the output, tested), and
strays draw as points. **The owner reviewed the result and finds the scene
still not presentable.** The remaining levers, in order: measure
`segformerpp_b2` and `wasb` against the 1,485 frozen ground truth frames and
swap if measured better (queued for a go), and the physically bounded
rejection that remains the owner's open metric decision. Three match page
variants also went to the MagicPath canvas under Court Under Lights; the
owner leans V2's immersion and asked for V3 (stage plus an honest analytics
rail: real durations, real bounce map, one measured and one gated claim card
where ProVision prints invented scores); the pick and the port are open.
Tests **965 backend, 120 frontend**.

Updated again 2026-08-15, evening: **the product layer session.** The material
treatment was designed on the MagicPath canvas against the real 58 rows, then
ported into the `Card` primitives with the claim guard held and verified by
diff. The nav is coach first, the video page grew visible transport controls, a
real homepage replaced the root redirect, and the product is named **Edgeball**
in the UI while the repo keeps its name. Hard rule 4 was amended by the owner
for authored product assets at 10MB or less, and the first one shipped:
`frontend/public/ambient-arena.webp`, a generated arena still behind the
arrival surfaces. The torchvision pose engine now exists behind the Phase 5
interface with its wiring still to do. ProVision's backend was read from
source, which confirmed hard rule 2's bans are load bearing: their form score
is asserted ideal angles with a synthetic 45 to 95 fallback band, and their
matchup radar is generated by a language model. Backend tests **940**, frontend
**107**. See the session section below the Resume block.

Updated again 2026-08-15, later night: **the detector swap question is answered
and the answer is no swap.** `segformerpp_b2` and `wasb` ran over the same
1,485 annotated frames and were measured under the identical seeded protocol:
b2 gives 88.35 percent [86.62, 89.88] and wasb 86.60 [84.77, 88.24] against
b0's published 87.88 [86.12, 89.44], so nothing separates at 5 px and b0
stays. One post hoc observation is recorded and deliberately not acted on:
the beyond-20-px tail that drives the 3D scene's impossible steps orders
wasb best and b2 worst, but choosing on that after reading the ladder would
be picking the criterion to fit the preferred outcome. `eval_runs` holds
**66 rows**. See the candidate model section beside `ball_detection_rate`.

Updated again 2026-08-15, after the candidate measurement: **the owner
granted an illustrative fit mode for the 3D scene, and it ships disclosed.**
With the swap path closed by measurement, the owner chose fabricated display
arcs behind a toggle over leaving the scene as it stands, and rejected the
undisclosed version. The amendment's conditions, all implemented: the mode
defaults off and resets on every load; fitted arcs are per segment quadratic
least squares (`frontend/src/lib/arcFit.ts`, 19 tests) that never bridge a
detected bounce or frame gap, and **at a detected bounce the two arcs are
pinned to one meeting point at table height, at the bounce detector's own
measured x_m, y_m placement** (the trajectory payload now carries the
placements; the midpoint of the neighbouring points is only the fallback
for a contact without one), so the fabrication lands exactly where the
detected bounce was; the fit's input excludes a point whose implied speed
to both neighbours exceeds 40 m/s, above any recorded smash, which is the
competitor's outlier rule applied to the fit input only while the excluded
point still draws as a dot; the curve is sampled at four points per frame
so it renders as a curve; they render dashed in a colour nothing measured
uses, under a watermark that travels with the canvas ("Illustrative fit,
not the measurement"); the follow ball rides the fitted curve in the fit's
colour rather than the measured cyan; every measured point stays on screen
as a dot in its honest colour; and nothing downstream reads a fitted value.
**The cost, stated as the amendment requires**: the project now renders a
fabricated curve at all, and the defense against a screenshot of it
circulating as the reconstruction is the watermark and nothing else.
Backend tests 966, frontend 139. Found while wiring it: `bounces.x_m` is
documented in migration 0001 as "metres from near-left corner" while the
bounce handler writes signed table centred values (`side` is "near" when
x_m < 0); the code convention is the real one and the migration comment is
stale, left in place because migrations are immutable history.

Two display additions beside the mode, both measured data and not part of
the amendment: while following a rally the drawn path is **windowed to the
trailing 2.0 seconds of footage** (windowing, not removal: the full match
view draws everything and scrubbing re-reveals), and **detected bounces now
draw on the 3D table** as translucent discs at their measured placements,
appearing as the playhead reaches them, off table contacts excluded rather
than clamped exactly as the heatmap excludes them.

Two fit defects found by looking at the live scene and fixed the same
night: **an off table contact was pinned at table height**, dragging arcs
into mid air sweeps, and now pins to the floor at its measured placement
(on table contacts pin to the table surface as before); and **a barely
constrained fit could balloon off screen**, so any fit with a sample more
than 0.75 m outside the bounding box of its own input and pins returns
null and the segment renders raw, tested with the constant-height
pathology that produced it. The match page also **auto advances through
rallies during playback, opt in and off by default**: an "Auto-play
rallies" chip in the transport bar (the slot the V3 canvas design leaves in
its chip group), and when on, half a second past the selected rally's end
it selects the next in watch order, across videos included, resuming play;
a paused or scrubbing viewer is never moved. And **the playhead ball now
moves at the display's own rate**: a mesh inside the canvas reads
`video.currentTime` every rendered frame instead of waiting on the 12 Hz
React state, which is where the perceived smoothness gap to the
competitor's replay actually lived (theirs is `clock.elapsedTime % loop`,
a canned cycle that resembles playback; ours scrubs). In illustrative mode
the ball interpolates along the fitted curve in the fit's violet; in the
measured view it snaps to the latest measured position and never
interpolates, the same refusal the 2D overlay makes, and it hides across
real frame gaps. Frontend tests 140.

**The amendment was widened by the owner the same night, explicitly
accepting deeper fabrication, and the illustrative heights are now
ballistic.** The cause is measured: over all 27,623 reconstructed points
the median height is **0.299 m against a 0.76 m table surface**, with only
13.9 percent of points above the table, so any curve faithful to the
measured z sags under the table between contacts. That is uplift's
documented height failure (5 to 72 cm off at annotated contacts), distinct
from the detector's 2D jumps. In illustrative mode the height now carries
**no measurement at all**: between two pinned contacts it is the gravity
parabola fixed by the pin heights and the measured flight time, apex
g T^2 / 8, no free parameter; with one pin the curvature is fixed at -g
and only the launch slope is fit; with no pin or no timestamps the least
squares height stands. The fit sanity bound exempts a ballistic z, which
is bounded by construction and is supposed to leave the broken heights
behind. The legend says "height from contact timing and gravity alone".
**What was kept against the owner's "everything, fabrication is alright"**:
the watermark, the legend disclosure, the measured dots (fainter), the
untouched measured view, and nothing downstream reading a fitted value,
because the README's differentiator claim is falsifiable by reading the
source and an unmarked fabrication would make it false. Bounce discs on
the table gained a soft halo so overlap reads as density. Frontend tests
143.

**The ballistic arcs lasted one viewing and the mode is now a table plane
trace, 2026-08-15 latest.** The owner watched the ballistic ball and found
it inaccurate, and the cause is arithmetic: **167 detected bounces over
242 rallies**, so a "contact to contact" segment spans unseen racket hits
and gravity over a 2 second span puts the apex at 4.9 m. Contacts are too
sparse to hang physics on, and the owner directed un-anchoring. What
replaced it is the competitor's own real-data move done on cleaned rather
than deleted input: `smoothTrace` in `lib/arcFit.ts`, a Catmull-Rom spline
THROUGH the jump-cleaned track (not a fit that averages it), drawn on the
table plane at no claimed height, split only at real frame gaps, synced to
the video clock. The ballistic and quadratic fits stay in `arcFit.ts`,
tested, unused by the scene. The disclosure set is unchanged: watermark
("Illustrative trace, not the measurement"), legend stating the trace
claims no height, measured dots at their real reconstructed positions,
nothing downstream. Frontend tests 146.

**Last resort, owner directed 2026-08-15 latest: the trace now runs the
competitor's pipeline on our data.** The 3D-derived trace was still judged
inaccurate, and the remaining difference was the source: their trail never
touches a 3D reconstruction, it splines the raw 2D detector track, which
is the same data our video overlay tracks the footage with. So while
following a rally the illustrative trace is now: the 2D pixel track,
cleaned by **their verbatim 80 px both-neighbours deletion** (a deletion
from the drawn line, disclosed; the unfiltered detections still draw on
the video overlay, and a test records the rule's known cost, that it eats
the interior of genuinely fast runs), projected onto the playing surface
through **the pipeline's own calibration homography** where they stretch
interquartile ranges, splined, drawn at no claimed height, ball riding it
at display rate. `ball-track` now serves the newest calibration's
homography (null for uncalibrated sources like 301, where the scene falls
back to the 3D-derived trace); the track window is fetched once at page
level and shared by the overlay and the scene. The watermark and legend
stay, the legend naming the projection and the deletion. Backend tests
968, frontend 151.

**Three corrections after the owner watched it, 2026-08-16 early.** The
first cut projected every detection in the window, and between points the
detector tracks crowd shots whose projections streak metres off the court
(seen in a screenshot; the 2D overlay had solved this same problem by
gating to rally spans and the trace had not). Now: the trace draws **only
inside rally spans and only while the on-screen overlay is on** (the
overlay toggle lifted to the page so both views follow one switch),
clears between points, re-forms at the next rally, and drops any
projection landing further than 6 by 4 metres from the table centre,
which cannot be a ball in play. And the flatness the owner disliked is
answered **their way**: the trace splits at screen-space lows, the
competitor's own bounce definition, and each hop arches under a
decorative capped parabola (ballistic apex for the hop's duration, capped
at 0.8 m, `ARCH_CAP_M`), which measures nothing and the legend says so.
Frontend tests 154.

**The match page port landed 2026-08-16: V3 Stage and Rail, with the
reconstruction collapsed by owner decision.** The port began as V2 on the
owner's recorded lean and was corrected to V3 (peaceful-sand-1073) when
the owner said V3 was the pick; the V2 groundwork carried over. Against
the real components rather than the comp's mock data: the page sits on
the dim AmbientBackdrop arena ground (`cul-slug` and `cul-netline` added
to globals, token based, no hotlinked assets); a slim header, with the
**title plate floating on the footage itself** inside VideoStage's scrim;
the transport, toggles and readouts merged onto one glass console
overlapping the stage's lower edge, every control and readout the same
element it was; and the right third is the **honest analytics rail**:
counts never divided, the rally durations as a selectable bar strip
stating its basis, the real `BounceMapPanel` (off table counted and
excluded), and **two real ClaimCards** where the comp hand drew them,
`ball_detection_rate` measured and `stroke_side_accuracy` gated, fetched
from `/evidence/headline` so the four slot contract is `Claim.tsx`'s to
enforce, exactly where the competitor prints invented scores. The rally
list keeps its place under the rail. The reconstruction section is
**collapsed by default** behind a Show control, present and one click
away, never deleted, with a note saying why. The claim guard held: no
chart or claim component's logic touched. Frontend tests 154, tsc clean.

Three owner feedback fixes on the port, same night: **the skeleton layer
now draws only the players.** The pose model reports umpire and crowd as
readily as players (it has no reason not to), so `largestPeople` in
`lib/overlay.ts` filters the drawing to the two largest figures by
keypoint bounding box, a display filter that is disclosed twice: the
People readout says "2 drawn of N found" whenever the model found more,
and the overlay's own text says who is filtered and why. Doubles footage
would need 4 and the corpus has none. **The duration bars were invisible,
not empty**: hairline grey on the dark glass; now accent tinted at rest.
**The wall of text under the console folded into a disclosure**: the
headline sentence ("A marker is not evidence the ball is there") stays
always visible as the summary and the full paragraph opens on demand,
nothing cut. Frontend tests 157.

**The homepage became a hero page, 2026-08-16, on the owner's direction
that it had been repeating the evidence page.** Reading order: a full
bleed cinematic hero as a title card (the owner then cut the
differentiator paragraph from it too, so the footage gets the screen; the
honesty argument lives where the numbers live), matches next, and the
pooled claims demoted to a closing strip that hands off to the evidence
page. The hero's ground is the project's **second authored
product asset** under amended hard rule 4:
`frontend/public/hero-loop.mp4`, 0.9 MB, a 10 s seamless loop. Provenance:
generated 2026-08-16 on Higgsfield (Seedance 2.5, 1080p, 5 s, free
generation on the owner's account), prompt "dark empty table tennis arena
at night, single cold spotlight over the table, teal rim light, dust
motes, no people, no text", then re-encoded here from HEVC to H.264
yuv420p with the clip ping-ponged (forward plus reversed) so the slow
push-in breathes instead of snapping at the loop seam, audio stripped.
The video is decorative and dark theme only, with the committed arena
still as its poster, so the page is identical when the file is absent.
The **third authored asset** joined it later on 2026-08-16:
`frontend/public/hero-orbit.mp4`, 1.9 MB, the pointer-scrubbed hero.
Provenance: generated on Higgsfield (Seedance 2.5, 1080p, 5 s, the free
generation on the owner's account), prompt "slow constant-speed orbital
arc shot, camera circling 90 degrees left to right around a dark empty
table tennis arena at night, single cold overhead spotlight, teal rim
light, scene completely frozen, nothing moves except the camera, no
people, no text, no logos", then re-encoded here to all-intra H.264
yuv420p at 720p (every frame a keyframe, which is what makes pointer
scrubbing land on any instant without seeking to a distant keyframe
first), audio stripped. Hover-capable viewers scrub the camera arc with
the pointer; touch and reduced-motion viewers keep the original loop
untouched.
The type system also gained its display voice: **Bebas Neue via
next/font as `--font-display`**, used for the hero wordmark; the owner
called out that the mono did not fit at display size, and the fix keeps
the mono as the exclusive voice of measured values.

**The duration chart's real empty-case, found by driving the product in
the browser**: the bars rendered on the 20 rally match and at exactly
zero width on the 129 rally one, because 128 four-pixel flex gaps exceed
the card's width and flex-1 bars absorb the whole loss. Hairline gaps
(`gap-px`) fix it at every corpus size; verified live on both matches.
The lesson is the standing one: the suite cannot see a layout collapse,
only the rendered page can.

**Paused by the owner 2026-08-16 after the span-gated version still showed
inaccurate streaks.** Read the arc of this before resuming: quadratic fits
sagged, ballistic soared, the 3D flat trace inherited uplift's horizontal
error, and the 2D projected trace still streaks, which means the residual
error is in the detections and calibrations themselves rather than in any
rendering choice. The next lever for this surface is better input, not a
fifth curve: bounce labels (bounce_placement_rate is gated 0 of 150) or
scrutiny of the per-video homographies. Everything built stays behind the
off-by-default toggle with its disclosures.

Updated 2026-08-16, afternoon and evening: **the UI consistency pass closed,
the players thread became a product surface, and the repository is renamed.**
In order:

- **Every remaining dashboard surface speaks the match page's language**:
  analytics, evidence, matches index, players, compare, jobs, settings,
  sign in, and the label tool's shell (the LabelTool interior is deliberately
  left for a session with the owner driving; hard rule 6 lives in it).
  Mat-panel glass, cul-slug headers, netline rails, AmbientBackdrop grounds,
  primitives everywhere, and the claim guard held throughout. The Settings
  model rows were found factually wrong and corrected against the worker
  config: ball detection is `segformerpp_b0` (b2 and wasb listed as
  candidates measured, no swap earned) and pose is
  `keypointrcnn_resnet50_fpn`, where the page had claimed b2 and "not
  chosen".
- **Players are linked to their matches by the titles both were derived
  from.** Migration `0007_match_players.sql` adds the join table with
  `title_side` (which side of the ' vs ' named them, a title fact;
  `player_near`/`player_far` stay null because a title has no spatial
  fact), and `scripts/link_players.py` fills it by re-parsing the stored
  verbatim titles with the derivation parser: 12 links over 4 matches,
  case-insensitive because the dedup was.
- **Match cards carry each broadcast's own thumbnail**, computed from
  `videos.source_url` into the video's YouTube thumbnail URL and hotlinked
  by the browser. Nothing fetched server side, nothing stored beyond what
  provenance already held, strict 11-character id parse with None over a
  guess.
- **Player portraits are WTT's official headshots, hotlinked as
  citations.** Migrations `0008_player_portraits.sql` and
  `0009_portrait_sources.sql`: each player row cites their WTT profile page
  (`playerDescription?playerId={ittfId}`) and stores the CDN headshot URL
  (`photofiles.worldtabletennis.com/.../200px_webp/...`, 200x320 cutouts,
  the only size served). A stored edited copy would be a redistributed
  derivative and stays banned; the theme grade is `.cul-portrait` in CSS,
  applied by the viewer's compositor. The owner visually confirmed all ten
  faces on 2026-08-16 and `--confirm-all` stamped them and filled
  `players.ittf_id` in the same step, because the id is the same identity
  claim as the face. Two traps recorded: our "Lutz" is Charlotte, not her
  sister Camille (both play; the French federation's Havirov 2025 entry
  settles it), and title order predicts image side wrongly (three of ten in
  the earlier broadcast-thumbnail candidate set).
- **Player hero pages exist** at `/dashboard/players/[id]`: display-voice
  name plate, the portrait as a pointer-tilted trading card
  (`PlayerHeroCard`, springs on rotate, parallax, pointer-lit sheen,
  disengaged under reduced motion), the mono facts line with the ITTF id,
  the portrait citation link, the gated `stroke_side_accuracy` ClaimCard
  standing where a comparable product prints a generated scouting report,
  and the player's matches as shared `MatchCard`s. `GET /players/{id}`
  answers 404 for absent and foreign alike.
- **Compare leads with identity**: `MatchOut` carries the players its title
  names (one grouped query) and each side card opens with the two sides'
  portrait stacks facing each other across a "vs" slug. Identity, never a
  ranking.
- **The homepage hero is interactive twice over.** `HeroStage` gives the
  arena pointer parallax and a cursor-following spotlight, and the ground
  for hover-capable viewers is `hero-orbit.mp4` (provenance above): pointer
  X drives `video.currentTime` through a soft spring, so the mouse swings
  the camera around the arena. The generated arc is compositionally
  asymmetric, so the scrub rests on the shot's symmetric frame (3.2 s of
  5.04, picked by eye from its own frames) and reaches an equal span either
  side; the lopsided head of the shot is never shown. Framer trap paid for
  and recorded in the component: setting a `useSpring` follower directly is
  version-ambiguous and silently did nothing, so both interactive
  components drive the source motion values. React trap likewise: two
  `<video>` branches in one slot must be keyed or React reuses the DOM node
  and the browser ignores the swapped `<source>`.
- **Small standing nits closed**: the ThemeToggle aria-label hydration
  mismatch (the label is mounted-gated now), the rally chart's clipped
  median label (top margin), `*.err` logs gitignored, and the players page
  pluralises "1 match".
- **The repository is renamed**: `github.com/MichaelYeh507/edgeball`,
  decided and executed by the owner 2026-08-16; the old URL redirects, the
  local remote is updated, and repo-identity references in README,
  PRODUCT.md and the API title are updated. The local checkout directory
  keeps its path until the owner renames it outside a session. The nav
  wordmark is in the display voice under owner review.
- **Higgsfield state**: the orbit take consumed the free generation; the
  composer then priced the next at 45 credits, so the second planned shot
  (a scroll push-in) is held pending the owner's credit check.

One correction to this file's own record, found while staging the orbit
asset: **`hero-loop.mp4` had never actually been committed.** The blanket
`*.mp4` gitignore silently swallowed it, so the published homepage has been
falling back to its poster since the hero shipped, and this file's "authored
asset" language described an intention rather than the repository. The
designed degradation is why nobody saw it. Both hero videos now carry
explicit gitignore negations with the amended hard rule 4 justification
commented beside them, and are tracked as of the 2026-08-16 evening commit.

Tests **998 backend, 157 frontend**, each suite run alone.

Updated 2026-08-16, night: **the Phase 6 publish work ran.** What exists now,
all uncommitted pending the owner's review:

- **The README is at its final form**: demo GIF above the fold, the fourth
  metric and the candidate measurement added, pose pass in the cost table,
  `pytest -q` and vitest output quoted verbatim from runs made the same
  evening (998 passed in 252.24s; 157 passed), the ten built surfaces
  replacing "Not built", the 3D impossible-steps finding and the sign-in
  gate added to limitations, and setup naming migrations 0001 through 0009
  by name with the glob warning and the four optional derivation scripts.
- **The demo media exist, remade once on the owner's direction.** The first
  GIF was an action-recorded walkthrough (35 frames, 7.9 MB) and the owner
  called it laggy; the replacement separates concerns. `docs/demo.gif`
  (3.8 MB, 32 frames at a uniform 10 fps, 1100 px) shows only the animated
  thing: rally #34 of the Chongqing match, the owner's chosen segment,
  captured by seeking the video 0.1 s per frame through the page's own
  player and assembling with ffmpeg, so the motion is smooth by
  construction. The non animated surfaces are stills: `docs/evidence.jpg`
  (the six pooled cards, measured and gated) and `docs/home.jpg` (the
  hero). The README's media block now follows the competitor's structure:
  GIF, evidence still, home still, each captioned.
  **One question is the owner's at commit time**: the GIF contains
  broadcast footage frames inside our UI. Amended hard rule 4 names
  "screen recordings of our own UI such as the Phase 6 demo GIF"
  committable, and the corpus media ban is absolute; the two meet exactly
  here and nobody has ruled on the intersection. The stills carry no
  broadcast pixels.
- **`docs/SETUP-GUIDE.md` is current**: the migration table carries 0006
  through 0009, a new step 2b documents the derivation chain
  (link_matches, derive_match_titles, link_players, set_player_portraits,
  every one degrading to a designed empty state), and the step 9 checklist
  reads 0009.
- **The fresh-clone path was walked for real** from
  `github.com/MichaelYeh507/edgeball` on this machine: backend venv 5s,
  torch install 92s (pip cached; a first-time download is ~2.4 GB and can
  exceed the five minutes on its own), full requirements at 160s,
  `torch 2.6.0+cu124 cuda True`; frontend `npm install` 37s and all 157
  tests pass in the clone. No `.env` in history, one remote, both
  `.env.example` files present, tracked media is exactly the three
  authored assets. **One trap found**: a clone under a deep path fails
  `pip install` with WinError 206 (setuptools' test egg paths pass
  MAX_PATH); a normal `C:\dev\...` clone is fine.
- **CI was red on the latest push, the cause is found, bisected and
  fixed.** The failure predates this session's work: no push had run CI
  between 2026-08-12 and the 2026-08-16 rename push, and the defect
  shipped with Phase 2b. Reproduced locally under `requirements-ci.txt`
  with no env: 678 passed, 318 skipped, **2 errors**, both in
  `test_run_2b.py`, whose two database backed tests errored connecting to
  the invented ref `postgres.uvwxyzabcdefghijklmn`. Bisection landed on
  `test_db_guard.py::test_deleting_the_variable_does_not_disable_the_scratch_database`:
  it asserts that dotenv repopulates a deleted TEST_DATABASE_URL, but that
  repopulation is **an os.environ write made by dotenv, not monkeypatch**,
  and on a machine where the variable was never set (CI),
  `delenv(raising=False)` records nothing, so teardown leaves the invented
  URL in the environment. The session scoped `db_url` fixture then hands
  it to the only two connection using tests not marked `requires_db`. On
  a dev machine the variable pre exists, delenv records it, teardown
  restores it, and the leak is invisible, which is why 998 pass locally.
  The fix pops dotenv's write in a `finally` inside the leaking test, with
  the mechanism written beside it. Verified: the pair now passes, the
  CI-style suite gives 678 passed, 320 skipped, 0 errors, and the full
  local suite was rerun after the fix.

Two mechanisms were also re-read correctly this session, both previously
misread: **the "two uvicorns racing" pattern is one logical server** (the
venv `python.exe` is a redirector that spawns the base interpreter as its
child; count listeners on the port and compare creation times, never count
`python.exe` rows), and a healthy pytest run was killed on the misreading
before it was understood. And **the media route intermittently answers 503
to a `<video>` element's first requests** (each fresh ticket's first tries;
retries get 206; uvicorn logs none of them and no 503 exists in app code),
which wedges Chrome's media pipeline into readyState 0 with range requests
fine; it recovered by itself within about a minute, twice. The GIF's
footage was stepped with the transport keys instead of playback for this
reason. Both are in memory with their evidence.

Updated 2026-08-17: **both publish commits are on main and pushed, CI green
on each** (9636d21 the Phase 6 publish, 4a822a7 the media remake). The
owner committed the demo GIF, which settles the broadcast-frames-inside-an
-authored-recording question by exercise of the call that was theirs. A
**full-project security review** ran the same session; the posture held
(no secrets in tree or history, ES256 pinned with aud/iss/exp and role
elevation refused, RLS on with policies on all 19 tables, parameterized
SQL throughout, list-form subprocess calls, zero npm vulnerabilities,
backend deps past their known CVEs) and produced four findings, none
blocking, strongest first: **media tickets slide their expiry with no
absolute cap**, so a leaked ticket stays alive as long as its thief polls
it, and tickets appear in the API access logs; **anon and authenticated
hold TRUNCATE (plus TRIGGER, REFERENCES) on every table**, and TRUNCATE
bypasses RLS, exploitable only if some future bug grants those roles
arbitrary SQL; **`source_ref` joins into filesystem paths without
separator checks**, a traversal confined by the forced `_label.mp4` style
suffixes and reachable because any authenticated user can insert their own
`videos` row through PostgREST; and a `Range: bytes=N-M` with M<N yields a
negative content-length, a protocol nit. One question stayed with the
owner: whether Supabase public signups are enabled, which decides what
"any authenticated user" means once anything is deployed.

**The original stack diagram was audited against what was built.** The
spine shipped (Next.js, FastAPI, Supabase, PyTorch via torch.hub,
yt-dlp, OpenCV, three.js, the TrackNet lineage detector, reproduced then
measured). Claude tool calling and SAM 2 were cut on principle, with the
receipts in the spec's ProVision source audit. **The deploy row (Infisical,
Vercel, Render) is the one live remainder**: no Vercel config exists
anywhere, the backend posture is "running locally is the claim", and the
open decision is whether Edgeball gets a public deployment. The trap to
carry into that decision: a hosted API serves broadcast footage bytes,
which is the GIF rights question at full scale plus 13 GB of corpus on a
public host. The middle path on the table is frontend plus evidence
surfaces deployed against the real database, with match video pages
degrading to their designed empty states, so the numbers travel and the
footage does not.

Updated again 2026-08-17, evening: **the public site shipped, and Phase 6 is
on temporary closure rather than declared closed.** The owner's words were
"temporary closure", said while moving to another project, so this file does
not record the phase as closed. The exit condition is met and was
**re-measured after the changes**, which matters because the earlier walk on
2026-08-16 tested a frontend that no longer exists: a fresh clone of the
published repo installs with `npm ci` in 39.2 s, runs 174 of 174 frontend
tests in 4.9 s, and builds clean in 20.3 s **with no `.env.local` present**,
about 68 s for the frontend against a backend byte-identical to the walk that
measured 160 s. What is still outstanding is the GitHub repo description,
topics and pin, all owner account actions; `homepage` is already set to the
Vercel URL.

**The deployment's shape is not the one the block above scoped.** That block
proposed frontend plus evidence surfaces against the real Supabase. The owner
instead chose **a marketing page with no real features**, live at
`https://edgeball.vercel.app`, root directory `frontend`, with
**`NEXT_PUBLIC_PUBLIC_SITE=1` set and nothing else**, so no Supabase and no
API environment reach the published build. That also took the open
public-signups question off the critical path rather than answering it, and it
leaves the security review's hardening trio unimplemented and needed only if
the surface ever widens past static.

Five decisions, all the owner's: no Sign in door; **no numbers on the page at
all**; a dedicated build flag rather than reusing `supabaseConfigured()`,
which is equivalent today but would overload "auth is configured" to mean
"this is the marketing build" and would flip the deployed nav to a dead
workbench the day a Sign in door ships; `docs/demo.gif` not hosted; and a
procedural three.js hero.

**No numbers is load bearing and is tested.** A marketing page cannot carry
`PHASE4-RESULTS`'s caveats, so rally boundary recall read bare looks like a
broken product, and printing only `ball_detection_rate` instead is the
cherry-pick this project exists to refuse. `PublicSections.test.tsx` fails if
any measured figure, percentage or denominator shape reaches the copy.
Nothing on that page can go stale as a consequence.

**Two traps that cost real time, recorded so they are not rediscovered.** All
ten section 9 routes are still BUILT on the public build and were verified
serving a full workbench nav with no API behind them, so `next.config.ts`
redirects every `/dashboard*` route to `/` when the flag is set; without it
the deploy contradicts its own premise. And **empty-string shell env vars do
not override `.env.local`**, because Next treats empty as unset, so a "Vercel
simulation" build that sets them to `""` silently inlines the local values. A
non-empty sentinel is what proves an override took. The deployed bundle was
then checked and carries neither the Supabase URL nor the anon key.

**Hard rule 4 was applied to third-party 3D models and the hero is procedural
because of it.** A mesh from Sketchfab or free3d carries a per-model licence
(CC-BY-NC forbids commercial use, the Sketchfab Standard licence restricts
redistribution), the amendment covers only assets this project created, and a
branded model carries its owner's trademark whatever the mesh licence says.
Free to download is not licensed to redistribute. The hero is therefore built
from primitives in code and rendered as glowing edges, which also keeps it in
the site's line-art language instead of turning it into a grey product shot.

**Known and deliberately deferred by the owner:** `NEXT_PUBLIC_SITE_URL` is
unset, so canonical, `og:url` and `og:image` all point at the per-deployment
hostname rather than the stable one. One Vercel variable and a redeploy.

`animejs` (MIT, no runtime deps) joined the frontend stack for the hero's
assembly timing. Tests are **998 backend and 174 frontend**; the backend
figure is unchanged from 2026-08-16 and no backend file changed this session,
so it stands on that evidence rather than a fresh run.

Updated again 2026-08-12, later the same day: rally segmentation built and
measured, **Phase 2a closed** with one clip producing rallies, 3D trajectories
and bounces as rows through the real job queue, and two findings that were not
being looked for. The detector's visibility flag turns out to be true for every
input, which makes `detections.visible` uninformative and one sentence of
`REPRO-RESULTS` wrong. And uplift's reconstructed heights on real broadcast
footage miss the table surface by 5 to 72 cm at annotated contacts, against 2.7
cm measured on synthetic input, which is the first measurement of a gap this
file previously recorded as unmeasured.

---

## Resume here

Rewritten 2026-08-14 as a handoff, again when Phase 4 closed, again
2026-08-15 after the design pass, and again 2026-08-16 after the UI
consistency pass and the players thread. Everything below this section is the
record; this is what a new session needs to know before reading it.

**Phases 0 through 5 are closed, every surface is on the design language,
players are a real product surface with cited portraits, and the repository
is `github.com/MichaelYeh507/edgeball`. The next work is Phase 6 publish.**
`eval_runs` holds **66 rows**: 58 plus the 8 candidate model rows added
2026-08-15 later night, which answered the swap question with no swap. The
2026-08-16 digest entry above lists what the last session added: match
thumbnails and player portraits as hotlinked citations, `match_players` and
the player hero pages, compare identity headers, the interactive homepage and
player heroes, and the rename. Phase 4 was the checkpoint: stopping there
leaves a defensible project, which is why it was built before the frontend.

**The product layer session, 2026-08-15 evening.** What changed, each verified
through the running app rather than asserted:

- **The material treatment is in the repo**, not only on the canvas. Two
  frames were built on MagicPath against the real 58 rows, the owner approved
  the restyle, and it was ported into `components/ui/card.tsx` and
  `globals.css`: translucency, backdrop blur, inset specular, inner accent
  glow, accent tinted shadow, top sheen, and a 0.5px gradient hairline via
  mask-composite. A gated card now carries the same mass as a measured one,
  with a hatched value well and a tick gauge instead of a filled bar. The
  guard held: `lib/claim.ts` and `components/charts/` untouched, `Claim.tsx`
  changed classNames plus approved presentational wrappers only, and every
  claim test passes.
- **The nav is coach first**: Matches, Players, Compare, then a divider, then
  Evidence, Label, Jobs, Settings. The old order led with the pipeline's view
  of itself, which was most of why the product read as a developer tool.
- **The video page has visible transport controls**: rally step, frame step,
  play and overlay toggle as buttons calling the same functions the keys call,
  with the key taught in each tooltip.
- **A homepage exists at `/`** where a redirect to evidence stood. The
  redirect's argument is kept: signed in, the first content section is the
  headline claims through `ClaimCard`. Signed out it shows no numbers at all,
  because anon reads return zero rows and hardcoded copy goes stale. Loading
  states are skeletons, deliberately unlike gated cards.
- **The product is named Edgeball in the UI.** Repo, README and docs kept
  tt-platform at the time; the owner decided the rename on 2026-08-16 and the
  repository is now `github.com/MichaelYeh507/edgeball` (GitHub redirects the
  old URL).
- **Hard rule 4 was amended by the owner**: authored product assets at 10MB or
  less may be committed; corpus media, weights and `.env` stay banned. First
  asset: `frontend/public/ambient-arena.webp`, an arena still generated with
  the MagicPath CLI, animated by CSS drift and breathe in the
  `AmbientBackdrop` primitive on the sign in and matches surfaces.
- **The torchvision pose engine exists**, `src/engines/pose_torchvision.py`
  behind the `PoseEngine` protocol, with 9 tests against an injected fake
  model. Its joint scores are raw heatmap values and not probabilities, and
  the module says so. Still to do: a `poses` migration, a worker handler, and
  the skeleton drawn on the video. **Backend 940, frontend 107.**
- **fal.ai video generation is researched and deferred.** Free tiers all
  watermark; pay per use is about a dollar for the candidates. The script is
  `backend/scripts/fal_generate.py`, reading `FAL_KEY` from `backend/.env`,
  which is not yet set. The CSS motion ships meanwhile.
- **Two owner decisions recorded**: player and match names may be derived from
  the source video's own title as provenance, distinct from the scoreboard
  inference that stays declined. And a second review of ProVision, this time
  its backend, confirmed the hard rule 2 bans from source: asserted ideal
  joint angles behind the form score, a synthetic 45 to 95 confidence band
  where pose is missing, and a model generated matchup radar.

**Why `ball_detection_rate` jumped the queue, and what it gave, 2026-08-15.** The
reconstruction was shown to be broken by three independent measurements and then
diagnosed: **nine in ten physically impossible 3D steps sit on a 2D detection
that jumped**, so the fault is the detector rather than uplift. And the ground
truth for measuring the detector turned out to be on disk already, unread:
TTHQ's `*_cut_keypoints.csv` carries per frame ball centres, **1,556 of them on
holdout videos 01, 03 and 10** against a gate of 500 seeded before any result
existed. It is the cheapest remaining measurement and it is about the stage now
known to be at fault. Both sections are below.

| Metric | Value | 95 percent interval | n |
|---|---|---|---|
| `rally_boundary_recall` | **0.465** | 0.397 to 0.534 | 93 / 200 |
| `rally_boundary_precision` | **0.195** | 0.162 to 0.233 | 93 / 476 |
| `rally_boundary_median_offset_frames` | **+12.0** | 8 to 15 | n = 93 |
| `ball_detection_rate` | **0.879** | 0.861 to 0.894 | 1305 / 1485 |

Added 2026-08-15: `ball_detection_rate` at a 5 px tolerance, about one ball
diameter, against TTHQ's own ball annotations on holdout videos 01, 03 and 10.
Its tolerance was fixed after the ladder was computed and the row says so; the
full ladder travels in its config. See the section below before quoting it.

Both seeded rally gates ask for 100 and both denominators clear it. The offset is
signed, produced minus labeled, and censored at the tolerance because it exists
only for matched pairs. **Never quote any of these without its denominator**, and
never quote the median without saying it describes the 93 that matched rather
than the 107 that did not.

**Three things about how those numbers must be read**, all in
`PHASE4-RESULTS.md` at length.

1. **It is a joint test and cannot be split.** Uncensored, starts are opened a
   median **31 frames** early and ends closed **19** late against a ±30 frame
   tolerance. Recall measures whether the segmenter found the rally **and**
   whether it agrees about which instant the rally begins. 0.465 is not the first
   alone. **The two halves have different owners**: on starts the segmenter
   disagrees with two humans who agree with each other to 0.0 frames; on ends our
   own protocol is the outlier and TTHQ and the segmenter agree to +2.
2. **Precision is bounded at 0.420 by over production**, since 476 productions
   against 200 labels cap it whatever the placement. It reached 46.5 percent of
   that ceiling. Decomposed: **383 false positives = 276 surplus by count + 107
   missed on placement**, so a perfect boundary definition is worth at most 2.15x
   and **72 percent of the false positives are beyond the reach of any definition
   change**. 256 of 383 sit in footage a human watched and marked nothing in.
3. **The labeling is complete, checked against a number from outside this
   measurement.** Labeled rallies cover 11.5 percent of the examined footage
   against the 10.7 percent measured for broadcast footage on 2026-08-11. So an
   unmatched production in unmarked footage is a real false positive rather than
   a rally nobody wrote down. The segmenter claims 34.1 percent.
4. **Video 03 carries 40 percent of the label set and returns the worst recall**,
   0.263, so the pooled figure is weighted toward the source the segmenter
   handles worst. It is also the only source that **under** produces, 0.88x
   against 2.29x to 4.62x elsewhere, so the two failure modes do not share a fix.

**One open question was raised and not acted on.** Re-centring the tolerance on
the observed offset would turn a seeded threshold into a dial; restating the
protocol would need relabeling against a frozen set; a second seeded metric with
an offset correction is legitimate but must be seeded before anyone has seen what
it would give, which is no longer true of anything now measured. **This belongs
to whoever owns the exit conditions.**

**Phase 3 closed with its third exit condition missed and waived.** 200 rally
boundaries are labeled and the set is frozen, which is two of the three
conditions outright. The third, 150 an hour, was decided by the project owner on
2026-08-14 after the gap distribution was measured rather than sampled at three
cut points: **the idle cut is the 6.0 to 19.9 minute plateau, the rate is 138.2
boundaries/hr post-fix and 129.6 over all 200, and the condition is therefore
missed.** The waiver is recorded in the throughput section below.

The waiver rather than a passing cut, in one line: the two cuts that clear 150 do
so by depending on a single 6.0 minute gap and on excluding the 44 boundaries
labeled before the tool was fixed, and a pass built on those is worth less here
than a miss recorded honestly.

| | |
|---|---|
| Labels | **200 rally boundaries and 40 replay marks.** Set frozen 2026-08-14T00:51:14Z |
| Structure | 100 rally spans and 20 replay spans, every one paired. No duplicate frames, no unclosed spans, no ambiguous marks. Checked per source |
| Sources | 5 sources across 4 distinct matches: 01, 03, 10, 301, 301@1200-1800. Spec section 11 asks for 3+ |
| Agreement with TTHQ | starts median **0.0 frames** (range -1 to 3, n=12); ends median **-15.0** (range -26 to -4, n=12), a definitional difference |
| Throughput | **138.2 boundaries/hr post-fix, 129.6 over all 200**, at any idle cut in the 6.0 to 19.9 min plateau. Misses the 150 the condition asks for; waived 2026-08-14. Reproducible from `scripts/labeling_rate.py` |
| Footage ready | 278,073 labelable frames, 11 registered videos, all with a labeling copy |
| Worth | 288 boundaries at the pessimistic density, 356 at the optimistic |
| Tests | **840 passing, 0 failed, 0 skipped**, 2026-08-14 after Phase 4 |
| `eval_runs` rows | **54**, written 2026-08-14. Three metrics across the pooled view, five sources, two kinds and ten source by kind cells |
| Evaluation frame set | `Phase 4 rally boundaries, five examined extents`, **78,953 frames**, frozen 2026-08-14T20:14:07Z, digest `e3a56baa...9b33` |

**The set is frozen, so there is no labeling to resume.** A second set would not
be an append and must not be created to work around that. The frame 11249
duplicate this file used to flag is gone, removed by the labeler once the delete
path was fixed, and no frame in the frozen set carries two marks.

**What Phase 2b produced, and what it is not.** 78,943 detections over the five
examined extents in 5.89 GPU hours, then 242 rallies, 242 trajectories and 167
bounces. The segmenter produced **238 spans where 100 were labeled**. That is a
shape check: no matching, no tolerance, no frozen frame set, no `eval_runs` row.
Do not quote it as precision.

| | |
|---|---|
| Produced spans | **238** across the five extents, against **100** labeled |
| Bounce yield, overlapping a labeled rally | 65 of 93 trajectories |
| Bounce yield, not overlapping | 31 of 149 |
| Detection cost | 78,948 frames, 5.89 GPU hours, p50 239.0 to 292.0 ms, all on AC |

**146 of 242 trajectories yielded no bounce and that is mostly segmentation, not
uplift.** The 70 percent against 21 percent split above is why: a crowd shot has
no contact to find. The 28 of 93 overlapping spans that yielded nothing are where
the uplift question lives, and nothing here separates "heights too far out" from
"the span overlaps a rally but is mostly not it".

**The three findings written down before Phase 4 ran, and what the run did to
each.** All three are recorded below at length and none was edited afterwards.

| Written in advance | What Phase 4 measured |
|---|---|
| Our end differs from TTHQ's by a median 15 frames, by definition | **Landed, and then measured directly rather than inferred.** The segmenter's ends sit +15 frames after ours on matched pairs. Compared straight against TTHQ, on footage our protocol cannot influence, the segmenter and TTHQ agree to **+2 frames**. Our end definition is the outlier of the three |
| The segmenter's starts run 17.5 frames early against TTHQ, measured on the head clips 2026-08-13 | **Roughly doubles off the development set.** Past the heads the same quantity is **31 frames**. The head clips are rally segmentation's development set, which is why labeling inside them is refused in the write path. n=11 on the evaluation side, so a gap worth recording rather than a figure worth quoting |
| Source 01 cuts cameras on the serve, so its starts are suspected late and its offsets should be worse than 03's | **Not supported.** Uncensored, 01's start displacement is -27 frames, the second **smallest** of the five sources, so it is not an outlier at all. Its labels are not late either: TTHQ's four starts on 01 sit at a median -0.5 frames from ours. The comparison as stated is untestable regardless, since 03 returned one matched start out of 40. This file first reported the prediction as confirmed with the sign reversed, which was a censoring artifact and is withdrawn |
| Uplift's heights are 5 to 72 cm out at annotated contacts | **Untouched.** Phase 4 measured rally boundaries only, which are the sole labeled ground truth. Still the largest open question, now the largest with no measurement attached |

**Two readings first written here on 2026-08-14 were corrected the same day, both
for one reason.** A matched offset exists only inside the tolerance, so the ±30
window clips the distribution and pulls the conditional median toward zero. Read
as if it were the distribution's own median, it produced a spurious agreement
with a toss flight time and a spurious 01 anomaly. The uncensored pairing is
what `scripts/annotation_agreement.py` computes, and **every cross stratum offset
comparison has to use it**. Censored against uncensored: starts -18 against
**-31**, ends +15 against **+19**.

**The protocol is fixed and must not drift.** It is recorded on the label set
itself, which is what spec section 8 asks for, and summarised in
`SETUP-LABELING.md` section 4. In brief: a start is the **racket contact** that
serves the ball into play, matching TTHQ; an end is the last contact with a
racket or the table; a **replay is not a rally** and is marked with `R` so it
never reaches the gate; a **service let is a rally** and is marked with `N`,
which does count; ambiguity is flagged with `A` rather than guessed.

**The Phase 4 match tolerance was seeded 2026-08-13, before any result existed,
and was used unchanged.** Same kind, within 0.6 s, assigned one to one. That is
30 frames on the four 50 fps sources and 18 on video 03. `eval_runs` was empty
and `src/eval/harness.py` did not exist when it was set, which is the property
that made it a seeded threshold rather than a dial. It has now been applied and
is still not to be revisited: any figure recomputed under a different value has
to be restated or withdrawn rather than quietly replaced.

**Still open, going into Phase 5.** Uplift's heights on real footage remain 5 to
72 cm out at annotated contacts, unmeasured at volume, and it is the largest open
question. There is still **no shot change signal**, so the segmenter cannot tell
a replay from live play; Phase 4 put a number on what that costs, since precision
is bounded at 0.420 by over production alone. Two immutability triggers still
read under the caller's RLS. The database password is unrotated by a deliberate
recorded decision. The throughput question is closed by the waiver above, and the
question of whether recall should be measured against a definition corrected
boundary is open and belongs to the project owner.

The TTHQ agreement check was held back until the freeze, on purpose, so that
showing the labeler their offsets could not have them correct toward it. It ran
immediately after and its results are above.

---

## Phase status

| Phase | State |
|---|---|
| 0 unblock | Closed |
| 0.5 reproduction | Closed. PCK reproduced, preprocessing at 1.71x, failure modes characterised |
| 1 foundation | **Closed 2026-08-11.** Both exit conditions met, below |
| 2a pipeline on one clip | **Closed 2026-08-12.** The exit condition is met on video 10: rallies, trajectories and bounces, as rows, below |
| 3 labeling tool | **Closed 2026-08-14.** 200 rally boundaries and 40 replay marks across 5 sources and 4 matches, set frozen. Two of three exit conditions met; **the throughput one missed at 138.2/hr and waived by the project owner**, below |
| 2b pipeline at volume | **Closed 2026-08-14.** Both passes ran across all five examined extents: 78,943 detections in 5.89 GPU hours, then 242 rallies, 242 trajectories and 167 bounces. The 9.3x saving does **not** apply to Phase 4's footage, for the reason in the Phase 2b section |
| 4 measurement | **Closed 2026-08-14.** Three numbers exist in `eval_runs` with intervals: recall 0.465 [0.397, 0.534] on 200 boundaries, precision 0.195 [0.162, 0.233] on 476 productions, median offset +12 frames on 93 matched pairs. 54 rows against a frozen 78,953 frame set |
| 5 analytics + frontend | **Closed 2026-08-14.** All ten section 9 surfaces built, with one recorded scope gap |
| design pass | **Ran 2026-08-14 into 2026-08-15**, before Phase 6 so the demo GIF would not record a prototype. Token layer, primitives, dark by default, and the video overlay that closes the Phase 5 scope gap. The visual direction itself is outstanding and waits on `open-design.ai` |
| 6 publish | Not started. README, demo GIF, acknowledgements, limitations, test count. Exit condition is a fresh clone by a stranger running in five minutes |

**Phase 2 was split on 2026-08-12**, into proving the pipeline on one clip and
running it at volume once boundaries are labeled. Rallies are 10.7 percent of
broadcast footage, so detection restricted to labeled rally spans is a 9.3x
saving, and labeling needs no GPU. Nothing about Phase 3 moves; this is a split,
not a reorder.

**Both things blocking 2a were cleared on 2026-08-12.** The worker's main
connection now survives the pooler closing it, and `compute_s` is a distribution
rather than a sum. Both are recorded below.

**What 2a built, in the order spec section 13 asks for**: detection,
calibration, uplift, bounce detection, rally segmentation.

| Step | State |
|---|---|
| detection | Built in Phase 1, runs end to end |
| calibration | **Built.** Homography, camera pose, 55 tests |
| uplift | **Built 2026-08-12.** Upstream's model, our windowing, 41 tests |
| bounce detection | **Built** against 3D input, 31 tests. Fed a reconstruction for the first time on 2026-08-12, which found and fixed a defect in how it locates a contact |
| rally segmentation | **Built 2026-08-12.** Four vetoes, 36 tests, measured on three head clips before any threshold was chosen |
| the exit condition | **Met 2026-08-12.** `detect`, `rally`, `uplift` and `bounce` jobs run end to end through the queue and write rows |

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

**0005 applied to main on 2026-08-12** and read back from `pg_attribute`. It is
comments only, on `detections.visible` and `detections.confidence`, and it exists
because both columns meant something other than what a reader would assume. See
the segmentation section below. Scratch gets it from the test fixture. The exact
tuple in `test_migrations.py` was edited to admit it, which is the tripwire
working as intended rather than a formality: two tests are parametrised over
that list and both gained a case.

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

**931 backend collected. 931 passed, 0 failed, 0 skipped** against the scratch
project on 2026-08-15 after `ball_detection_rate`, in 251 s, plus **107 frontend
tests** under vitest. It was 904 and 30 at the Phase 5 close; the design pass
added **24 backend** for the ball track route and **61 frontend** for the
palette, the overlay arithmetic and the `Stat` guard.

**Two concurrent pytest runs cannot both pass**, found 2026-08-14. The fixture
truncates a shared scratch schema, so a second run mid flight produces a spray
of `psycopg` errors that look like a regression and are not. Run the suite once
and alone before believing a failure. The backend was 212 at the Phase 1
close, **412 at the Phase 2a close on 2026-08-12**, 640 at the Phase 3 close,
728 at the Phase 2b close and 840 at the Phase 4 close.

**The 64 added by Phase 5** are 13 for the evidence surface and its gate, 21 for
the analytics distributions including the off table exclusion, 14 for the stroke
classifier on synthetic keypoints, 10 for the queue, and 6 for the match routes.
The frontend 30 cover the claim formatter, the card that renders it, and the
rally duration constants.

**The 112 added by Phase 4** are 40 for the matching rule in
`tests/test_harness.py`, 17 for the median and its order statistic interval, and
42 in `tests/test_phase4.py` that execute the real SQL against the real
migrations, and 13 for the three way annotation comparison. **Thirty eight
mutants, every one caught**, and two of them found real
defects rather than confirming a fix: a source guard in `_candidate_pairs` that
could never fire because the caller already partitions by source, and a
determinism test whose fixture contained no tie for the tie break to decide. A
third defect was caught by the database tests before the run reached main:
`generate_series(%s, %s)` raises `AmbiguousFunction`, because psycopg sends a
small Python int as `int2` and there is no smallint overload. Every frame number
here fits in a smallint, so it would have failed on every input. See
`PHASE4-RESULTS.md`.

One full run on 2026-08-14 reported 1 failed and 6 errors in
`test_api_routes.py`, all `OperationalError: server closed the connection`. The
module passes alone and the next full run was clean, so it is the pooler
closing an idle connection, which this file documents at length above, and not a
regression.

The 728 figure was measured the same way, with `TEST_DATABASE_URL` and
`TTHQ_ANN_DIR` both set and the torch.hub cache present. The 88 added at that
point were
Phase 2b: **18** for the labeling rate arithmetic that the throughput waiver
rests on, **21** for keypoint camera selection including three that pin the
camera structure of 01, 03 and 10 against the real annotations, **14** for the
hand labeled keypoint gate, whose central case is that a mirrored table is
invisible to the reprojection residual, **33** for the run script, and **2** for
the media resolution defect that stopped the run.

**Eight of those were written after a defect got through, and all three defects
were invisible to the suite for the same reason: nothing executed the thing.**
`run_2b.py` selected a `result` column that `jobs` has never had and crashed on
it after a 38 minute detect job had succeeded. The `detect` handler resolved
media through the manifest-only resolver, so no range fetched source could be
detected at all. And the resume rule matched `uplift` and `bounce` on job
history, which skipped a source carrying Phase 2a jobs and left 16 of its 20
rallies with no trajectory. One was a string in a query no test ran, one was a
code path no test reached because every earlier detect job used a plain manifest
key, and one was a rule that looked right until a source had history older than
its own rows. Each now has a test that executes the query or reads the source
rather than asserting about it, and each was checked by mutation.

The 640 figure was measured on 2026-08-13 the same way. It was 630 earlier that
day, and the 10 added were the three labeling defects below: 7 asserting the CORS
preflight per method, and 3 net on media ticket renewal. The 218 added by Phase 3 are, roughly: 62 for
`fetch.py --range` and the corpus, 31 for token verification, 67 for the
labeling routes against real Postgres with RLS applied, 24 for the development
frame window, 22 for the labeling media copies, and 10 for media tickets.

The paragraph below describes the 412 era and its arithmetic is kept as the
record of that point rather than restated. **412 collected, 412 passed** against
the scratch project on 2026-08-12. The 53 added since 359 were **36 for rally
segmentation**,
which need neither a database nor torch, **13 for the Phase 2a handlers**
against real Postgres, **2 for what upstream's visibility flag actually is**,
and 2 that appeared on their own: `test_migrations.py` parametrises two tests
over the migration list, so adding `0005` added a case to each.

Of the 411, the rally segmentation tests are the ones that will not move: they
are constructed sequences with the answer written into the fixture. The handler
tests are the ones that would catch a schema change.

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

**There is no shot change signal, and replays are rallies.** Rally segmentation
flags slow motion replays as rallies, because a replay is a rally: on video 10's
head, 3 of the 15 spans produced fall inside annotated `Begin SloMo` spans.
Speed was measured as a possible discriminator and does not separate the two,
median 5.12 m/s live against 4.14 m/s in replay with almost complete overlap,
because a replay is both slowed and zoomed and the two cancel in pixels. The
signal has to come from the camera rather than from the ball, which means table
keypoint detection, which is not built. **This bears on Phase 2b**, whose 9.3x
saving assumes detection runs only inside rally spans and that replays are
outside them.

**Uplift's heights on real footage are 5 to 72 cm out at annotated contacts**,
measured for the first time today, against 2.7 cm within two frames of a contact
on synthetic input. It cost 11 of 14 bounces on the three rallies the pipeline
has produced. See the exit condition section below. Nothing is changed in response,
because the alternative on the table is widening a physical bound to improve a
count, and this is the largest open question going into Phase 4.

---

## Decisions overruled, with their cost

**The design pass ran on 2026-08-14, and the scope gap is closed.** What
follows is what it changed, what it found, and what is still hand built.

**The token layer exists and the zinc scale is gone.** `app/globals.css` now
defines surface, line, ink, accent, caution and alarm roles under `@theme
inline`, re-pointed by `.dark`, plus a three value radius scale and an elevation
scale. Re-measured after the pass:

| | before | after |
|---|---|---|
| `rounded-xl border border-zinc-200` hand written | 15 | **0** |
| `border-zinc-200` | 36 | **0** |
| any `zinc-` utility anywhere in `src` | many | **0** |
| radius values in use | 6, no scale | **3 named**, plus `rounded-full` and two swatch end caps |
| `components/ui/` | did not exist | 7 modules |

**Eleven panels are still hand built** from token classNames rather than from
`Card`, and five files import the primitives. That is the honest state: the
colour layer landed everywhere and the component layer landed on the surfaces
the brief prioritised. The rest is what the design tool is expected to land on.

**Two contrast ratios already in the file were wrong, and a test found them on
its first run.** `--viz-series-1` was annotated `3.64:1 on white` and is
**4.42:1**; its dark counterpart was annotated `4.55:1` and is **5.47:1**. Both
understated, so nothing had rendered less legibly than claimed, and neither
colour moved. They are corrected in place with a note saying what they used to
say. `frontend/src/lib/palette.test.ts` now reads `globals.css`, parses the hex
values and recomputes every ratio written beside one, so a colour edited without
its number fails there.

**A modelling error in the new palette was caught the same way.** The first
draft numbered a tinted fill as `surface-3`, which implied an elevation ordering
the colour did not have: in the light theme it sat *darker* than the panel above
it. The monotonicity assertion failed, the fill moved out to its own `fill` role
with the elevation scale cut to three, and the test now pins both properties
separately. The assertion was not relaxed to admit the palette.

**The overlay spec section 9 asked for is built.** `GET
/videos/{id}/ball-track` returns per frame ball positions and bounce marks over
a window capped at 6,000 frames, and `BallOverlay` draws them on the footage
driven by `requestVideoFrameCallback`, which reports the media time of the frame
actually being presented rather than a clock of its own.

**It found a defect that nothing in the suite could have seen.** `detections` is
keyed by `job_id`, and video 01 carries **four** succeeded detect jobs each
covering frames 1 to 299 plus one covering 7,852 to 29,999; video 10 carries
three small ones and one large. A plain join returns four positions for one
instant, differing only in the seventh decimal because they are re-runs of the
same model over the same pixels, so the overlay would have rendered smoothly and
been wrong about what it was drawing. The query uses `distinct on (frame_idx)`
ordered by `started_at desc, id desc`, and a test builds two overlapping jobs and
asserts one point per frame. Reverting the `distinct on` fails exactly that test.

**A second vacuous pass was caught and fixed in the same file.** The first draft
of its RLS helper called `switch_role` on the `conn` fixture, which is
`autocommit=True`, so the `set local role` it issues lasts one implicit
single statement transaction and is gone by the next query. The reads ran as
`postgres`, which owns the tables and is exempt from their policies, and two RLS
tests passed while asserting nothing. Reverting the fix fails both. The helper
now goes through `as_user`, which opens a transaction.

**A new measurement, and it corrected a caption before it shipped.** The overlay
draws nothing on a frame with no detection, and the first caption written for it
said the marker would "blink out during occlusions and fast exchanges". That is
false. Measured over all 80,936 detection rows on 2026-08-14:

| | |
|---|---|
| rows with a null `x_px` or `y_px` | **0** |
| rows with `visible = false` | **0** |
| frames inside a detect job's range with no position | **0** |
| frames in a video's span with no detect job covering them | **7,552** on 01, **5,504** on 10, 0 on 03, 301 and 301@1200-1800 |

**The detector emits a position on every frame it processes and never declines
to answer.** So a gap in the overlay means no detect job covered that footage,
not that the ball was lost, and a marker being present is not evidence the ball
is there. The readout says so. This confirms rather than discovers: migration
0005 already comments that `detections.visible` is uninformative, and this is
the same fact reaching a surface a reader looks at.

**Overlay polish, 2026-08-15, in response to that review.** Two additions, both
chosen because they need no threshold.

**Keyboard control, reusing the labeling tool's vocabulary rather than inventing
a second one.** Space plays, `J`/`L` shuttle half a second, `,` and `.` step a
frame and ten with shift, arrows jump a second and five with shift, `[` and `]`
step between produced rallies, `O` toggles the overlay. `[` and `]` step between
marks in the labeling tool, so stepping between rallies here is the same idea
applied to what this page holds. The keys are listed on the page rather than
left in the source, because a scrubbing shortcut nobody can find is one nobody
uses. Bound to the window, with inputs and contenteditable handing them back.

**The per frame move, in pixels, in the readout.** `stepIntoFrame` reports how
far the detected position moved since the previous frame, and null when either
frame has no detection, because a distance across a gap is not a distance the
ball travelled.

**This is the honest answer to "one frame in eight the marker is not on the
ball".** `ball_detection_rate` is a corpus figure and says nothing about the
frame on screen. A ball crossing the table moves tens of pixels per frame; a
marker that jumped hundreds has almost certainly latched onto something else,
and `FAILURE-MODES.md` section 2 records what it latches onto. Showing the
quantity lets a viewer see which frame they are looking at.

**Deliberately no threshold and no colour change.** Naming a distance above
which a detection is "wrong" is a metric definition, it belongs to the project
owner, and it would have to be seeded before anyone looked at the distribution.
Reporting the quantity needs neither, so the function has no threshold parameter
to pass one through and a test asserts its arity.

Frontend tests **107**, from 96.

**A second visual review by the owner, 2026-08-15, after the design pass and the
overlay shipped.** Three verdicts, recorded as given rather than paraphrased into
agreement:

1. **The 3D scene is still visibly wrong.** Confirmed rather than disputed: the
   arcs leave the table and dip under the floor because the data does, and
   nothing is smoothed or clipped. This is the measured state, not a rendering
   fault, and the section above says why.
2. **The visual layer still needs work**, to be done with `open-design.ai` or
   another tool. The design pass delivered the token and primitive layers and
   the material treatment was left for it; eleven panels are still hand built.
   The owner asked to be walked through the setup when that work starts.
3. **The overlay is "semi working".** The owner's phrase, and the fairest
   summary of it. What is known about why, all measured:

   - It is **bounded by the segmenter**, recall 0.465 and precision 0.195, so it
     draws nothing on a real rally the segmenter missed and draws over nothing
     on a span it invented.
   - The marker is the detector's own output, now measured at **87.9 percent
     within one ball diameter**, so roughly one frame in eight it is placing the
     ball somewhere the ball is not.
   - It covers only footage a detect job has run over, which is not all of any
     video.

   None of these is a defect in the overlay code. Each is the overlay honestly
   reporting a component measured to be imperfect, which is the intended
   behaviour and is also why it does not feel finished.

**The next work is those three, in the owner's order**, with the visual layer
gated on the design tool being set up.

**`ball_detection_rate` exists, 2026-08-15. The project's fourth measured
metric, and its first about the detector.**

| stratum | n | rate at 5 px | 95 percent Wilson |
|---|---|---|---|
| **pooled** | **1305 / 1485** | **87.88 percent** | **[86.12, 89.44]** |
| 01 | 771 / 898 | 85.86 | [83.43, 87.98] |
| 03 | 162 / 180 | 90.00 | [84.75, 93.58] |
| 10 | 372 / 407 | 91.40 | [88.27, 93.75] |

`eval_runs` holds **58 rows** where it held 54. The gate asks for 500 and the
denominator clears it three times over.

**The denominator is fixed by the annotation set, not chosen by the model.**
Every frame TTHQ marks a visible ball on counts, whether the detector did well,
badly, or flagged nothing. That is deliberately the opposite of upstream's PCK,
which `REPRO-RESULTS.md` records as dividing by the predictions the model itself
flagged, and it is why `eligible_n` is null rather than missing.

**The tolerance is 5 px, about one ball diameter.** A ball is 40 mm by ITTF
2.3.1 and measures **3.5 to 9 px** on this footage, computed through each
video's own homography. "Within one ball of the truth" is the criterion.

**It was fixed after the full ladder had been computed, which is the wrong
order, and the disclosure travels in the row.** The ladder was run as a
diagnostic before any tolerance was named, so nothing could be seeded cleanly
afterwards. Three things limit what that can do:

  - **5 px is not the flattering choice.** 20 px scores 94.41 percent, 6.5
    points higher. The criterion was picked for what it means.
  - **Every tolerance ships inside `config.ladder_hits_by_tolerance_px`**, so a
    reader substitutes their own in one look. Cherry picking only works when the
    alternatives are hidden.
  - **The row carries `tolerance_fixed_after_the_ladder_was_computed: true`.**

Hard rule 3 is not engaged: it governs `claim_gates` thresholds, and `min_n =
500` is untouched. This is a measurement definition, like the Phase 4 match
tolerance, which *was* seeded in advance. This one was not, and says so.

**It replicates Phase 0.5.** The reproduction measured 90.85 percent at 10 px
and 94.21 at 20 px on 743 frames; this gives **91.38** and **94.41** on 1,485
with overlapping intervals, on a different frame set through the ordinary
pipeline rather than the reproduction harness.

**An intermediate figure that would have been wrong was caught by its own
denominator.** Before the extra detect jobs ran, only 348 annotated frames had a
detection and the rate at 10 px looked like 95.98 percent. On the full 1,485 it
is 91.38. The 348 were mostly video 01's head clip and were not representative;
the gate refusing them at 348 of 500 is the mechanism working.

**And the magnitude gap closes.** 5.59 percent of frames land beyond 20 px. An
isolated bad frame produces two impossible 3D steps, one entering and one
leaving, so 2 x 5.59 = **11.2 percent** against the **11.0** measured. Errors do
cluster, so this is a consistency check rather than a proof, but it did not
reconcile on the unrepresentative subset and does on the full one. The largest
error is **1720.2 px**, which is the video 01 frame 971 case `FAILURE-MODES.md`
section 2 records as a row of arena LEDs.

**What made the measurement possible**: 15 narrow detect jobs over 2,003 frames,
all succeeded, 639.8 s wall, p50 300.3 ms, on AC. `scripts/detect_annotated_frames.py`
picks the ranges; covering every gap instead would have been 13,177 frames.
The ground truth is loaded as an **external** label set, frozen on creation
because it is not this project's to append to, citing the TTHQ archive.

**The candidate models are measured and neither earns the swap. 2026-08-15,
later night.** `segformerpp_b2` and `wasb` each ran over the annotated
clusters (18 detect jobs and 2,501 frames per model, all succeeded, on AC,
p50 249 and 220 ms) and were measured under the identical protocol: the same
frozen label and frame sets, the same 5 px headline and ladder, and the
newest-job-wins rule applied within each model's own jobs.

| model | n | rate at 5 px | 95 percent Wilson | beyond 20 px |
|---|---|---|---|---|
| segformerpp_b0, shipped | 1305 / 1485 | 87.88 | [86.12, 89.44] | 5.59 |
| segformerpp_b2 | 1312 / 1485 | 88.35 | [86.62, 89.88] | 6.06 |
| wasb | 1286 / 1485 | 86.60 | [84.77, 88.24] | 4.98 |

**Under the seeded 5 px criterion nothing separates.** The three intervals
overlap almost completely and the rule was swap only if measured better, so
`segformerpp_b0` stays the shipped detector.

**One post hoc observation, recorded as such and not acted on.** The 3D
scene's impossible steps come from the beyond-20-px tail, and there the
ordering inverts: wasb carries the least tail mass and b2 the most. Choosing
wasb for that after reading the ladder would be picking the criterion that
flatters the preferred outcome, the exact move the 5 px disclosure exists to
prevent. If the tail is the quantity that matters, it is a new metric whose
threshold would now be seeded after its numbers were seen, which is a thing
to raise rather than do, and it is hereby raised and left with the owner.

**The candidate rows deliberately do not write the stratum-null row.**
`pooled_claims` serves the newest stratum-null row per metric as the
product's headline claim, and the headline must describe the detector whose
output the product renders. Candidates sit under `model=segformerpp_b2` and
`model=wasb` strata with per source strata beside them, and their
`tolerance_fixed_after_the_ladder_was_computed` is false, because for a
candidate the 5 px headline genuinely predates its ladder. The plumbing is
`--model` on `scripts/detect_annotated_frames.py` and
`scripts/run_ball_detection_rate.py`; coverage checks and the eval_runs
delete are both scoped to one model, so measuring a candidate can never
overwrite the shipped measurement.

**The worker registered no handlers, for the second time, and the documented
command was the thing that could not work. Found and fixed 2026-08-15.**

`python -m src.worker.runner` claimed fifteen queued jobs and failed every one
with `no handler registered for job kind 'detect'`.

**The mechanism is different from the first occurrence and that is the point.**
In Phase 1 the runner simply never imported `handlers`, and the fix was to add
the import. The import was present this time. `handlers.py` reached the registry
with `from src.worker.runner import register`, and under `python -m` the runner
is `__main__`, so Python imported it a **second time** under its real name to
satisfy that line. Two module objects, two `HANDLERS` dicts: the decorators
populated one and `run_one` read the other.

**The fix removes the shape rather than the symptom.** The registry moved to
`src/worker/registry.py`, a module that can never be `__main__`, and both the
runner and the handlers import from it. The aliasing still happens and no longer
matters, because both copies re-export the same dict.

Two smaller changes went with it. `main()` now **exits non zero** when the
registry is empty, because both incidents printed `handlers=[]` on their own
startup line and then went on to claim jobs anyway. And `--check` prints the
registry and exits, so a test can run the real command.

**Neither incident was visible to the suite, for the same reason.** A test that
does `from src.worker import handlers` imports the runner under its real name
and never reproduces the `__main__` aliasing at all. `tests/test_worker_entrypoint.py`
runs the command in a subprocess instead, and adds a structural assertion that
the registry is not defined in the entry point module, checked by mutation:
pointing `handlers.py` back at `runner` fails it.

**This is the seventh instance of the defect class the handoff names**, and the
first where the thing that was not executed was the documented command itself.

**The 3D chaos is inherited from the 2D detector, not manufactured by the lift.
Measured 2026-08-15, and it needed no ground truth.** Each 3D step was paired
with the 2D pixel step on the same frame transition, so no pixels to metres
conversion enters the comparison.

| the 2D step underneath a... | p50 | p90 | max |
|---|---|---|---|
| **physically impossible** 3D step | **300.2 px** | 688.6 | 1605.4 |
| plausible 3D step | **12.9 px** | 45.9 | 302.5 |

**A 23x separation on the median.** Only **328 of 3,021** impossible 3D steps,
10.9 percent, sit on top of a 2D move under 50 px. So roughly nine in ten
impossible reconstructed steps are the lift faithfully reporting a detector that
jumped, and the remaining tenth is where the lift genuinely amplifies.

**The 2D track is mostly sane during play and noise outside it**, which is a
second, independent reason the overlay is gated to rally spans:

| 2D inter-frame step | n | p50 | p90 | over 800 px |
|---|---|---|---|---|
| inside a produced rally | 27,620 | **14.6 px** | 154.5 | 0.66 percent |
| outside one | 52,410 | **76.5 px** | 828.4 | 10.87 percent |

**This reorders the work.** The reconstruction cannot be fixed by improving the
lift, because the lift is not where most of the error enters. The detector is,
and `ball_detection_rate` is the metric that measures it.

**TTHQ ships per frame ball centres, and the detector has been measured against
them once, in Phase 0.5. What has never existed is an `eval_runs` row for it.**

**A claim written in this file earlier on 2026-08-15 was wrong and is withdrawn
the same day.** It said the ball annotations "sat unread" and that the project
had "read past them for months". That is false. `scripts/repro_balldetection.py`
reads them, and Phase 0.5 used them to reproduce upstream's published PCK on a
743 frame split, successfully. `scripts/analyze_failures.py` and
`scripts/tthq_split.py` read them too. What was checked before making the claim
was one loader, `table_keypoints.py`, which reads only the thirteen table
keypoints because calibration is all it is for. Reading past them there is
correct rather than an oversight.

**What is genuinely true, and it is a narrower and better supported thing:**

1. **`eval_runs` holds no row about ball detection.** It holds 18 rows each of
   `rally_boundary_recall`, `rally_boundary_precision` and
   `rally_boundary_median_offset_frames`, and nothing else. So
   `ball_detection_rate` is gated at 0 of 500 and the surfaces that depend on it
   are gated by construction.
2. **The reproduction measured 743 frames, not the footage the reconstruction
   was computed over.** Phase 2b ran across 78,948 frames on five extents. The
   detector's accuracy on that footage is unmeasured.
3. **Ground truth for that footage exists**: 9,867 visible ball centres corpus
   wide, **1,556 on videos 01, 03 and 10**, all `in_tthq_split = 'holdout'`,
   against a gate of 500 seeded before any result existed.

**And the Phase 0.5 failure investigation already characterised what the paired
analysis above rediscovered.** `FAILURE-MODES.md` section 2 records that the
detector fires on "small bright round distractors": a row of arena LEDs at 1720
px error, a white object at a player's hip at 1194 px, and that gross
predictions leave the playing area entirely while correct ones occupy a narrow
band. That is the same phenomenon as a 2D step whose median is 300 px under an
impossible 3D step. **Two independent routes to one failure mode is stronger
evidence than either alone**, and it means the diagnosis rests on prior work
rather than on today's measurement only.

**The owner watched the 3D paths on 2026-08-15 and said the balls fly
everywhere and look nothing like real trajectories. He is right, the renderer is
faithful, and this is the third independent confirmation of the same open
question.** Checked before answering, because "looks wrong" and "is wrong" are
different claims and only one of them is about uplift.

Coordinate ranges over all 27,623 reconstructed points, against a table 2.74 m
long, 1.525 m wide and 0.76 m high:

| axis | min | p01 | p50 | p99 | max | in bounds |
|---|---|---|---|---|---|---|
| x | -4.04 | -2.53 | -0.14 | 2.81 | 3.99 | ±1.37 |
| y | -5.17 | -3.39 | -0.18 | 1.94 | 2.89 | ±0.76 |
| z | -1.10 | -0.75 | 0.30 | 1.17 | 2.22 | 0 to 0.76 |

**A new figure, and it is the most damning one yet: 11.0 percent of consecutive
point pairs are physically impossible.** 3,021 of 27,381 inter-frame steps
exceed 0.66 m, which at 50 fps is 33 m/s, the fastest recorded smash. **212 of
242 paths contain at least one.** The worst single step is **6.06 m in one
frame, 303 m/s**.

That last number is not new in substance. The `in_flight_speed` work of
2026-08-14 measured 8.8 percent of raw inter-frame speeds above 40 m/s and a
worst of 302.94 m/s, and this is the same quantity reached from the other end.
What is new is that it was found by a person looking at the product rather than
by a script, which is the third route to the same defect after the 5 to 72 cm
contact error and the 22.6 percent sub floor rate.

**Nothing is clipped in response and nothing should be.** The scene now states
the followed path's own count of sub floor points beside it, so a viewer
watching one rally is told whether this arc is one of the bad ones rather than
being left to infer it from a corpus wide percentage. Smoothing, clamping to the
table footprint, or dropping the impossible steps would make the surface look
correct and would be the exact substitution of appearance for measurement this
project exists to avoid.

**What this does not tell us is which stage is wrong.** The candidates are
unchanged: 2D detection error amplified by triangulation, the homography, or
uplift itself. Separating them needs labeled ball positions, and
`ball_detection_rate` is gated at 0 of 500. **This remains the largest open
question in the project and it now has three measurements attached and no fix.**

**The overlay is drawn only inside a produced rally, decided 2026-08-15 after
the owner watched it.** Between points the marker skittered around the frame.
The cause is the measurement above: the detector never declines to answer, so on
a crowd shot, a replay wipe or an empty table it still reports whatever it found
most ball-like, and the overlay faithfully drew it. That is worse than useless.
It asserts a ball is at a position when there is no ball in the picture, on the
one surface where a viewer cannot check, and it makes a working tracker look
broken.

**The cost, stated rather than absorbed: the overlay is now bounded by a model
rather than by the footage.** The spans come from the segmenter, whose boundary
recall is 0.465 and precision 0.195, so a real rally the segmenter missed shows
no overlay at all and a span it invented shows one over nothing. That is a
smaller claim than the one it replaces, which was that a ball was wherever the
detector pointed, and the caption on the surface says which model bounds it.
`insideSpan` in `lib/overlay.ts` carries the reasoning and its tests.

**The overlay returns counts and never a rate.** `n_frames_with_a_point` over
`n_frames_requested` would read as `ball_detection_rate`, which asks whether an
emitted position is *correct*, is gated at 500 labeled frames and has zero. The
two travel side by side, undivided, and the caption names the distinction. A
route test asserts no key in the payload ends in `_rate`, `_pct`, `_percent` or
`_ratio`.

**`Stat` carries hard rule 1 into the primitive layer.** It is the one primitive
with a rule rather than only styling: a `value` containing a percent sign with no
`of` prop naming its denominator throws in development rather than rendering.
`ClaimCard` already made this impossible for measured claims, since
`lib/claim.ts` has nowhere to put a bare number; `Stat` was the other door into
the same building.

**`Claim.tsx` and `lib/claim.ts` kept their logic.** Only classNames changed, and
`components/charts/` was swept for classNames alone, verified by a diff showing
zero non-className lines changed.

---

**Phase 5 is closed with one recorded scope gap and one review verdict,
2026-08-14.**

**The gap.** Spec section 9 asks `/dashboard/matches/[id]` for a "video player
with **trajectory overlay**, rally timeline, **bounce markers**". The rally
timeline exists and a separate 3D scene sits below the video. **Neither of the
two things that go on the video was built.** The material for both is already in
the database and unused by the UI: **80,936 ball detections carrying `x_px` and
`y_px` per frame**, on 1920x1080 footage. An overlay driven by
`video.currentTime * fps -> frame -> detection` is real data rather than
decoration, and where a frame has no detection it must show nothing rather than
interpolate something plausible. Recorded rather than quietly dropped.

**The verdict.** The owner reviewed all ten surfaces in a browser, which closes
the gap where nothing had been seen rendered, and judged that the site looks like
a mess. That is a verdict on the visual design and not on correctness: the
gating, the numbers and the tests were not the complaint. The cause is measured
rather than guessed. `rounded-xl border border-zinc-200` is hand written **15
times**, `border-zinc-200` appears **36 times**, six radius values are in use
with no scale, and `frontend/src/components/ui/` does not exist. There is no
primitive layer, so a card was hand copied fifteen times and fifteen cards drift.

**The next work is a design pass**, ordered so that tokens, a radius and
elevation scale, and `Card`/`Button`/`Badge`/`Stat` primitives come first,
because they are the surface any generated design lands on. Then dark by default,
re-validating the chart ramp against the new surface. Then the video page as hero
with the overlay and bounce markers. Then motion, then a sweep of the remaining
pages. **The design tool is `open-design.ai`, chosen 2026-08-14**: local first,
Apache-2.0, and it drives the coding agent already running here rather than
generating in a cloud, writing real runnable files straight into the project
directory. So the usual portability worry is smaller than expected, since the
agent can read `frontend/AGENTS.md` and the bundled Next docs. **The risk inverts
instead: it writes into this repo directly**, so it must be pointed at
`CLAUDE.md` for the hard rules, told that `Claim.tsx`, `lib/claim.ts` and
`components/charts/` are off limits, and told to extend the tokens in
`app/globals.css` rather than install a second design system. Generated
dashboards otherwise arrive carrying shot quality, similarity and win
probability, all banned by hard rule 2. The brief to give it is at the end of
`docs/NEXT-SESSION.md`.

**The guard for the design pass**: `Claim.tsx` and `lib/claim.ts` keep their
logic and only their classNames change. If a claim test fails during a styling
change, the change is wrong.

**All ten spec section 9 surfaces are built, 2026-08-14.** `/dashboard/evidence`,
`label`, `matches`, `matches/[id]`, `matches/[id]/analytics`, `players`,
`compare`, `jobs` and `settings`. Backend 904 tests, frontend 30.

**Three of them are deliberately empty or read only, and each says why on the
page rather than looking unfinished.** `players` holds no rows because TTHQ
publishes video ids and not fixtures, so `link_matches.py` left `player_near` and
`player_far` null rather than reading names off a scoreboard and asserting them
as data. `compare` shows two matches side by side with no similarity score and no
composite index, which is the honest replacement for the matchup recommendation
a comparable product leads with and which hard rule 2 bans by name. `settings`
reports the model configuration and does not offer to change it: every published
rate names the frozen frame set it was computed over, and switching a detector
underneath would leave those numbers describing a pipeline that no longer exists.

**The jobs surface reports cost as a distribution and computes no power verdict.**
p50, p95, max and n travel together because migration 0003's argument still
holds, and `hardware` and `db_region` travel with every duration because
`wall_clock_s` includes round trips. The battery diagnostic is named on the page
so a reader can apply it; nothing infers it, because the owner declined a
`power_source` column on 2026-08-12 and inventing the verdict would put a guess
where a measurement was refused.

**The stroke classifier is built and the pose model is deliberately not chosen,
2026-08-14.** Spec section 12 test 10 asks for the classifier to be tested "on
synthetic keypoint sequences", which specifies it independently of whatever
produces the joints, so `src/api/services/stroke.py` and its 14 tests exist while
`src/engines/pose.py` is an interface with no model behind it.

**Why the model choice is deferred rather than made.** `stroke_side_accuracy` is
gated at 200 labeled strokes and has zero, so no pose model puts anything on
screen until a labeling session follows it. The choice is also better made later:
with labels in hand a candidate can be measured, and without them it is a guess.
Ruled out already and recorded so nobody re-derives it: **ViTPose**, because
loading it pulls in mmcv and Phase 0 made "torch.hub loads without mmcv" an exit
criterion, and **ultralytics**, because AGPL-3.0 is a viral licence on a
repository intended to be public. **torchvision 0.21.0 already ships
`keypointrcnn_resnet50_fpn`**, BSD, multi person, COCO 17, and is the likely
default when one is needed.

**Every threshold in the classifier is unmeasured and says so.** No pose model
means no keypoint data to characterise, so each is a named parameter carrying its
reasoning, and each is dimensionless, expressed against the player's own torso
rather than in pixels, so it encodes no camera distance. They have to be
calibrated against labeled strokes before any number derived from them is quoted.

**Two defects were found by the tests rather than by review.** The facing check
first normalised the shoulder separation by itself, which is vacuous, so the edge
on guard could never fire and a player square to the camera got a confident
facing from two pixels of noise; it now normalises against torso height, the one
torso dimension that does not collapse as a player turns. And a variable holding
"faces the camera" was named `away`, which is the exact confusion the module
exists to prevent. Both mutants were re-introduced afterwards to prove which
assertions caught them: the sign flip fails six tests, the vacuous scale fails
two.

**Uplift's reconstruction puts 22.6 percent of its points below the floor,
measured 2026-08-14.** Over all 242 trajectories and 27,623 reconstructed
points, **6,241 have z below zero**, which is beneath the surface the players are
standing on, and **215 of 242 trajectories contain at least one such point**.
86.1 percent of points sit below the table plane at z = 0.76 and 56.7 percent lie
outside the table footprint in x and y. By source, the sub floor rate runs 14.5
percent on 03 to 27.1 percent on 10, so it is a property of the method rather
than of one clip.

This was found while building the Phase 5 trajectory viewer, by asking what the
coordinate ranges were before drawing them, and it is the first quantity attached
to what the handoff called the largest open question with no measurement against
it. **It is not the same measurement as the 5 to 72 cm contact error** and does
not replace it: that one compares heights against annotated contacts, this one
counts physical impossibilities and needs no ground truth at all, which is why it
was available for free. A point below the floor is wrong without anything to
compare it to.

The trajectory viewer renders these rather than clipping them, and states the
rate. Clipping to the plausible region would make the surface look correct and
would be the exact substitution of appearance for measurement this project exists
to avoid.

**An unvalidated metric ships, decided 2026-08-14 by the project owner, against
hard rule 2.** `/dashboard/matches/[id]/analytics` carries a median in flight
speed distribution. It has **no ground truth, no seeded gate, and nothing checks
it**. Hard rule 2 says a value with no ground truth to check it against does not
ship, so this is an override rather than an exception, and the reasoning offered
with it is that the surface carries real measurements elsewhere and a reader can
tell the two apart when the card says which it is.

**The cost, stated plainly: this is the first number in the project that no
denominator defends.** The argument that other metrics are validated is an
argument about the page, not about this quantity; it is recorded here as the
reasoning given rather than endorsed as a general principle. If a second one
follows, the differentiator is gone, because "every number carries a
denominator" becomes "most of them do".

**What was measured before deciding.** Raw inter-frame speed over the 242
trajectories is unusable: 27,381 samples, **8.8 percent above 40 m/s, 791 above
100 m/s, worst 302.94 m/s**, against a fastest recorded smash near 33. Position
noise amplifies under differentiation while a constant depth bias would cancel,
and the measurement says amplification wins. Taking one median per trajectory
suppresses that: 242 values from 0.8 to 20.31, median 5.63. A contact anchored
alternative was tried, speed between consecutive bounces where both endpoints sit
where the reconstruction is accurate, and rejected: 56 samples from 33 rallies
with a median of 1.77 m/s, too few and too slow to be the ball crossing a table.

**Three mitigations, all of which are load bearing.** It is **not called ball
speed**: the median across an arc is weighted toward its slow phases near the
apex and the contacts, so it is not peak stroke speed and the name would be the
misleading part. The API returns `unvalidated: ["in_flight_speed"]` so the
disclosure travels with the data rather than living in a caption somebody can
delete. And the card renders in a **third visual state**, amber and dashed,
distinct from both measured and gated, because a gated card promises that labels
would fix it and counts how many, which is false here: speed cannot be labeled by
eye and validating it needs an external reference such as radar against self
filmed footage.

**What this confirms rather than discovers.** Phase 2a already recorded, above,
that "a ball speed averaged over an arc or an apex height is asked where the
reconstruction is weakest, and no such number should be reported without its own
measurement". That finding stands and this ships in spite of it. The consistency
check that exists is weak and is not validation: the 5.63 median agrees with a
2D path speed of 5.12 measured on video 10 for an unrelated purpose, and that
same passage records 5.12 failing the one test it was put to, separating live
play from replay at 5.12 against 4.14 with distributions that overlap almost
completely.

**A third claim shape exists, decided 2026-08-14, and it publishes less rather
than more.** The evidence surface returns `measured`, `gated`, or `no_interval`.
The third was added because `rally_boundary_median_offset_frames` has **four
strata whose interval does not exist**: n = 5, 4, 1 and 1, the last two a median
of a single observation. `median.py` returns null bounds there rather than
filling them with the min and the max, on its own stated grounds that "an
interval that always exists is one that stops meaning anything at the sizes
where it matters most". Those rows now carry n and **no point estimate**.

This does not loosen hard rule 1. The rule is that no rate ships without a
denominator and an interval or else ships gated, and a `no_interval` row ships
no rate at all. The floor is **n = 6**, which is binomial arithmetic rather than
a seeded threshold: no rank bounds a median at 95 percent below it, and that was
true before Phase 4 ran, so hard rule 3 is not engaged.

**It was a 500 before this.** `MeasuredClaimOut.ci_low` is not optional, so
serialising a null bound raised `ValidationError` and `/evidence/claims`
answered 500 against the real table. Every fixture written before the fix
carried an interval, so the suite was green throughout. Found by running the
service against the production database rather than by reading the tests, which
is the sixth instance of the defect class the handoff names: nothing executes
the thing.

**Hard rule 1 was amended to say so, 2026-08-14, by the project owner.** It read
"There is no third option", which the third shape contradicted on its face even
though it contradicts nothing in substance. It now reads "there is no third way
to **return a rate**", names `{kind: 'no_interval', n}` as the absence of a claim
rather than an option, and records why the n = 6 floor is not a seeded threshold.

Two other corrections went in with it, both narrowness rather than error. The
rule said "a Wilson interval" where a median has always used an order statistic
interval, so it now says "an interval" and states which is which. And it now
carries the instruction to read `ci_method` rather than assume Wilson, which was
previously only in the handoff file and would have been lost when that file is
deleted at the phase close.

**Two smaller decisions taken with it.** Small strata that *do* have an interval
are kept, for example n = 14 at +12 frames with bounds of -29 and +21: they
satisfy the rule as written and the interval is the disclosure, where seeding a
threshold for the median after reading the numbers is what hard rule 3 forbids.
And the headline is now driven by every pooled row plus every gate with no row,
not by `claim_gates` alone. Driving it off the gate list had dropped the +12
frame median on n = 93, one of Phase 4's three published numbers, from the
headline of the page that exists to show the project's numbers.

**Phase 5's exit condition is restated, decided 2026-08-14.** Spec section 13
asks that **a stranger** load a match and see gated analytics. That cannot hold
as written. `0002_rls.sql` gives `eval_runs`, `claim_gates`, `frame_sets` and
`frame_set_members` a select policy of `auth.role() = 'authenticated'` and gives
anon none, and every table a match is built from is owner scoped through
`auth.uid() = created_by` or `owns_video`/`owns_rally`. An anonymous caller does
not get an error from any of it. It gets **zero rows**, because the table grant
exists and only the policy is missing, so the evidence page would render as a
project with no measurements rather than as a project a visitor cannot see.

The condition now reads **a signed in stranger** loads a match and sees gated
analytics. Someone with an account they made a minute ago, who owns nothing and
has been told nothing, still sees every claim gated correctly.

Three options were weighed. Granting anon select on the four evidence tables was
examined and is close to costless on its own: the columns are metric names,
counts, intervals, and a `config` jsonb holding tolerances, extents and label set
identifiers, with no paths, hosts or credentials, and writes stay impossible
because those tables have no insert or update policy for either browser role. It
was **not** taken, because it does not reach the stated condition either. A match
needs `matches`, `videos`, `rallies`, `bounces`, `trajectories` and `strokes`,
and opening those is a schema change introducing a public flag the design does
not have. Doing the small half would have moved the evidence page and left the
condition unmet anyway.

The cost, stated rather than absorbed: **the deployed demo sits behind a login,
so a visitor who will not sign up sees nothing.** For a project whose stated
problem is visibility, that is a real price, and it is paid by the README demo
GIF at Phase 6 rather than by the live site. This is a restatement of an exit
condition and not a waiver of one: nothing is being skipped, and the substance,
that a person with no prior relationship to the data sees correct gating, is
unchanged.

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
`github.com/MichaelYeh507/tt-platform` (renamed to
`github.com/MichaelYeh507/edgeball` 2026-08-16; the old URL redirects),
branch `main`, commit `f07a3f5`.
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

## Phase 2a: rally segmentation, 2026-08-12

`src/api/services/rally.py`, 36 tests in `tests/test_rally.py`, no database and
no torch. Measurement in `scripts/detector_off_rally.py` and
`scripts/segment_clip.py`.

**Nothing had ever measured what the detector does outside a rally, and the
method depends entirely on that.** Rallies are 10.7 percent of annotated
broadcast footage. Before designing any threshold, the detector was run over the
**whole of all three head clips, 15,017 frames of videos 01, 03 and 10**, and
every frame labeled from the TTHQ events as rally, replay, cut or other. That is
1,762 frames inside an annotated rally against 13,255 outside one.

The run appends as it goes and records its power state in a sidecar, which is
what made it resumable when this machine dropped to 24 percent battery partway
through and had to be stopped. It also caught a **third instance of the machine
stall this file records twice already**: video 01's 7,849 frames took 4,215 s on
AC, where the instantaneous rate sampled twice during the same run was 0.22 and
0.31 s per frame, so roughly 35 minutes of that wall clock is one stall. **No
throughput figure is taken from any of these runs**, which is why the script
prints its own rate with the words "not a throughput figure" attached.

### The detector fires on everything, and its confidence says nothing

The first thing that measurement found is that there is no confidence to
threshold on, for two separate reasons.

**Upstream's visibility flag is 1 for every input.**
`tabledetection/helper_tabledetection.py::extract_position_torch_gaussian` sets
the flag to `KEYPOINT_INVISIBLE` when the peak heatmap activation is below its
0.1 threshold and then overwrites the field with `KEYPOINT_VISIBLE` at the end
of the same loop body, on every path. A heatmap that is entirely zero comes back
flagged visible. Confirmed by running that function on a zero tensor, and pinned
by a test so a fix upstream surfaces as a failure rather than as a column
quietly changing meaning.

Three consequences, all recorded rather than tidied away. `detections.visible`
was being written from that flag and is therefore true for every row already in
the database. `docs/REPRO-RESULTS.md` says the flag "rejected nothing here",
which is true of every possible input rather than of that split, and a
correction now sits beside it; the PCK values are unaffected, because the
denominator was the whole 743 frame split either way. And migration
`0005_detection_confidence_comments.sql` states in the schema what each column
means.

**The peak activation itself, which is the number the flag was supposed to
carry, does not separate a rally from anything.** Measured on the two head
clips, one row per frame, labels from the TTHQ events:

| Peak at least | Inside a rally | Outside a rally |
|---|---|---|
| 0.1 | 1762/1762 | 13255/13255 |
| 0.3 | 1762/1762 | 13238/13255, 99.9 % |
| 0.5 | 1762/1762 | 13193/13255, 99.5 % |
| 0.7 | 1745/1762, 99.0 % | 12670/13255, 95.6 % |

Median peak is 0.991 inside a rally, 0.958 during a replay, 0.922 during a
camera cut and 0.919 on everything else. At the only threshold that removes any
appreciable amount of non-rally footage, 0.7, it removes 4.4 percent of it and
1.0 percent of the rally frames with it. **There is no threshold on this quantity that removes crowd
shots and keeps rallies**, and the reason is structural rather than a matter of
calibration: the model returns the argmax of a heatmap, and something is always
the argmax. The peak is now written to `detections.confidence` because it is
real information about the heatmap, and it is used by nothing.

**It is not bounded by 1**, which is worth stating because the first draft of
migration 0005 said it was. The model regresses a Gaussian and nothing
normalises the output: the measured maximum is 1.128 over the head clips and
1.086 over the 299 rows written through the handler. Upstream's 0.1 is a floor
and not a probability threshold, and the column comment says so.

### What the segmenter uses instead: four vetoes, no score

A frame counts as in play only if it survives all four. Each is a physical
statement, none is weighted against another, and the combination is deliberately
not a score, which would be a number with no ground truth behind it under hard
rule 2.

| Veto | Refuses |
|---|---|
| geometry | the pixel's ray misses a box around the table, `is_plausible_ball` |
| step | it moved further since the last frame than a ball can, 30 m/s |
| path | it averaged more than 30 m/s over a fifth of a second |
| stillness | it went nowhere at all over that window, under 0.5 m/s net |

The two speed vetoes are the same physical bound at two time scales and neither
is redundant. One impossible jump is one frame's problem; a track that is
sustainably too fast is not one object at all, which is what the argmax hopping
around a crowd looks like.

**What each veto is worth, measured.** Every frame of all three head clips, in
rally frames against everything else:

| Veto | Video 01 | Video 10 | Video 03 |
|---|---|---|---|
| geometry | 87.5 % / 40.7 % | 91.1 % / 45.7 % | 95.8 % / 80.8 % |
| step | 90.4 % / 55.7 % | 92.9 % / 67.0 % | 83.7 % / 80.2 % |
| path | 80.7 % / 26.4 % | 84.3 % / 39.5 % | 81.8 % / 66.6 % |
| stillness | 99.1 % / 95.6 % | 98.6 % / 84.9 % | 98.1 % / 93.1 % |
| **all four** | **73.9 % / 10.8 %** | **74.6 % / 20.5 %** | **72.3 % / 48.9 %** |
| denominators | 1148 / 6701 | 350 / 5949 | 264 / 605 |

**Retention inside a rally is the same on all three clips, 72.3 to 74.6
percent, and what it removes outside one ranges from 10.8 to 48.9 percent.** The
vetoes behave identically on rallies and the clips differ entirely in what their
non-rally footage is. That is the useful shape: the rule is stable and the
footage is not.

This is also the first measurement of `is_plausible_ball` on real footage, which
this file recorded as unmeasured. It keeps 87.5 to 95.8 percent of rally frames
and 40.7 to 80.8 percent of the rest. It remains a necessary condition and not a
sufficient one, exactly as recorded: a spectator on the right ray is
geometrically a ball, and on video 03 that is most of the non-rally footage.

The difference between the clips is what the non-rally footage contains. On
video 10 it is replays and crowd shots, where the ball is often not in the frame
at all. On video 03 the camera stays on the table between points and the ball is
genuinely there, in a player's hand or bouncing on the bat before a serve, and
it is moving, and it is over the table. **No per frame rule can separate that
from a rally, and none of these four does.** It is stated here rather than tuned
against, because the tuning available is a threshold that would also start
discarding real rally frames.

What that costs in spans, on the same clip: **video 03 produces 2 spans against
5 annotated rallies**, with boundary offsets of median 34 frames and a range of
14 to 97 over the 4 matched boundaries. The two spans it does produce each cover
a rally plus the ball handling around it, and one of them covers two rallies.
**Video 01, whose head is the longest at 7,849 frames, finds all 7 of its
annotated rallies**, with all 14 boundaries matched at a median offset of
18.5 frames and a range of 3 to 43. Video 10 puts its boundaries within 5 to 18
frames. **The difference is the footage, not the parameters**, and all three
clips run identical code with identical constants.

### The grouping rule, and the two thresholds that are not physical

Evidence becomes spans by a density rule rather than a run of consecutive
frames, because the detector loses the ball mid rally and requiring contiguity
would put every start at the second or third burst of motion.

| Rule | Value | Where it comes from |
|---|---|---|
| enter | 6 of the last 10 frames | a density, so a dropout does not delay a start |
| exit | 25 frames with no evidence | the detector's dropouts inside annotated rallies |
| floor | 10 frames | a rally holds at least a serve |
| support | half the span's frames | a majority, definitional |

**The exit gap is the one parameter fitted to this detector rather than to the
sport.** Dropouts inside annotated rally spans were measured directly across all
three clips: 26 gaps on video 01 with a median of 4 frames, p90 of 17 and a
maximum of 22; 13 on video 10 with a median of 2 and a maximum of 17; 18 on
video 03 with a median of 2 and a maximum of 10. At 25 frames, **none of the 57
measured dropouts splits a rally in two**, and the largest clears the gap by 3
frames. That margin is thin and it is the number to watch on new footage: a
longer dropout splits one rally into two spans, which costs two boundaries and
invents two.

The floor keeps every annotated rally that could contain a serve. The shortest
annotated span in the holdout videos is 34 frames and the next shortest anywhere
is 29. One span in the whole corpus is 6 frames, in video 101, and this floor
would discard it; that video is detector training data and hard rule 5 already
excludes it.

The support rule was added after seeing spans held up by a third of their
frames. Half is where "most of the time" stops being true and no other value was
tried against a result. On video 10 the spans it removes carried 0.29 and 0.41
of their frames and the ones it keeps carry 0.83 to 0.91, so the line sits in a
gap. **On video 03 it does not:** a 347 frame span at 0.499 support is removed
by a margin of half a frame. Removing it is right, since it covered two
annotated rallies and the handling between them, but it is right by a whisker
and a different clip could fall the other way.

**The trailing motion window smears a boundary by up to its own length**, 9
frames, because for that long after the ball stops the window still contains
frames where it was moving. A centred window would halve that and add the mirror
error at the start. It is not adopted, because choosing between them on the
offsets measured over these three clips would be fitting a boundary rule to the
only footage available to check it. The property is asserted in
`tests/test_handlers_2a.py` and Phase 4 is where there is evidence to choose on.

### Two signals measured and declined

Both were built, measured and removed the same day, which is the same treatment
window placement on contacts got in the uplift section.

**Net crossings.** A rally crosses the net repeatedly and a ball being handled
between points does not, so counting sign changes of the ball's projected x
should separate them. Measured on video 03, annotated rallies gave 2 to 12
crossings and equal length non-rally windows gave 1 to 7; on video 10, one
annotated rally gave 7 and eleven non-rally windows gave 5 to 46. The raw
argmax hops across the net line constantly, so the count is larger where the
tracking is worse. It separates nothing and it is not built.

**Speed, to reject replays.** A slow motion replay is a rally played slowly, so
the ball should move slower. Measured on video 10, in play frames only: median
path speed 5.12 m/s inside annotated rallies against 4.14 m/s inside annotated
`Begin SloMo` spans, with p10 to p90 ranges of 2.7 to 19.2 and 1.1 to 18.7. The
distributions overlap almost completely, because a replay is both slowed and
zoomed in and the two cancel in pixels. Not built.

**So replay rejection needs a shot change signal and there is not one.** This is
raised rather than absorbed, because it bears on Phase 2b: the 9.3x saving from
running detection only inside rally spans assumes replays are outside those
spans, and on video 10 three of the fifteen spans produced fall inside annotated
replays. Table keypoint detection would supply the signal, since a replay is
usually a different camera, and it is not built either.

### What it produces on a whole clip, against the annotations

| Clip | Frames | Spans produced | Annotated rallies | All found | Boundary offset |
|---|---|---|---|---|---|
| 01 | 7,849 | 19 | 7 | yes, 14 of 14 boundaries | median 18.5, range 3 to 43 |
| 10 | 6,299 | 15 | 3 | yes | median 15.5, range 5 to 52 |
| 03 | 869 | 2 | 5 | no, 2 matched | median 34, range 14 to 97 |

**Every annotated rally in videos 01 and 10 produced a span, and video 03 is the
clip described above where the between points footage is the table with the ball
on it.** The extra spans are the other half of the picture and video 10's are
the ones worth walking through, because its annotations name what is there:

| What the annotation says | Spans produced there |
|---|---|
| `Begin` 70, `End` 175 | 56 to 169 |
| `Begin SloMo` 380 to `End SloMo` 622 | none |
| `End` 905, with no `Begin` | 821 to 936 |
| `Begin` 1690, `End` 1775 | 1672 to 1770 |
| `Begin SloMo` 1974 to 2269 | 2208 to 2233 |
| `Begin` 2400, with no `End` | 2407 to 2464 |
| `Begin` 3139, `End` 3296 | 3122 to 3348 |
| `Begin SloMo` 3575 to 3906 | 3591 to 3902 |
| `End` 4422, with no `Begin` | 4101 to 4409 |
| `Begin SloMo` 4725 to 5317 | 4748 to 5016 |
| `End` 6043, with no `Begin` | 5779 to 6110 |

Seven of the fifteen spans land on annotated rally activity, four of those on a
`Begin` or `End` that TTHQ never paired and that the 27 paired spans therefore
do not count. Three land inside annotated replays. Five short spans of 10 to 23
frames land on nothing, and they are what the support rule and the floor are
already removing the worst of.

**Those five would go if the floor were argued from a whole serve rather than
from one arc.** `MIN_SPAN_FRAMES` is 10, about the flight time between the two
bounces of a serve. A serve from strike to the receiver's side is closer to 20
frames, and every annotated rally in the corpus except one 6 frame artefact is
at least 29. Raising it is therefore defensible on physics alone. **It is not
being raised now**, because the reason it came up is that these five spans were
seen, and a parameter changed after seeing which spans it removes is fitted to
this footage whatever the argument for it sounds like. It goes to Phase 4, where
frozen labels can decide it.

Video 01 has the same shape: 19 spans for 7 annotated rallies, all 7 found, and
its extras include a 149 frame span at 0.98 support, frames 2604 to 2752, which
sits inside the `Begin Cut` at 1918 and `End Cut` at 3003. **Extra spans are
mostly rallies that TTHQ did not pair, or play shown inside a cut or a replay**,
not the detector inventing rallies out of crowd footage.

**One calibration was refused on video 01, and that is the check working.** Of
the five frames where TTHQ annotates all 13 keypoints, the pose fitted from
frame 823 reprojects the two held out net top corners 25.2 px away and
`scripts/segment_clip.py` declines it at a 25 px bound. The other four sit far
below. Keypoints 9 and 10 being barred from the fit is what makes that residual
an independent check rather than a restatement, which is the reason they were
held out in the first place.

**Boundary offsets pooled over the matched spans of all three clips: median
17.5 frames, range 3 to 97, n=24.** Starts run early on every clip. **This is a shape check and not
a recall.** The clips hold 58 boundary events against a seeded gate of 100,
there is no `eval_runs` row, no Wilson interval and no frozen frame set, and
Phase 4 is where a rate is allowed to exist.

### The footage this was designed on is its development set

Stated because it constrains Phase 3 rather than because it is a caveat. Every
threshold above that is not physical was set by looking at the head clips of
videos 01, 03 and 10, which are the same three sources Phase 3 will label. The
frames are different, since the heads are the first two to three minutes and
Phase 3 needs longer cuts, but the matches, the cameras and the players are the
same. **A Phase 4 measurement that draws its frozen frame set from these head
clips would be reporting on development data.** Holding Phase 3 to footage past
the head is the remedy and it costs nothing, because that is where the footage
has to come from anyway.

---

## Phase 2a exit condition, met 2026-08-12

*Spec section 13: one clip produces rallies, bounces in table coordinates, and
3D trajectories.* Rows, in that order, because `trajectories.rally_id` and
`bounces.rally_id` are both `not null`.

Three handlers were added to `src/worker/handlers.py`, joining `detect`:
`rally`, `uplift` and `bounce`. `scripts/run_2a.py` enqueues all four and claims
each with `runner.run_one`, so every job goes through the same claim, heartbeat,
lease and `finish` path a worker uses. Nothing shortcuts the queue.

Run on video 10, three times, over three frame ranges chosen to contain one
annotated rally each. All three succeeded end to end, 12 jobs, no failures.

| | 0 to 300 | 1600 to 1800 | 3050 to 3350 |
|---|---|---|---|
| detect | 299 detections | 199 | 299, with `confidence` |
| rally | 1 rally, 56 to 169 | 1, 1672 to 1770 | 2, 3074 to 3083 and 3122 to 3348 |
| uplift | 1 trajectory, 114 samples | 1 | 2 |
| bounce | 1 bounce | 2 | 0 |

**Rows now in the main project: 4 rallies, 4 trajectories, 3 bounces and 3
calibrations.** Before today those tables had never held a row. The calibration
rows record the 13 keypoints each set of spans was computed from, and their
held out net top corners reproject at 5.49, 3.32 and 1.57 px, which is the check
that the annotated keypoint frame belongs to the same camera as the clip: the
third run's keypoints come from frame 3733, 533 frames outside its own range.

**Only the third run's detections carry `confidence`**, because the first two
predate the change. That is also the first end to end exercise of the new
column: 299 rows, range 0.738 to 1.086, all above the 0.1 floor.

**No throughput figure comes out of any of these runs.** All three ran while the
off-rally measurement was using the same GPU, so a `compute_p50_ms` of 454 to
461 ms is a contended number and is not comparable to the 265 ms this file
budgets with. It is recorded here only so nobody later reads it as a regression.

### What the rows say, against the annotations

`python scripts/run_2a.py --video 10 --check-only` reproduces this. It is a
shape check on the same footing as the boundary offsets above: TTHQ's `Bounce`
events are a cross check, not ground truth, and there is no `eval_runs` row.

| Rally | Annotated bounces | Found | Offset |
|---|---|---|---|
| 56 to 169 | 80, 101, 132, 158 | 132 | 0 frames |
| 1672 to 1770 | 1697, 1715, 1742, 1765 | 1714, 1742 | -1 and 0 frames |
| 3122 to 3348 | 3146, 3166, 3203, 3225, 3263, 3279 | none | |

**3 of 14 annotated bounces inside the produced rallies were found, and no
bounce was produced that has no annotated bounce within 3 frames.** The
denominator is annotated bounces inside these three spans and nothing else.
Placement of the three: (+0.462, +0.061), (+0.571, -0.057) and
(-0.910, -0.157) metres from the table centre, all comfortably inside the table.

Rally boundaries over the same three: starts at -14, -18 and -17 frames against
the annotated `Begin`, ends at -6, -5 and +52 against the `End`.

### The five that were missed, and why, which is the more useful result

The bounce detector refuses a contact whose fitted branches meet more than one
ball diameter from the surface. `CONTACT_TOLERANCE_M` is a physical bound and
was not touched. What the trajectory was doing at each missed contact:

| Annotated bounce | Lowest reconstructed height nearby |
|---|---|
| 80 | +0.142 m |
| 101 | -0.051 m |
| 158 | +0.371 m |
| 1697 | -0.719 m |
| 1765 | +0.233 m |
| 3146 | -0.693 m |
| 3166 | +0.184 m |
| 3203 | -0.722 m |
| 3225 | +0.630 m |
| 3263 | -0.419 m |
| 3279 | -0.214 m |

Four of the eleven put the ball more than 40 cm **below** the playing surface,
which is close to floor level and is not a near miss on a tolerance.

**This is uplift, not bounce detection, and not the detector.** The ball
detections are good: the recorded run in `backend/corpus/off_rally`, same
detector and same clips, sits **0.9 px from TTHQ's annotated ball centres on
video 03 and 0.8 px on video 10**, median, over 209 and 105 annotated frames.
Shifting the comparison by one frame in either direction gives 14 to 25 px,
which is also what pins the frame alignment between the media on disk and the
annotations. What is wrong is the height,
and one of the five puts the ball 0.72 m below the playing surface, which is
roughly floor level.

**It is the first measurement of a gap this file recorded as unmeasured.** The
uplift section above measures 2.7 cm mean error within two frames of a contact,
on synthetic trajectories through an exact pinhole camera, and says in terms
that the gap between that and broadcast footage "is unmeasured and must not be
assumed small". On broadcast footage, at contacts, the heights are 5 to 72 cm
out. The synthetic figure was not wrong; it was measured on a different thing.

Two things follow, and neither is a change to any threshold.

**The guard is doing what it was built to do.** `CONTACT_TOLERANCE_M` was added
on 2026-08-12 with the cost stated at the time: a trajectory biased more than
40 mm above the surface loses its contacts entirely, measured headroom 15.8 mm
on the tightest of 16 synthetic contacts. That cost has now been paid on real
footage, in the open, with `Bounce.contact_height_m` and the reconstructed
heights above showing exactly which contacts went and why. Widening the bound to
recover them would be adjusting a physical constant to improve a count, and the
three contacts it does find are at 0, -1 and 0 frames from the annotation with
no false positives, which is what the guard buys.

**Bounce placement is the accurate case for uplift and it is still not
accurate enough here.** The uplift section's argument for the whole design is
that accuracy tracks the table contact. That argument holds on synthetic data
and has now been measured once on real data, where it does not hold well enough
for 11 of 14 contacts to survive a 40 mm bound. This does not block Phase 2a,
whose exit condition asks for rows and gets them, and it is the largest single
open question going into Phase 4.

---

## Phase 3: the labeling tool, started 2026-08-12

The exit condition is 200 rally boundaries labeled at 150 or more an hour with
the set frozen. **None of that is met yet.** Labeling began 2026-08-13. The set
holds **69 paired rally spans, so 138 boundaries, and 11 paired replay spans**,
across sources 01, 03 and 10, all labeled to their end. Eight sources are
untouched. Three sources is what spec section 11 asks for; the boundary count is
69 percent of the way there.

**`claim_gates` min_n is 100 and the phase target is 200, and both were misread
as done during this session.** They are different things: `min_n` is the point
below which a Wilson interval swamps the estimate, and 200 is what spec section
11 asks for, "200+ boundaries across 3+ videos". The tool's progress bar shows
the gate, so it read "100 of 100" at the halfway point. Separately, the sidebar's
`total labels` counts replay marks, which deliberately cannot move the gate, so
it reached 200 when the boundary count was 166. Anyone reading progress off this
tool needs to know which of the three numbers they are looking at.

No throughput figure is recorded, because the session that produced these ran
against a tool that stopped working every fifteen minutes; see the defects
section below.

Before this session `backend/src/api/routes/` was empty, `fastapi` and `uvicorn`
were in neither requirements file, and `frontend/` held `.env.example` and a
`.gitkeep`. The API and the frontend are both new.

### What was built

| Piece | Where |
|---|---|
| FastAPI app, labeling surface only | `src/api/app.py` |
| Supabase token verification | `src/api/auth.py` |
| Per request identity into Postgres | `src/api/db.py` |
| Label set, label, freeze, progress routes | `src/api/routes/label_sets.py` |
| Videos and media, with byte ranges | `src/api/routes/videos.py` |
| The development frame guard | `src/api/services/labeling.py` |
| The short keyframe interval copy | `src/api/services/media.py` |
| Media tickets | `src/api/services/media_tickets.py` |
| Keyboard driven labeling UI | `frontend/src/app/dashboard/label/` |

**Nothing in `label_sets`, `labels`, `frame_sets` or the immutability triggers
was rebuilt.** Those exist and are tested, and the routes are the way a browser
reaches them. Where the schema refuses something the route reports the refusal
rather than carrying a second copy of the rule: appending to a frozen set is a
409 whose text comes from `labels_are_immutable_after_freeze` itself.

**Authorisation is Postgres's, not the API's.** The app verifies the token, sets
`request.jwt.claims` and drops to the `authenticated` role, and the policies in
`0002_rls.sql` decide the rest. `DATABASE_URL` connects as `postgres`, which owns
the tables and is therefore exempt from their policies, so the role switch is
what makes RLS apply at all. **Checked by mutation**: removing the `set local
role` and removing the claims GUC each break the isolation tests, and both pass
restored, so the tests describe the mechanism rather than the route code.

**Supabase signs access tokens asymmetrically here.** Read from the project's
JWKS endpoint on 2026-08-12: one key, EC, ES256. So the API holds only a public
key and cannot mint a token even if everything it knows leaks. The algorithm is
pinned, which is what makes publishing that key safe: an HS256 token signed with
the published public value verifies against a naive implementation, and it is
constructed by hand in `tests/test_api_auth.py` and refused.

### The development frame guard, enforced in the write path

Rally segmentation's non physical thresholds were chosen on the head clips of
videos 01, 03 and 10, so those frames are a development set and a label inside
one would have Phase 4 report a rule on the data that produced it. The first
labelable frames are 7,851, 871 and 6,301, which are what the clips decode to
rather than what `head_seconds` implies.

This is refused by the API rather than discouraged by the UI. A convention in a
frontend is one refactor from lapsing, and a frozen set holding development
frames looks exactly like a good one. A range fetch is exempt, because its own
frame 0 is already past the section the head is the front of.

### Browser frame identity, measured

The measurement unit is a boundary offset in frames, so the frame a labeler sees
has to be the frame the label is written against. Browsers seek to a timestamp,
and the mapping to a frame index is a convention rather than a guarantee, so it
was measured. `scripts/measure_frame_identity.py` encodes each frame's own index
into the picture as a row of black and white blocks, seeks to it in Chromium,
and reads it back from a canvas. Reading a number by eye or by OCR would add a
second thing that can be wrong.

120 backward single frame steps at each interval, which is what `J` costs:

| Keyframe interval | frames exact | seek p50 | seek p95 | size vs source |
|---|---|---|---|---|
| 5 | 120/120 | 4.0 ms | 5.5 ms | |
| 10 | 120/120 | 5.1 ms | 7.3 ms | 3.15x |
| **25** | **120/120** | **8.3 ms** | **12.8 ms** | **1.90x** |
| 50 | 120/120 | 15.1 ms | 21.9 ms | 1.48x |
| 125 | 120/120 | 23.4 ms | 48.0 ms | 1.25x |
| 250 | 120/120 | 53.0 ms | 76.0 ms | |

**720 of 720 exact.** The keyframe interval does not affect frame identity at
all; it buys seek speed and nothing else. A frame at 50 fps is 20 ms, so 25 is
the largest interval whose p95 step still lands inside a frame time, and it is
what the labeling copies use. The value was 10 before the measurement, reasoned
from decode depth, and that was not wrong about seek cost so much as paying 66
percent more disk for five milliseconds nobody can perceive.

The offset was swept from 0.0 to 0.99 of a frame and every value landed on the
right frame, because a frame occupies its whole presentation interval. The
convention has a full frame of margin, and `frameToTime` uses the middle of it.

**Two of those numbers do not survive contact with real footage, measured
2026-08-13 when the labeling transport was rebuilt.** The sweep above ran at
960x540 on a flat synthetic field. On a real 1080p50 labeling copy a backward
seek is about **59 ms at p50**, not 8.3, and four times the pixels is most of the
difference. And playback does not scale to the rates the sweep implied: measured
in Chromium, requested against effective, 1x gives 1.0, 2x gives 2.0, 4x gives
4.0, **8x gives 7.3 and 16x gives only 8.1**. So 16x decodes no faster than 8x.

Neither changes the keyframe interval decision, because both apply equally at
every interval and the choice was between intervals. What they change is the
transport: 59 ms per seek is why requests have to be coalesced rather than
queued, and 8x is why the shuttle stops there and coarse movement is a seek
rather than a faster playback rate.

Sizes are from a 60 second slice of video 03. The labeling copies differ from
their sources in exactly one way, the keyframe interval: no scaling, no frame
rate change, no trimming, because anything else changes what the labeler sees
while deciding. `-fps_mode passthrough` and `-sc_threshold 0` carry that, and
`prepare` deletes its own output if the frame count moved. All four sources
re-encoded with counts unchanged: 30,001, 9,001, 15,001 and 30,001.

### fetch.py accepted truncated downloads, and did so silently

Found 2026-08-12 while fetching the new source. A 30 minute request came back
with 3,019 frames of a requested 90,000. yt-dlp exited **0**.

The cause is that `--download-sections` is remuxed by ffmpeg, which holds one
HTTPS connection for the whole range and has no fragment retry. It lost the
connection mid stream, logged `IO error: Error number -10054`, wrote what it had
and exited cleanly. `--retries` and `--fragment-retries` govern yt-dlp's own
downloader and do not reach it. Only `--verify`, which is opt in, would have
caught it, and `--verify` is not what a corpus rebuild runs.

Two other failures of the same shape: video 03 fetched 6,677 frames of 9,000 in
an earlier run, and a retry of entry 301 produced 13,125 then a 403 then 29,911.

`download` now checks the frame count against what was asked for, deletes
anything short, and retries. Both failure modes are transient and both are
retried by the same loop, but only the silent one is dangerous, because only the
silent one produces footage that looks usable. **A partial file that reaches
inference is the failure this script's own docstring already warned about**, from
an earlier truncated video 01 that decoded to 5,158 frames instead of 8,251.

The length of the range is what predicts failure. Ten minute requests have
completed first time every time; the 30 minute one never completed. Entry 301's
manifest cut was therefore set to ten minutes and `--range` fetches the rest in
ten minute pieces.

**That did not hold, and the mechanism was replaced.** Ten minute ranges failed
too, once they were being fetched in quantity: five of six failed all three
attempts, with truncations at 17,360 and 25,079 frames of a requested 30,000 and
403s in between. Length correlates with failure but is not the variable to tune.

The cause is structural. `--download-sections` hands the download to ffmpeg,
which opens **one** HTTPS connection for the whole range and has no notion of a
fragment to retry, so any reset loses everything after it. Without that flag
yt-dlp uses its own fragmented downloader, where `--retries` and
`--fragment-retries` already exist and already work.

So `--whole` downloads a source once and `--range` cuts from the local copy with
ffmpeg when one is present. The network is touched once per source instead of
once per range, and the cutting happens where nothing can time out. The local cut
re-encodes rather than stream copying, because a stream copy can only cut on a
keyframe and would move the start of the range by up to a whole GOP, which is the
same overshoot described below except that here it is avoidable.

**Too few frames and too many are opposite problems, and the first check
conflated them.** A range fetch of video 10 came back with **30,081 frames for a
requested 30,000** and was refused as "short by -81". It was not short. A range
with a nonzero start cannot begin mid GOP, so ffmpeg seeks to the keyframe at or
before the requested time and the file starts about 1.6 seconds early. The
tolerance is now asymmetric: one second of undershoot, which is truncation and is
dangerous because a short file looks usable, against fifteen seconds of
overshoot, which is a keyframe boundary and costs nothing. A cut starts at
00:00:00 and has no keyframe to seek back to, so it is still held tightly in both
directions.

**That overshoot has a consequence for reproducibility, recorded rather than
solved.** A range's frame 0 is wherever the keyframe fell rather than its nominal
start time, so the frame count is the fetch's own answer and not a property of
the request. Labels are written against those indices, so **a refetch landing on
a different keyframe would shift every index and invalidate every label on that
file.** The sidecar now records `actual_frames` so the drift is detectable
instead of silent. Nothing prevents it, and the guard is a number to check rather
than a mechanism.

**An interrupted encode left a labeling copy the next run would trust.** Found
2026-08-12 when an encode run was killed partway. `prepare` skipped any
destination that existed, so a short file survived every subsequent run. It now
compares the existing copy's frame count against its source and re-encodes on a
disagreement, which keeps the common path a skip because preparing a corpus is
tens of minutes of encoding. Same failure class as the truncated download and
the same answer: presence is not completeness.

**The fix then caught two real files, which is worth stating because the failure
is worse than it first looked.** An mp4 writes its `moov` index last, so an
encode killed partway leaves a file that is not merely short but **unplayable**,
and `10_r1500-2100_label.mp4` and `301_r1200-1800_label.mp4` were both in that
state on disk. Under the old skip-on-existence rule the labeling tool would have
served two videos that no browser can open, on footage worth 60,033 labelable
frames, and the only symptom would have been a video element that silently
refused to load. Both were detected by the frame count check returning nothing
readable, deleted and re-encoded.

**`fetch.py --register` never set `videos.created_by`.** Found 2026-08-12 while
reviewing the labeling path and before any footage was registered, so it cost
nothing. `owns_video` in `0002_rls.sql` is `created_by = auth.uid()` and every
policy on the pipeline tables reaches an owner through it, so a video row without
one **is invisible to every signed in user**: the rows would have existed and the
labeling tool would have shown an empty list, which reads as a broken fetch
rather than as a missing column. `--owner` now sets it, defaulting to the only
profile when there is exactly one, and the conflict path coalesces so a
re-register cannot clear an owner and make footage disappear.

### `fetch.py --range`, and why a range is a different video

The manifest fixes one ffmpeg range per entry, so there was no way to fetch past
it, and Phase 3 needs footage past the annotated sections.

A range fetch produces **a different video rather than more of an existing one**.
TTHQ frame indices are relative to the start of the manifest cut, so a clip
beginning at 00:10:00 has its own frame 0 and its frame 100 is not video 01's
frame 100. Recording it under the same `source_ref` would let two `labels` rows
say the same thing and mean different frames, and a `frame_sets` digest could not
tell them apart. So a range carries its own ref, `01@600-1182`, its own file, and
a `.fetch.json` sidecar with the range it used, because the committed manifest is
provenance and a fetch must not rewrite it.

The token is plain seconds rather than a timecode, because the digest writes one
`source_ref:frame_idx` line per frame and a colon inside a ref puts a second
separator into a canonical form whose only job is to be unambiguous.

A range does not inherit `frame_alignment_verified` from its entry. That claim
was established against the annotations, the annotations describe the cut, and
there is nothing past the section to check a range against.

### The corpus, and the fourth source

The recorded 2026-08-12 decision was that Phase 3 footage comes from longer cuts
of sources 01, 03 and 10. Measuring the sources showed that does not reach 200
boundaries with any margin. Durations read from YouTube metadata:

| Entry | Whole source | Manifest section | Past the section | Head on disk | Clean, unfetched |
|---|---|---|---|---|---|
| 01 | 1182 s, 59,100 fr | 0 to 10 min, 30,000 | 29,100 | 7,851 | 51,249 |
| 03 | 541 s, 16,230 fr | 0 to 5 min, 9,000 | 7,230 | 871 | 15,359 |
| 10 | 2571 s, 128,550 fr | 0 to 5 min, 15,000 | 113,550 | 6,301 | 122,249 |

Two of the three do not run far longer than their sections: video 01 is 19.7
minutes total and 03 is 9.0. Only video 10 is a full match.

**Exhausting all three yields 188,857 clean frames**, which against the 28 `Begin`
events those sections hold is:

- 1,929 frames per rally over the whole cut, giving **196 boundaries**
- 1,563 frames per rally over the annotated extent, giving **242 boundaries**

The 1,553 figure this file used previously is the second reading. It divides by
the annotated extent while keeping every `Begin`, which drops each section's
un-annotated tail from the denominator. The honest bracket is **196 to 242**, the
target sits inside it, and reaching it would need every remaining frame of all
three sources with nothing held back. Video 10 alone would be 64.7 percent of it.

Both ends come from match openings, which include intros and warmup and are the
weakest evidence available for mid match density. Video 01's section has 15,000
consecutive frames with no annotated rally. Density past the sections is probably
better and **there is nothing annotated there to measure it against**, so 196 is
a floor computed from unfavourable evidence rather than an estimate.

**Decided 2026-08-12: a fourth source was added.** Manifest entry `301`, Fan
Zhendong vs Wang Chuqin, MS Final, WTT Chongqing 2024, `_TP_R2GL16Y`, 3436 s at
1920x1080p50 in format 299, which is what entries 01 and 10 use.

Hard rule 5 does not loosen. Phase 3's ground truth is the labeling, not TTHQ, so
the only cleanliness requirement is that the ball detector never trained on the
footage. `dataset.py` line 311 sets `val_test_vids = [1, 3, 10]`, so it trained
on every other annotated TTHQ video, and a source that is not in TTHQ at all was
never in that training set. That is the same argument that makes footage past a
section clean.

The check is exact rather than a judgement: a 3xx entry's `youtube_id` must not
appear among the 20 ids `video_list.txt` names, all of which the manifest already
carries. `tests/test_corpus.py` asserts it, and it caught two real collisions
among search candidates on the day it was written.

What it costs, recorded rather than absorbed: **entry 301 has no TTHQ
annotations**, so nothing on it can be cross checked against their events the way
every rally result so far has been. Its labels are checked by the labeler and by
nothing else. That cost is smaller than it first looked, because the cross check
caps at 24 events either way and all of them are in the three existing sources.

Men's singles, which the clean TTHQ sources do not have: 01 is men's doubles, 03
is mixed doubles, 10 is women's singles. The cut starts at 00:00:00 and includes
the walk on, deliberately: dead footage is where rally segmentation's false
positives live, so cutting it out would remove the evidence precision is measured
on. Fan Zhendong and Wang Chuqin also appear in TTHQ entries 01 and 04, which is
not contamination, because hard rule 5 is about footage and these frames were
never in any training set.

### What is on disk, and what it is worth

Fetched 2026-08-12. The three whole source archives are 01 at 774 MiB, 10 at
1.33 GiB and 301 at 1.86 GiB, and every range below was cut from one of them
locally.

**`10@1500-2100` had to be re-cut, and why is the last argument for local
cutting.** It was the one range fetched sectioned, and it carried 33 frames of
keyframe overshoot. Those frames sit before the requested start with timestamps
the labeling re-encode could not carry: the copy came out at 30,001 frames
against a source of 30,033, so `prepare` deleted it and refused, correctly, three
times. Re-cutting from the local archive gave exactly 30,000 frames and the
labeling copy matched first time. So a sectioned range is not merely less
reliable to fetch; **its overshoot does not survive a re-encode**, which makes it
unusable for a pipeline that checks frame counts at every step. That is a
stronger reason to cut locally than the download failures were.

| source_ref | Frames | First labelable | Labelable |
|---|---|---|---|
| 01 | 30,001 | 7,851 | 22,150 |
| 01@600-end | 29,092 | 0 | 29,092 |
| 03 | 9,001 | 871 | 8,130 |
| 10 | 15,001 | 6,301 | 8,700 |
| 10@300-900 | 30,000 | 0 | 30,000 |
| 10@900-1500 | 30,000 | 0 | 30,000 |
| 10@1500-2100 | 30,000 | 0 | 30,000 |
| 301 | 30,001 | 0 | 30,001 |
| 301@600-1200 | 30,000 | 0 | 30,000 |
| 301@1200-1800 | 30,000 | 0 | 30,000 |
| 301@1800-2400 | 30,000 | 0 | 30,000 |
| **total** | | | **278,073** |

**Both figures below are now known to be conservative, measured 2026-08-13 by
labeling source 01 to its end.** 22 paired rally spans across its 22,150
labelable frames is **1,007 frames per rally**, against the 1,929 the pessimistic
column assumes and the 1,563 of the optimistic one. That is the first density
measured past an annotated section rather than inferred from a match opening,
and the difference is what the opening contains: intros, warmup and the 15,000
consecutive rally free frames video 01's own annotated section holds. The
denominator is one source, so it is a measurement of that footage and not yet of
the corpus; the remaining sources will either confirm it or not.

At the whole cut density of 1,929 frames per rally that is **288 boundaries**,
and at the annotated extent reading of 1,563 it is 356. Against a target of 200,
the pessimistic reading now clears it by 44 percent where three sources alone
bracketed at 196 to 242. **That margin is what the fourth source bought**, and it
is the reason to prefer the pessimistic figure: neither number is a measurement
of density past the annotated sections, which nothing has measured, and the
labeling is what will produce the first one.

The locally cut ranges are exact by construction, since ffmpeg re-encodes from a
local file rather than seeking a stream, so every range now holds exactly the
frames it asked for. Every range carries a sidecar with its `actual_frames`, and every labeling copy was verified to hold exactly its source's frame count: 11 of 11.

### Where a rally starts, decided 2026-08-13 to match TTHQ

**A start is the racket contact that serves the ball into play**, which is the
first frame in which the ball has left the bat. This is TTHQ's own definition and
that was measured rather than assumed: over their 28 annotated serves on videos
01, 03 and 10, `Begin` sits a median of **7 frames before the first bounce**,
range 2 to 11, and their spin label lands exactly 1 frame after `Begin` in all
28. A legal toss must rise 16 cm, so the ball is airborne at least 0.36 s, which
is 18 frames at 50 fps, and a serve strike reaches the server's own half in
roughly 0.1 s. A toss release would put `Begin` about 23 frames before the first
bounce; a strike about 5. Observed 7.

**ITTF Law 2.5.1 puts the ball in play earlier and was the first choice.** The
law says the ball is in play "from the last moment at which it is stationary on
the palm of the free hand before being intentionally projected in service", which
is the toss release. That was chosen first and then reversed, for two reasons
that both outrank being right about the rulebook.

**The segmenter fires at the toss.** This file measures its starts running early
by a median of 17.5 frames against TTHQ's strike-based `Begin`, and that is the
flight time of a legal toss. So labeling at the toss would produce a Phase 4
median boundary offset near zero, and **no reader could distinguish a well
calibrated segmenter from a definition chosen to make it look calibrated.**
Labeling at the strike produces an offset near 17.5 that nobody can accuse this
project of engineering. In the one project whose differentiation is that its
numbers are trustworthy, that is worth more than the rulebook.

**And the strike is the crisper frame**, which reverses an argument made for the
toss earlier the same day. At release the ball leaves the palm from rest and
moves about 3 cm in the first frame, roughly 8 px at broadcast scale, so "visibly
separated" is a judgement across two or three frames. At the strike the ball goes
from momentarily stationary at the top of the toss to 15 to 25 m/s between one
frame and the next.

**The 0.36 s of toss is not lost.** It is a measured constant, so Phase 5 can add
it back if a coach facing rally duration should be rules correct.

**An end is the frame of the last contact the ball makes with a racket or with
the table, whichever is later.** A ball hit into the net ends at the racket
contact that sent it there, a ball hit long ends at that racket contact, and a
point won on the table ends at the final bounce. The ball reaching the floor
afterwards is not part of the rally.

### The Phase 4 match tolerance, seeded 2026-08-13 before any result existed

`scripts/segment_clip.py` said in terms that a recall "needs a matching rule
fixed in advance and a denominator that includes the boundaries nothing matched,
which is Phase 4's job". Hard rule 3's reasoning applies to it exactly as it does
to a `claim_gates` threshold: it has to be fixed before any result is seen, or it
becomes a dial that can be turned until recall looks right. `eval_runs` is empty,
`src/eval/harness.py` does not exist, and no recall or precision figure has been
computed anywhere, so this is the last moment it can be set honestly.

**The rule.** A produced boundary matches a labeled boundary when all three hold:

1. they are the **same kind**, a start against a start and an end against an end
2. they are within **0.6 s**, which is 30 frames at 50 fps and 18 at 30 fps
3. the assignment is **one to one**, nearest pair first, each boundary used once

Recall is matched labels over all labels; precision is matched productions over
all productions. Both denominators include the boundaries nothing matched, which
is the half `segment_clip.py` named as missing.

**Clause 1 is what makes 30 frames safe, and it was measured rather than
assumed.** Over the 44 rally boundaries labeled on source 01, the smallest
distance between two adjacent boundaries of any kind is **32 frames**, a start at
18439 and its end at 18471. Kind blind, a tolerance of 30 puts a single produced
boundary inside that rally within reach of both its start and its end, and it
does so on 4 of the 43 adjacent pairs; the largest kind blind tolerance with no
ambiguity anywhere is 15 frames. Kind aware, the binding quantity is the nearest
**same kind** neighbour, which is **398 frames** for starts and 506 for ends, so
the ambiguity limit is about 198 frames and 30 sits far inside it rather than at
its edge.

**Confirmed against the full frozen set, 4.5x the evidence it was set on.**
Re-measured across all 200 boundaries before the freeze: the tightest nearest
same kind neighbour is 4.23 s, on source 03, against 7.96 s when the rule was
seeded on source 01 alone. That is 7x the tolerance rather than 13x, so the
headroom shrank as denser footage arrived and is still nowhere near binding; the
roomiest source is `301@1200-1800` at 36x. The value was not revisited and this
note is not an argument for revisiting it. It is the check that the clause which
makes 30 frames safe still holds, run once more on the set the harness will
actually use.

**Clause 3 exists because precision is a ratio of counts.** Without a one to one
assignment a single production near two labels is credited twice, which inflates
recall, and a single label near two productions absolves both, which inflates
precision. Neither is detectable in the output.

**Clause 2 is stated in seconds because the corpus is not one frame rate.** Ten
of the eleven registered sources are 50 fps and video 03 is 30. A flat 30 frames
would be 0.6 s on the ten and 1.0 s on the one, a 1.67x looser physical tolerance
on 2.9 percent of the labelable frames, chosen by nobody. Offsets are still
**reported** in frames, which is the unit section 11 asks for; only the tolerance
converts.

**What is not claimed about the value.** 30 frames was chosen by the project
owner. This file already records that the segmenter's boundary offsets run at a
median of 17.5 frames on the head clips, and 30 clears that comfortably, so a
reader may reasonably ask whether the tolerance was picked to clear a known
offset. That cannot be disproved and is recorded rather than argued away. What
can be put beside it: 30 frames is 0.6 s and about a quarter of the median
labeled rally of 116 frames, and it is far inside the 198 frame ambiguity limit
rather than at it. Both readings are available to a reader; neither is hidden.

**This is fixed, not provisional.** Changing it after a recall exists would make
it the dial this section exists to prevent. If it is ever changed, the change,
its date, its reason and both numbers belong here, and any figure computed under
the old value has to be restated or withdrawn rather than quietly replaced.

### A service let is a rally, and a mistake can be removed before freezing

Two protocol questions settled 2026-08-13 while labeling started.

**A service let is a rally and is marked as one.** The ball was in play, it is
the main camera, the calibration is right, and the segmenter firing there is
correct behaviour rather than a false positive, so leaving it unmarked would
penalise it for being right. ITTF puts the ball in play until the rally "is
decided as a let or a point", so a let is a completed rally that scored nothing
and the replayed point is a second rally. A let counts toward the gate, unlike a
replay, and carries `payload.let = true` only so Phase 5 can keep a one second
non-point out of a rally length distribution.

**TTHQ does not do this, measured rather than assumed.** Across their 27 paired
spans none lacks a receiver `Hit`, none has at most one `Bounce`, and none has a
`Netz` within 15 frames of its start; the earliest `Netz` inside any span is 42
frames in, which is a net clip mid rally. Their shortest span is 34 frames and
has a hit and a bounce, so it is a short point rather than a let. With 27 spans
and lets running perhaps 1 serve in 25 that is weak on its own, but they annotate
`Netz` attentively, 8 times across these spans, so a let they considered a rally
would have shown up.

**A label can be removed while its set is open, and this is a deliberate reading
of the spec rather than an oversight.** Spec section 8 says "Append-only.
Freezing a set makes it immutable and is the precondition for running the harness
against it." Those two sentences together say freezing is what makes a set
immutable; if append-only already meant that, the second is redundant.

The practical argument is the stronger one. A labeler who mis-keys a mark and
cannot remove it must leave a boundary they know is wrong in the set, and it
reaches Phase 4 as ground truth. A tool that cannot correct a typo does not
produce more trustworthy labels; it produces labels with known errors and no way
to say which. What append-only is really protecting against is labeling, then
looking at model output, then editing to agree with it, and freezing prevents
that. `labels_are_immutable_after_freeze` refuses the delete the moment a set is
frozen, which is the same trigger that refuses an insert, so that protection is
unchanged and is asserted by a test that re-reads the row afterwards.

### Replays are marked, and deliberately cannot move a gate

Decided 2026-08-13. A replay is not a rally and is never labeled as one, for a
reason stronger than double counting: **there is one calibration per video**,
13 keypoints from a single frame fitted to the main camera, so a replay shot from
a different angle would have its bounce coordinates projected through the wrong
homography entirely. It would also put a slow motion duration into the rally
length distribution and break Phase 2b's assumption that replays sit outside
rally spans.

**But they are marked, with `payload.replay = true`**, and those marks are
excluded from `gates[].have` so they cannot reach the 200 target. The reason is
attribution. Rally segmentation has no shot change signal and fires inside
replays: 3 of the 15 spans on video 10's head fall inside annotated replays, and
speed was measured as a discriminator and does not separate them, median 5.12 m/s
live against 4.14 m/s in replay with almost complete overlap.

**Measured over the annotated cuts: replays are 7.6 percent of frames against 7.5
percent for rallies**, 4,126 frames against 4,042. Only 10 of 27 rallies are
replayed, 0.37 per rally, but slow motion means each replay fills as many frames
as the point did. So replays are expected to be the largest single cause of false
positives, and without the marks Phase 4 would report one precision figure with
that cause invisible. With them it can report precision and precision excluding
replays, both with denominators, which is a measurement rather than a caveat.

`coalesce((payload->>'replay')::boolean, false)` is what does the counting, so a
label written before the flag existed counts as a rally rather than falling into
neither bucket and quietly stopping the gate.

### The labeler cannot see TTHQ's boundaries, and that is deliberate

`GET /label-sets` returns `origin = 'internal'` unless asked otherwise. The only
external set is TTHQ's own boundaries on footage this project is also labeling,
and a labeler who can open it sees where another annotator marked the same
frames. The agreement check would then measure how well they copied.

Hard rule 6 names model output rather than another human's labels, so the rule
does not cover this case; the reason behind it does, unchanged. It is a default
rather than a filter the caller passes, because a filter that has to be
remembered is one that gets forgotten. Three tests.

### TTHQ can supply 24 boundaries, and they are worth having for a different reason

58 `Begin` and `End` events exist in the three clean sections. **Only 24 sit past
the head clips**; the other 34 are inside the development set.

| Source | Head | Begin | End | Past the head | Where |
|---|---|---|---|---|---|
| 01 | 7,851 | 11 | 11 | 8 | frames 22,626 to 25,655 |
| 03 | 871 | 10 | 10 | 10 | frames 931 to 6,692 |
| 10 | 6,301 | 7 | 9 | 6 | frames 8,580 to 11,424 |

24 against a seeded gate of 100 is not a substitute for labeling, by a factor of
eight. What it is worth is an **agreement check on the human labeler** over
frames where both exist. Nothing else in Phase 3 checks the labeler at all:
throughput is self reported and the labels are their own ground truth, so a
systematic misreading of the protocol would be invisible.
`scripts/load_tthq_boundaries.py` loads them with `origin = 'external'` and a
citation, frozen on load, and its dry run reproduces the 24 and 34 above through
an independent code path.

**A disagreement there is a question, not a defect.** TTHQ's annotator had their
own definition of where a rally starts and it is not this project's protocol note.

### Media is served by the API, and a `<video>` cannot send a header

The bytes are not in the repository and the only process that knows where they
are is the API, so it serves them, with byte ranges, because a browser seeks by
asking for one and a server that always sends the whole file makes seeking cost
the length of the video.

A `<video>` element cannot attach an `Authorization` header to the requests it
makes. The obvious workaround is to put the access token in the query string,
and that is a bad trade: a URL reaches server logs, browser history and the
`Referer` of anything the page later loads, while a Supabase access token is
good for an hour across the whole API. So the API issues a **ticket** instead,
opaque and random, naming one video, expiring in fifteen minutes, able to do
nothing but fetch that video's bytes. The ownership question is answered when the
ticket is issued, under the caller's own RLS; the media route then does no
database work, because a seeking video makes many range requests a second.

The ticket store is in memory and therefore per process, which is honest for one
uvicorn process next to the labeler and would break behind more than one worker.
Recorded in the module rather than discovered later.

### The set is frozen, and what the two post-freeze checks found

Frozen **2026-08-14T00:51:14Z**, holding 240 labels of which **200 are rally
boundaries** and 40 are replay marks, across **5 sources and 4 distinct
matches**: 01 men's doubles, 03 mixed doubles, 10 women's singles, 301 men's
singles. 100 rally spans and 20 replay spans, every one paired, no duplicate
frames, no unclosed spans, no ambiguous marks, checked per source.

**Immutability was proven rather than trusted.** After freezing, an insert and a
delete were each attempted against the set and both were refused by
`labels_are_immutable_after_freeze` with the message naming the set, and the
label count was re-read afterwards and is unchanged at 240. Both attempts ran
inside transactions that were rolled back, so a trigger that had failed to fire
could not have cost a label either.

### Agreement with TTHQ: starts land on zero, ends differ by definition

`scripts/tthq_agreement.py` against their 24 boundaries past the head clips. All
24 matched; none of theirs was unmatched. This writes no `eval_runs` row and
none should exist: 24 is far below the seeded gate of 100 and this is a check on
the labeler, not a measurement of the segmenter.

| | n | median | range | p10 to p90 |
|---|---|---|---|---|
| start | 12 | **0.0 frames** | -1 to 3 | -1 to 1 |
| end | 12 | **-15.0 frames** | -26 to -4 | -25 to -8 |

**The start result settles the decision it was made to settle.** On 2026-08-13
the rules correct toss release was chosen and then reversed in favour of the
racket contact, partly because it matches TTHQ. That was an argument; this is a
measurement. A median of 0.0 with a 4 frame spread over 12 boundaries is
agreement, and the failure mode the reversal was guarding against would have
shown here as a median near -18 at 50 fps, the flight time of a legal toss. It
does not.

**The end result is a definitional difference and is recorded, not corrected.**
Our protocol says an end is the last contact the ball makes with a racket or the
table, whichever is later. Ours sit a median of 15 frames, 0.3 s at 50 fps,
**earlier** than theirs, which is about the flight time from a last contact to
the ball going dead against the floor or the net. So the most likely reading is
that TTHQ marks the end where the ball leaves play and this project marks it at
the last contact, which is what its protocol note says it does.

**What cannot be distinguished from this data, and is therefore not claimed.**
The end spread is 22 frames against the start's 4. Two explanations fit and
nothing here separates them: TTHQ's end may lag by a physically variable amount,
since a ball into the net dies sooner than one hit long; or our end may simply be
the harder judgement, since it asks which of a racket contact and a table contact
came last while the start is one unambiguous event. Both are plausible and the
data does not choose.

**Nothing is changed in response and nothing could be.** The set is frozen, the
protocol was fixed in advance, and Phase 4's ground truth is this project's
labels rather than TTHQ's. What the difference does mean is that **a reader must
not compare our end offsets against a TTHQ-based figure without subtracting
this**, and that is why it is written down before Phase 4 runs rather than
discovered inside it.

### Throughput was measured, and the exit condition does not say what it means

Read from `labels.labeled_at`, which is the only record of when labeling
happened. **The tool fixes are inside this measurement**, so the session is
reported in two halves rather than pooled: everything before 19:12Z on
2026-08-13 ran against a tool whose transport died fifteen minutes into every
source.

Active time excludes gaps longer than an idle cut, because a gap is the labeler
stopping rather than slowing. **The cut is reported at three values because it
moves the answer and no single one is privileged**, and choosing one after seeing
these numbers would be the same failure hard rule 3 describes for thresholds.

| idle cut | before the fix | after the fix |
|---|---|---|
| 2 min | 117.5 boundaries/hr | **199.1** |
| 5 min | 106.0 | **151.8** |
| 10 min | 106.0 | **138.2** |

Denominators: 44 rally boundaries in 22 to 25 minutes of active time before,
156 in 47 to 68 minutes after. Median seconds between marks, which needs no
threshold at all, is **19 before and 11 after**.

**The tool fixes are worth 1.3x to 1.7x and that is the robust result**, because
it holds at every cut and the comparison uses one threshold on both halves.

**The exit condition asks for 150 an hour and does not define the denominator.**
Post-fix labeling clears it at the 2 and 5 minute cuts and misses it at 10. This
was raised rather than resolved on 2026-08-13: picking the cut that passes would
be choosing the number, and it belongs to whoever owns the exit condition rather
than to whoever ran the query. **No single throughput figure should be quoted
from this**, and if one ever is, it needs its idle cut attached the way every
rate here carries its denominator.

### The cut was decided 2026-08-14, and the distribution decided most of it

The three cut points above reproduce exactly from `scripts/labeling_rate.py`,
which exists because they were first computed by an inline query that did not
survive the session. Running the whole distribution rather than three samples of
it changed the shape of the question in three ways, and only the last of them was
a judgement.

**The rate is a step function and two of the three published cut points were
never independent readings.** Active time changes only when the cut crosses an
actual gap, so the answer is constant between consecutive gaps. Post-fix:

| cut, anywhere in | active | rate |
|---|---|---|
| 1.6 to 2.3 min | 47.0 min | 199.1/hr |
| 2.9 to 3.3 min | 54.5 min | 171.8/hr |
| **3.9 to 6.0 min** | 61.7 min | **151.8/hr** |
| **6.0 to 19.9 min** | 67.7 min | **138.2/hr** |
| 19.9 to 23.7 min | 87.6 min | 106.8/hr |

The 5 and 10 minute cuts are not two readings of a curve, they are one point on
each of two plateaus. **The whole exit condition turns on one 6.0 minute gap**,
the only gap separating the plateau that clears 150 from the one that misses.

**The distribution has a natural break and it falls above the passing plateau.**
Post-fix gaps over a minute, in minutes: 1.2, 1.4, 1.6, 1.6, 2.3, 2.3, 2.9, 3.3,
3.9, 6.0, then 19.9, 23.7, 202.6. The largest ratio between consecutive gaps
inside the working range is 6.0 to 19.9, at 3.3x. A cut placed in that break
drops exactly the three gaps that are unambiguously the labeler having stopped,
and it gives 138.2. The 2 minute cut sits in the dense part of the distribution
where every extra 30 seconds moves the answer, which makes it the least stable of
the three rather than merely the most flattering.

**The condition says 200 boundaries, and 151.8 is a rate over 156 of them.** The
post-fix split was drawn after the fact and excludes the 44 boundaries labeled
against the broken transport. Over all 200, at the same plateaus: **129.6/hr in
the 6.0 to 19.2 minute break, 138.6 in the 3.9 to 6.0 one**, and the literal
reading clears 150 only at a cut of about 3.3 minutes or tighter. Reporting the
post-fix figure alone is defensible as a statement about the fixed tool. It is
not a statement about the condition as written, and the two were being conflated.

**Decision, by the project owner, 2026-08-14: the cut is the 6.0 to 19.9 minute
break, the rate is 138.2/hr post-fix and 129.6 over all 200, and Phase 3's third
exit condition is therefore MISSED.** Phase 2b proceeds on an explicit waiver.
The reasoning is that the two passing readings each depend on something that
cannot be defended on its own, one 6.0 minute gap and a post-hoc split, and a 1.2
percent margin resting on both is worth less than a miss recorded plainly.

**What the waiver costs, recorded rather than absorbed.** A phase exit condition
did not hold and the phase was closed anyway, which is the first time that has
happened in this project, and the rule in CLAUDE.md that a phase does not start
before the previous exit condition holds has been set aside once by name. Nothing
downstream reads this number: it is not an `eval_runs` row, no `claim_gates`
threshold governs it, and Phase 4's recall and precision do not touch it. What
made the waiver acceptable is that the set is frozen, so no further work could
lift the figure, and the condition was about whether scaling the corpus is
affordable rather than about whether any measurement is sound.

**The figure that answers the underlying question needs no cut at all**, and it
is the one to quote if a single number is ever wanted: **11 seconds median
between marks post-fix, against 19 before the tool fixes**, over 240 marks. The
1.3x to 1.7x tool improvement holds at every cut. Both are properties of the
distribution rather than of a threshold placed in it.

**One further degree of freedom, named because it was not before.** A gap over
the cut is dropped whole rather than truncated to the cut. Truncating would
credit the session with time nobody spent labeling and gives 114.6/hr at a 5
minute cut, so the convention here is the less flattering of the two. It is
asserted in `tests/test_labeling_rate.py` and the assertion was checked by
mutation.

### Precision needs an examined extent, and a part labeled source does not have one

Raised 2026-08-13 when the labeler asked whether a source could be left part
done. Recall and precision do not have the same relationship to partial
coverage, and treating them as though they do is a quiet way to report a wrong
number.

**Recall is unaffected.** Its denominator is the boundaries that were labeled,
so labeling half a source measures the same thing on half the evidence.

**Precision is not.** Its denominator is the boundaries the segmenter produced
inside the region a human actually examined, and a production that matched
nothing is a false positive only if somebody looked there and found no rally. A
production in footage nobody watched matched nothing for a reason that says
nothing about the segmenter. So **the frozen frame set for Phase 4 must be built
from examined extents rather than from whole sources**, and the extents have to
be recorded while the labeler still remembers them.

The direction of the error is worth stating, because the convenient default is
not neutral. Ending an extent at the last mark **helps** precision: it excludes
exactly the footage where the segmenter might fire unchecked. Extending it to
the end of the source hurts precision for the mirror reason. Neither is a
measurement, which is why the extent is a fact to record rather than a
convention to pick.

| source | labelable | marked | examined extent |
|---|---|---|---|
| source | labelable | marked | examined extent |
|---|---|---|---|
| 01 | 7,851 to 30,000 | 8,344 to 29,168 | the full labelable range |
| 03 | 871 to 9,000 | 931 to 8,800 | the full labelable range |
| 10 | 6,301 to 15,000 | 7,072 to 14,116 | the full labelable range |
| 301 | 0 to 30,000 | 98 to 29,582 | the full labelable range |
| 301@1200-1800 | 0 to 29,999 | 54 to 9,971 | **0 to 9,971**, on the labeler's report |

The first four were labeled to the end and reported finished, so their examined
extent is the whole labelable range. **`301@1200-1800` is the exception and is
the reason this table exists.** Labeling stopped there the moment the 200th
boundary was marked, and the labeler confirmed on 2026-08-13 that they stopped
watching at the last mark rather than continuing past it. So 20,028 frames of
that source, 6.7 minutes, were never examined and are outside the evaluation.

**The direction of that choice is stated rather than left implicit.** Ending an
extent at the last mark is not neutral: it excludes exactly the footage where the
segmenter might fire unchecked, so it can only help precision. It is used here
because it is what the labeler reports happened, not because it is the safe
default, and it is recorded so a reader can see which way the omission points.

Phase 4's frame set is therefore built from these five extents rather than from
five whole sources.

### Source 01 cuts cameras on the serve, and 03 does not

Observed by the labeler on 2026-08-13 while labeling the two sources back to
back, and recorded rather than acted on. **Video 01 cuts between a close up and
the wide angle, and it does so at the moment the serve is struck.** Video 03
holds one camera, which is what made it noticeably easier to label.

This lands on the exact frame the protocol names. A start is the racket contact
that serves the ball into play, and on 01 that frame is sometimes the cut
itself, so the strike may not be visible in the wide shot at all. **The direct
consequence is a suspected late bias on source 01's starts**, because the
labeler's best available frame is the first one after the cut rather than the
contact. Nothing here measures that, and this is not a reason to relabel: it is
a reason for Phase 4 to report **per source** rather than only pooled, alongside
the per rally reporting hard rule 10 already requires.

It also predicts, before anything is run, that **the segmenter's boundary
offsets should be worse on 01 than on 03**. If that turns out to be true it is
about the footage rather than the method, and saying so afterwards is worth much
less than saying so now.

**And it is the same missing signal three other findings are about.** There is
one calibration per video, 13 keypoints from a single frame fitted to the main
camera, so anything the pipeline computes inside a close up is projected through
the wrong homography, exactly as recorded for replays. Rally segmentation has no
shot change signal and speed does not supply one. Table keypoint detection would,
and it is not built. Nothing is being changed in response; the point of writing
it down is that Phase 4 will otherwise read a footage property as a method
property.

Density differs between the two sources by more than 2x and the same caution
applies: one rally per 20.1 s on 01 against 9.7 s on 03, with median rally
durations of 2.32 s and 1.38 s. Two sources is not a corpus figure.

### Three defects found by using the tool, 2026-08-13

Reported by the labeler after about twenty minutes of real use, and each turned
out to be a mechanism rather than a rough edge. All three were invisible to the
630 tests passing at the time, for reasons worth keeping.

**1. No label could be removed from the browser, by any route.** `create_app`
set `allow_methods=["GET", "POST", "OPTIONS"]`, so the CORS preflight for
`DELETE /label-sets/{id}/labels/{id}` was answered **400** and the browser never
sent the request. Both undo and the per-mark cross failed, and the message the
labeler saw was the frontend's generic fallback, because a blocked preflight
makes `fetch` reject with a `TypeError` rather than return a response, so the
branch that would have named the reason never ran.

The route itself was correct and its tests passed throughout. **`TestClient`
calls the app directly and sends no preflight**, so the entire suite was
structurally unable to see this: it proves a route works once called, and the
defect was that a browser was not allowed to call it. That is the same shape as
the Phase 1 finding where `python -m src.worker.runner` registered no handlers,
and the same lesson, which is that a documented capability has to be exercised
through the path the product actually uses.

Fixed by adding `DELETE`, and by seven tests in `tests/test_api_cors.py` that
assert the preflight per method rather than the route. **Not a wildcard**: one
test asserts `PATCH` is still refused, because there is no update route by
design and the schema's immutability triggers are written on that basis.

**2. A seek that never completed killed the transport for the rest of the
session.** `seekToFrame` resolved only on a `seeked` event, and two ordinary
things make that event never arrive: assigning `currentTime` a value the element
is already at is defined to do nothing, and a seek into footage the element
cannot fetch leaves it seeking indefinitely. `LabelTool`'s coalescing pump holds
a one-at-a-time latch across that await, so **one unresolved seek left the latch
true for the life of the page**, after which every later seek was dropped on the
first line while `goto` went on moving the frame counter.

The symptom is why it took a human to find. The counter jumped to the mark and
the picture stayed where it was, so `[` and `]` looked like they did nothing;
play stopped responding because the element was still seeking and `play()` was
being cancelled. Nothing errored and only a page reload recovered it.

`seekToFrame` now settles three ways and says which: `seeked`, `already-there`
for the no-op assignment, and `failed` on a media error or a 2 s timeout. The
pump treats `failed` as a reason to fetch a fresh media ticket rather than as a
reason to stop.

**3. The media ticket put a fifteen minute ceiling on a labeling session.**
`TICKET_LIFETIME_S` was measured from issue, and `api.mediaUrl` asks for a
ticket once per source change and discards the `expires_in_s` the API returns.
Fifteen minutes in, every range request 403s, so the element can fetch nothing
it has not already buffered and defect 2 turns that into a dead tool. Against a
target that is roughly eighty minutes of labeling, the ceiling is the binding
constraint on the session rather than an edge case.

**The expiry now slides on use, and that is a change to a constant with a
recorded rationale.** The property that rationale is actually about is that a
ticket found in a log later is worthless, and that still holds: a renewed ticket
dies fifteen minutes after the session using it stops. What it is not, and the
module docstring already said it was not, is a bound on how long somebody may
label. A ticket can still do nothing but fetch the bytes of one video its holder
was entitled to see when it was issued.

`test_an_expired_ticket_does_not_resolve` asserted the old behaviour and was
**replaced rather than loosened**: the case it was really about, a ticket nobody
is using, is now its own test, and three more pin renewal, the death of an idle
renewed ticket, and that renewal does not widen what a ticket can reach. Checked
by mutation: removing the renewal fails the two new tests and leaves the expiry
tests passing.

A labeler idle longer than the lifetime still lapses, so the frontend recovers
rather than relying on the slide. A failed seek or a media error re-issues the
ticket, and the playhead is restored on reload instead of the element landing
back on the first labelable frame.

**Two smaller things fixed alongside, both reported as one complaint.** Undo
took `labels[labels.length - 1]`, and `GET /label-sets/{id}/labels` orders by
`frame_idx`, so undo removed the mark furthest into the source rather than the
newest one. The two agree only while labeling strictly forward and stop agreeing
the moment the labeler jumps back to fix something, which is when undo is
reached for. It now selects on `labeled_at` and the button names the mark it
will remove. And the per-mark delete existed as a bare grey cross that was
effectively invisible against the panel; it is now a labelled control.

**No throughput figure is taken from the session that found these.** It ran
against a tool that stopped working every fifteen minutes, and 150 an hour is a
number to measure rather than to assert.

### Deviation from `src/db.py`: the API pools connections

`src/db.py` says there is no pooling layer. That sentence is about the worker,
which holds one connection across a `FOR UPDATE SKIP LOCKED` transaction. An API
is the opposite shape, and connecting costs 212 to 362 ms against the session
pooler, measured above, which would sit between a keystroke and a stored
boundary. `no Celery, no Redis` in CLAUDE.md is about the queue rather than about
libpq connections, so this is a new decision rather than a reversal. The pool
runs a liveness check as a connection leaves it, because this project has already
lost a job to the pooler reaping an idle socket.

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

This is not as bad as it looks, and the reason is in `video_list.txt`. Each of
the three is an `ffmpeg` section from the start of a much longer YouTube match,
so footage past the section is outside the detector's training set for the same
reason the section is, and is bounded by match length rather than by TTHQ. Spec
section 11 asks for "200+ boundaries across 3+ videos", and three is exactly how
many clean sources exist.

**The sections are not all ten minutes, and the arithmetic below depends on
that. Corrected 2026-08-12** from `backend/corpus/manifest.json`, which was
generated from `video_list.txt`:

| Entry | Section | fps | Frames in the cut | Frames on disk as a head |
|---|---|---|---|---|
| 01 | 00:00:00 to 00:10:00 | 50 | 30,000 | 7,851 |
| 03 | 00:00:00 to 00:05:00 | 30 | 9,000 | 871 |
| 10 | 00:00:00 to 00:05:00 | 50 | 15,000 | 6,301 |

So the whole annotated corpus outside the detector's training set is **54,000
frames, about 17 minutes**, of which 15,023 are the head clips already fetched
and now spent as rally segmentation's development set. **That leaves 38,977
frames, about 13 minutes, of clean footage that `fetch.py --only 01,03,10`
already knows how to fetch today.** At the 1,553 frames per rally measured on
these three videos that is roughly 25 rallies, so **about 50 boundaries against a
Phase 3 target of 200.**

**Phase 3 therefore needs footage past the annotated sections**, which is a
different `ffmpeg` range over the same three YouTube ids. Reaching 200
boundaries needs roughly 155,000 frames at that density, so about 116,000 more
than the sections hold, which is 39 more minutes drawn from matches that run far
longer than that. Nothing about the sources changes and no new contamination
question opens; what is missing is a `fetch.py` mode that takes a range rather
than the manifest's fixed one.

**Two things in the paragraph above were superseded on 2026-08-12. See the
Phase 3 section.** The `fetch.py --range` mode now exists. And "matches that run
far longer than that" is false for two of the three: measured from the source
metadata, video 01 is 19.7 minutes against a 10 minute section and video 03 is
9.0 against 5. Only video 10 runs far longer. Exhausting all three yields 188,857
frames, which brackets at 196 to 242 boundaries against a target of 200, so a
fourth source was added rather than landing on the target with no margin.
The 1,553 frames per rally used in the two paragraphs above is the optimistic end
of that bracket; the whole cut reading is 1,929, and the Phase 3 section reports
both rather than choosing.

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
set, `video_list.txt` takes ten, five and five minutes from the start of full
matches, and footage past those sections is clean for the same reason the
sections are.

**What `fetch.py` can and cannot do today, checked rather than assumed.**
`--only 01,03,10` already fetches the whole annotated section, not a head;
`--split test` is the mode that fetches heads. So the next 39,000 frames need no
new code. **What it cannot do is fetch past the section**, because the range
comes from `manifest.json` and is fixed per entry, and that is what the
remaining 116,000 frames need. A range argument that overrides the manifest, and
records the range it used, is the whole change.

**Built 2026-08-12 as `--range`**, and it turned out to be more than an argument:
a range fetch is a different video with its own `source_ref`, because its frame 0
is not the cut's frame 0. See the Phase 3 section.

---

## Phase 2b: three things found before any of it ran, 2026-08-14

Nothing has been run on the GPU. These were found while working out what 2b
covers, and two of them would have produced numbers that had to be thrown away.

### The 9.3x saving does not apply to the footage Phase 4 measures

**Rally segmentation has to run over the whole examined extent, not only inside
labeled rally spans.** If detection runs only inside the spans, the segmenter can
only produce boundaries where the answer already is: precision's denominator
becomes structurally empty and recall is measured on input that has been told
where to look. That is the measurement Phase 4 exists to produce.

Measured over the five extents rather than estimated, at the 0.267 s/frame this
file budgets with, on AC:

| source | examined extent | rally span frames | pct |
|---|---|---|---|
| 01 | 22,149 | 2,489 | 11.2 |
| 03 | 8,129 | 2,117 | 26.0 |
| 10 | 8,699 | 1,146 | 13.2 |
| 301 | 30,000 | 2,405 | 8.0 |
| 301@1200-1800 | 9,971 | 951 | 9.5 |
| **total** | **78,948** | **9,108** | **11.5** |

**5.86 GPU hours over the extents against 0.68 restricted to the spans.** The
8.7x is real and it is not wrong, but it applies to corpus footage that is not
being evaluated. The 2.6 GPU hour figure in the Phase 2 sizing section is the
wrong budget for the part of 2b that feeds Phase 4, and the 11.5 percent here is
consistent with the 10.7 percent measured earlier on different footage.

The intended split is therefore `detect` and `rally` over all five extents, and
`uplift` and `bounce` only inside labeled rally spans, since reconstructing a
crowd shot is not a thing worth 3D.

### Source 301 has no annotation of any kind, and rally segmentation needs one

`rally.py` needs a camera pose for all four of its vetoes: the geometry veto
directly, and both speed vetoes through `metres_per_pixel_at_table`. The pose
comes from 13 annotated table keypoints. TTHQ ships those for 20 videos and
**301 is not one of them**, so there is no `301_cut_keypoints.csv` and no events
file either. 301 and 301@1200-1800 are 39,971 of the 78,948 examined frames, 62
of the 200 boundaries, and one of the four matches.

**One hand labeled set is enough, because 301's rallies are all one camera.**
Checked on four rally spans spread from frame 137 to 29,495: identical framing,
table in the same position, differing only in the advertising boards and the
score overlay. 301 cuts to close-ups between points, not during them.

This was got wrong once in the same session and the correction is recorded rather
than quietly applied. The first reading was that 301 would need one keypoint set
per shot, which would have made it a large manual job and was the basis for a
recommendation to drop the source. That was inferred from how the TTHQ
broadcasts behave and was not measured on 301, and it is wrong.

`scripts/keypoint_clicker.py` builds a self contained page for clicking the 13
points against the native resolution frame, and `scripts/write_keypoints.py`
checks and writes them. Ours land in `corpus/keypoints/` with `origin=manual` on
the first line, never in the TTHQ annotation directory.

**A hand labeled set is checked, not trusted, and the mirror is why.** A table is
symmetric, so swapping the near and far edges fits a homography exactly as well.
Measured on TTHQ's own source 03 annotation:

| | correct | near and far edges swapped |
|---|---|---|
| coplanar reprojection, median | 1.49 px | 1.49 px |
| camera centre, z in the surface frame | +2.16 m | **-2.16 m** |
| net tops 9 and 10, held out of both fits | 3.17 px | **78.15 px** |

**The residual is identical and cannot see it.** What sees it is the camera
solving below the playing surface and the two net tops, which are barred from the
homography for being 0.1525 m above the plane and are therefore an independent
check. This is the concrete payoff of the calibration section's claim that
keypoints 9 and 10 pay for themselves, and it is now a test.

**Labeled and checked 2026-08-14, on frame 5,870.** All four checks passed on the
first attempt and the set is comparable to TTHQ's own work:

| | 301, hand labeled | TTHQ 03 | TTHQ 10 |
|---|---|---|---|
| coplanar reprojection, median | 2.06 px | 1.49 | 2.16 |
| coplanar reprojection, worst | 3.53 px | 4.60 | 8.05 |
| net tops 9 and 10, held out | **11.56 px** | 3.17 | 5.49 |

The held out net tops are 2 to 3x looser than TTHQ's, which is what hand clicking
costs and is well inside the 40 px bound. The pose solves to a focal length of
2461.6 px, a 43 degree horizontal field of view on a 1920 wide frame, with the
camera 10.0 m out, 5.0 m up and 0.6 m off centre. `keypoint_source` records that
these are ours.

**`301@1200-1800` reuses the same 13 coordinates, and that is checked rather than
assumed.** It is a separate `source_ref` with its own file and frame numbering
but the same match, so the camera should not have moved. The 301 keypoints were
drawn onto frames inside three labeled rally spans of the range cut, spread from
frame 71 to 9,914, and land on the table in all three. Frame 9,914 is near the
end of its examined extent and carries different arena signage, so the check
spans the whole of what Phase 4 will read. The file records frame 5,961.

### The keypoint selection picked the wrong camera at 2b's scale

`run_2a.py::keypoints_for` picked the annotated set **nearest the middle of the
range**. That is right for a head clip, which is one shot, and wrong over an
extent. Clustering each video's fully annotated sets by median keypoint offset:

| source | sets | distinct cameras | rally camera |
|---|---|---|---|
| 01 | 18 | **10** | 6 sets, frames 823 to 26,573 |
| 03 | 9 | 1 | all 9 |
| 10 | 7 | 4 | 4 sets, frames 89 to 2,416 |

The middle of 01's extent is frame 18,925, whose nearest annotated sets are
16,402 and 20,944, **both close-ups**. So all 22,149 frames would have been
calibrated through a camera that was not filming the rally, and nothing would
have raised.

**The rally camera is the one annotated most often, and that is measured rather
than assumed.** On 01, three of the six sets in the largest group fall inside
labeled rally spans and no set from any other group does, while four of the
one-off groups fall inside labeled **replay** spans. On 03, two of the nine fall
inside rallies. On 10 no keypoint frame lands inside a rally at all, so it was
checked against the footage instead: frame 89 is the wide camera the rallies are
shot on, and 9,160 and 10,505 are oblique angles.

**The search is over the whole video, not the requested range.** Source 10's
rally camera is annotated only at frames 89 to 2,416, entirely outside its
examined extent of 6,301 to 15,000. Restricting to the range finds only the two
oblique one-offs.

**Within the chosen camera the nearest set is used, not an average**, because one
of the three cameras is not static. 03 and 10's rally cameras agree to 1.0 to 2.8
px pairwise across their sets; 01's spreads 5.0 to 21.5 px with a median of 15.5,
so it drifts or zooms across the source. At the 26 mm per pixel this file
measures, 15.5 px is about 0.4 m, and an average would be wrong everywhere rather
than right once.

Now `src/api/services/table_keypoints.py`, with the selection out of the script
and the measurements above in its docstring. 01's extent resolves to keypoint
frame 21,813 rather than 20,944 and 10's to 2,416 rather than 10,505.
**Video 10 frames 0 to 300 still resolves to frame 89**, so the closed Phase 2a
result is unchanged and is not being restated; a test asserts it. Reverting the
rule fails three tests with exactly the wrong frames named above.

**The 20 px clustering tolerance is not tuned.** Within a camera the sets agree
to 1 to 21 px and between cameras they differ by 245 to 402 px, so anything in
that two order of magnitude gap gives the same grouping. The grouping is greedy
and single pass, so two members of one group can exceed the tolerance from each
other while each is within it of the group's first member, which is why the gap
rather than the value is what makes it safe.

### Pass one ran, 2026-08-14, and what it cost

`detect` and `rally` across all five examined extents, through the real queue.

| source | frames | detections | wall min | p50 ms | p95 ms | max ms |
|---|---|---|---|---|---|---|
| 01 | 22,149 | 22,148 | 107.7 | 289.2 | 301.4 | 1378.0 |
| 03 | 8,129 | 8,128 | 37.9 | 270.4 | 285.4 | 1529.4 |
| 10 | 8,699 | 8,698 | 43.4 | 292.0 | 303.5 | 671.0 |
| 301 | 30,000 | 29,999 | 122.7 | 239.0 | 245.7 | 1339.5 |
| 301@1200-1800 | 9,971 | 9,970 | 41.8 | 242.8 | 253.9 | 978.7 |
| **total** | **78,948** | **78,943** | **353.5** | | | |

**5.89 GPU hours against the 5.86 estimated**, which is the 0.267 s/frame budget
holding to within half a percent across five sources. One detection short per
source is the triplet edge, which is documented behaviour rather than loss.

**Every run was on AC and the distributions say so**, which is the check the
absence of a `power_source` column leaves to habit. The p50 spans 239.0 to 292.0
ms, all far from the 780 ms an unplugged run produces, and each p95 sits within
15 ms of its p50. Sampled during 301's job: 2070 MHz and 41.5 W, against the 1132
to 1470 MHz and 13.8 to 17.2 W measured on battery.

**No stall of the kind this machine has produced before.** The largest single
call was 1529.4 ms against a 270.4 ms median in the same job, 5.7x, carrying 1.3
s of excess over a 2,271 s job. The 2026-08-12 stall was 128 seconds in one call.
The run script's STALL label fires at 3x and therefore fired on three of these
five, so it prints the excess beside the ratio: the ratio alone does not separate
a 1.3 s hiccup from a 128 s stall.

**A drift that was not one.** The p50 rose 270.4, 289.2, 292.0 across 03, 01 and
10 in run order and was noted here as monotonic. 301 then came in at 239.0 and
301@1200-1800 at 242.8, the two fastest. The spread is variation between sources,
not thermal drift, and the earlier reading is corrected rather than left standing.

### What the segmenter produced, as a shape check

| source | produced spans | labeled spans | produced frames | labeled frames | pct of extent |
|---|---|---|---|---|---|
| 01 | 58 | 22 | 6,007 | 2,489 | 27.1 |
| 03 | 35 | 40 | 5,039 | 2,117 | 62.0 |
| 10 | 16 | 7 | 2,121 | 1,146 | 24.4 |
| 301 | 92 | 23 | 10,475 | 2,405 | 34.9 |
| 301@1200-1800 | 37 | 8 | 3,293 | 951 | 33.0 |
| **total** | **238** | **100** | | | |

**This is not precision and no rate is computed from it.** No matching has been
done, no tolerance applied, no frame set frozen and no `eval_runs` row exists.
Phase 4 is what turns these into numbers, under the tolerance seeded on
2026-08-13.

What can be said without matching anything: the segmenter produces 238 spans
where 100 were labeled, and the direction is consistent with two things already
recorded. Replays are segmented as rallies, because there is no shot change
signal, and 20 replay spans were labeled across the corpus. And 03 is the source
whose between points footage is the table with the ball on it, which is where it
covers 62 percent of its extent against 26 percent labeled.

### The defect that stopped it, and what it means for everything before

`301@1200-1800`'s detect job failed with
`KeyError: '301@1200-1800' is not in the manifest`. The `detect` handler resolved
media through `src.corpus.resolve`, which requires a manifest key, and a
`--range` fetch names its own file and has no manifest entry.

**CLAUDE.md already required the other route**: anything mapping footage to a
path goes through `src/api/services/media.py`. The handler did not, so **no range
fetched source could be detected through the queue at all**, and 2 of the 5
examined extents are range fetches. It survived Phase 1 and all of Phase 2a
because every detect job before this ran on a plain manifest key.

Fixed 2026-08-14 to use `media.resolve_source`. Two tests: one behavioural,
showing the range ref resolves while `corpus.resolve` still raises on it, and one
structural, reading the handler's own source, because calling `detect` for real
needs torch and a GPU. Checked by mutation. The `rally` failure beside it was
purely downstream, with no detections to read.

### Pass two ran, 2026-08-14, and closes Phase 2b's work

`uplift` and `bounce` across the same five sources. Minutes rather than hours,
because both follow produced rallies rather than frames.

| source | rallies | trajectories | bounces | trajectories with no bounce |
|---|---|---|---|---|
| 01 | 58 | 58 | 42 | 35 |
| 03 | 35 | 35 | 39 | 11 |
| 10 | 20 | 20 | 13 | 11 |
| 301 | 92 | 92 | 50 | 63 |
| 301@1200-1800 | 37 | 37 | 23 | 26 |
| **total** | **242** | **242** | **167** | **146** |

**Every rally has a trajectory.** 146 of 242 trajectories yielded no bounce,
which is 60 percent, and the obvious reading is that uplift's height error is
costing contacts at volume the way it cost 11 of 14 in Phase 2a. **That reading
is not supported by the split below and is not adopted.**

Trajectories divided by whether their span overlaps a labeled rally at all:

| | trajectories | at least one bounce |
|---|---|---|
| overlaps a labeled rally | 93 | **65** |
| does not | 149 | **31** |

**70 percent against 21 percent.** Most of the no bounce population is the
segmenter's over production rather than uplift: a crowd shot has no contact to
find, and 238 spans were produced where 100 were labeled. So the headline 60
percent is mostly a segmentation fact, not a reconstruction one.

**What this does not establish, and must not be read as.** Overlap is not a
match: no tolerance has been applied and a span can overlap a labeled rally
without being it. "At least one bounce" is not a correctness check, since nothing
here says the contacts found are in the right place or at the right time. And the
28 of 93 overlapping trajectories that yielded nothing are where the uplift
question actually lives; this split cannot separate "the heights are too far out"
from "the span overlaps a rally but is mostly not it". Uplift's 5 to 72 cm on
real footage remains the largest open question going into Phase 4, unchanged.

**`bounce` does not converge, and that is a property of the handler.** It selects
trajectories whose rally has no `bounces` row, so the 146 that legitimately
contain no contact match forever and every run reprocesses them. It is idempotent
and costs about half a second per source, and the alternative is a skip rule that
guesses at intent, so it is recorded rather than fixed.

### The resume rule was wrong for pass two, and it cost a source

The first pass two run skipped source 10 entirely, leaving 16 of its 20 rallies
with no trajectory. `already_done` matched `uplift` and `bounce` on job history,
and video 10 carries uplift and bounce jobs from **Phase 2a on 2026-08-12**,
three days before its 2b rallies existed. A job that ran before the rallies
existed cannot have processed them.

Fixed by asking the question the handlers ask: skip only when no work remains,
using the same selection each handler uses, so the two cannot drift apart.
Checked by mutation, and the mutant reproduces the skip. The frame range match
for `detect` and `rally` is unchanged and was never affected, because those carry
their range in the config.

### Three interruptions, none of which cost a completed job

The run was stopped twice by session teardown and once by this defect. Each time
the partial `detect` job was left `status = 'running'` with a heartbeat that
stopped advancing, which is the one state indistinguishable from a live worker,
and each was marked `failed` by hand with the reason rather than left. **No
partial rows existed in any case**, because the handler writes once in a single
transaction at the end, and that was verified by counting `detections` for each
zombie before touching it.

**Resume worked every time.** A succeeded job over the same video and exact frame
range is skipped, and the third launch re-ran only the one extent that had
failed. The cost of an interruption was the partial job and never a completed
one, including 301's 122.7 minute detect job which survived the last relaunch
untouched. The final launch was detached with `Start-Process` rather than run as
a child of the session, which is what stopped the teardown problem recurring.

---

## Phase 4: measurement, 2026-08-14

`src/eval/harness.py` for the matching rule, `src/eval/median.py` for the
order statistic interval, `src/eval/phase4.py` for the database side,
`scripts/run_phase4.py` to run it. Full account in `PHASE4-RESULTS.md`.

**Exit condition, spec section 13:** *three numbers exist in `eval_runs` with
intervals.* **Met.** 54 rows.

| Metric | Value | 95 percent interval | n | Method |
|---|---|---|---|---|
| `rally_boundary_recall` | **0.465** | 0.397 to 0.534 | 93 / 200 | Wilson |
| `rally_boundary_precision` | **0.195** | 0.162 to 0.233 | 93 / 476 | Wilson |
| `rally_boundary_median_offset_frames` | **+12.0** | 8 to 15 | 93 | order statistic |

**The frame set is the five examined extents, not five whole sources.** Frozen
2026-08-14T20:14:07Z, **78,953 frames**, digest `e3a56baa...9b33`, both endpoints
included. `frame_set_digest` in migration 0001 and `digest_of` in
`src/eval/frame_set.py` were both applied to this membership and agreed. It is
the first set large enough for an ordering or collation difference between them
to have shown, and none did.

**Four produced spans were excluded by the extent rule**, all on video 10, all
from Phase 2a jobs on 2026-08-12 inside the development head Phase 3 was
forbidden to label. The rule excluded them, not a date filter.

### Per kind, which is where the result lives

| Kind | Recall | Interval | Median offset, matched pairs | Interval | Median offset, uncensored |
|---|---|---|---|---|---|
| start | **0.330** | 0.246 to 0.427 | -18.0 frames | -22 to 7 | **-31.0** |
| end | **0.600** | 0.502 to 0.691 | +15.0 frames | 12 to 16 | **+19.0** |

**Read the uncensored column for anything comparative.** A matched offset exists
only inside the tolerance, so the ±30 window clips the distribution and pulls the
conditional median toward zero. The `eval_runs` rows carry the matched figure,
which is the right one for "how far out were the boundaries we found", and they
say so with `config.censored_at_tolerance`. The uncensored figure comes from
`scripts/annotation_agreement.py` at a 250 frame window.

**Starts are opened early and ends closed late, and the two halves have
different owners.** Three annotations of the same footage exist and only one is a
model, so which side moved is answerable:

| Kind | TTHQ minus ours | segmenter minus ours | **segmenter minus TTHQ** |
|---|---|---|---|
| start | **0.0** (n=12, range -3 to 1) | -31 (n=93) | **-31** (n=11) |
| end | +15 (n=12) | +19 (n=93) | **+2** (n=11) |

**On starts the segmenter is the outlier.** Our labels agree with an independent
annotation team at a median 0.0 frames, on every source including 03, and the
segmenter is displaced from TTHQ by the same amount it is displaced from us.

**On ends our own protocol is the outlier**, by the design decision that made it
one. TTHQ and the segmenter agree with each other to +2 frames and both sit about
15 after ours. So end recall of 0.600 is suppressed by a protocol choice rather
than by model error. That choice was deliberate and recorded in advance; what is
new is that it is now measured rather than assumed.

n is 11 or 12 with per source cells of 3 to 5. Enough to say the labeling is not
idiosyncratic, not enough to bound it, and no `eval_runs` row is written for the
same reason the Phase 3 agreement check wrote none.

**So recall is a joint test of finding the rally and agreeing about the instant,
and it cannot separate them.** With starts centred at -31 against a tolerance of
30, about half of them fall outside by definition rather than by failure. Do not
read 0.465 as the first alone.

### Per source, and per rally

| Source | Recall | Precision | Rallies with both boundaries |
|---|---|---|---|
| 10 | 0.929 (13/14) | 0.406 (13/32) | 6 of 7 |
| 01 | 0.705 (31/44) | 0.267 (31/116) | 11 of 22 |
| 301 | 0.500 (23/46) | 0.125 (23/184) | 5 of 23 |
| 301@1200-1800 | 0.312 (5/16) | 0.068 (5/74) | 1 of 8 |
| 03 | 0.263 (21/80) | 0.300 (21/70) | **0 of 40** |
| **pooled** | **0.465** | **0.195** | **23 of 100** |

Every per source denominator is below the seeded gate of 100, which is the gate
working. **23 of 100 rallies had both boundaries found and 47 had exactly one**,
which is the correlation hard rule 10 predicts and the reason the pooled
interval overstates the evidence on its own.

**Video 03 carries 40 percent of the label set and returns the worst recall**, so
the pooled figure is weighted toward the source the segmenter handles worst. The
cause is span length rather than detection: 36 of its 40 labeled rallies lie
**wholly inside** a produced span, its rallies are the shortest in the corpus at
a median 41 frames while its produced spans run 107, and one production contains
four whole labeled rallies. It covers 62 percent of its extent against 26 percent
labeled. This is the source whose between points footage is the table with the
ball on it, recorded above, so a motion based veto has nothing to close a span
on. It also carries the tightest tolerance, 18 frames rather than 30, because
0.6 s at 30 fps is fewer frames.

### Source 01's camera cut: not supported, and a reading this file first got wrong

**Withdrawn.** This section first reported the 2026-08-13 prediction as confirmed
with the sign reversed, on the strength of 01's **matched** start offsets sitting
at +12 frames against -16 to -22.5 elsewhere. Matched offsets exist only inside
±30, and 01's displacement sits near that edge, so its surviving pairs are a right
hand slice of its distribution and their median is not its median.

Uncensored, every labeled start against its nearest produced start:

| Source | n | Median | In seconds | Inside the window |
|---|---|---|---|---|
| 10 | 7 | -16 | -0.32 s | 7 of 7 |
| **01** | 22 | **-27** | -0.54 s | 14 of 22 |
| 301 | 23 | -37 | -0.74 s | 10 of 23 |
| 301@1200-1800 | 8 | -46 | -0.92 s | 1 of 8 |
| 03 | 40 | -33 | **-1.10 s** | 1 of 40 |

**Every source is displaced the same way and 01 has the second smallest
displacement of the five.** There is no 01 anomaly, so the prediction is neither
confirmed nor refuted: 01 is ordinary here.

**The proposed mechanism is separately not supported.** It said the labeler
cannot see the strike through the cut and marks late. TTHQ's four starts on 01
sit at a median **-0.5 frames** from ours, range -2 to 1. Four boundaries is thin
and it is the only independent evidence there is.

**The prediction as stated cannot be tested regardless**, because it compares 01
against 03 and 03 returned one matched start out of 40. What survives is that 01
has the widest matched start spread of any source, -30 to 23; the cut may make 01
harder to label, and nothing here shows it moved 01's starts either way.

### What the misses are

Of the 107 labeled boundaries that matched nothing: **0** lost a production
within tolerance to another label, 63 have a same kind production within twice
the tolerance, 44 beyond that, and **0** have no same kind production anywhere in
their source. Nearest distance runs from 19 frames to 329 with a median of 45.
**Almost none of these is a rally the segmenter did not see.**

**The seeded rule cost nothing.** Greedy nearest first made 93 pairs and a
maximum cardinality assignment under the same tolerance also makes 93. The two
were computed separately so the run could say so rather than assume it.

### What the false positives are made of

Every produced boundary that matched nothing is one of exactly two things, and
the split decides what could ever fix it.

```
476 produced - 200 labeled = 276  surplus, no labeled counterpart to match
200 labeled  -  93 matched = 107  missed on placement
                             383  false positives
```

| | n | Precision | 95 percent Wilson |
|---|---|---|---|
| achieved | 93 / 476 | **0.1954** | 0.1623 to 0.2334 |
| ceiling, every labeled boundary matched | 200 / 476 | **0.4202** | 0.3766 to 0.4650 |

**A perfect boundary definition is worth at most 2.15x and lands at 0.420.** That
is the entire headroom available to placement work, redefinition or offset
correction combined. **72 percent of the false positives cannot be recovered by
any of it.** `surplus` is signed and video 03 is negative, 70 produced against 80
labeled, because its failure is merging rather than invention.

By what footage they sit in, using span overlap rather than the tolerance: **93
on a labeled rally, 34 on a labeled replay, 256 on neither.** 128 of 238 produced
spans, 53.8 percent, overlap nothing a human marked, covering 8,321 frames.

**The check that makes those real false positives rather than a labeling gap:**

| Source | Extent | Labeled | Produced | Spans labeled | Spans produced | Ratio |
|---|---|---|---|---|---|---|
| 01 | 22,150 | 11.2 % | 27.1 % | 22 | 58 | 2.64x |
| 03 | 8,130 | 26.0 % | 62.0 % | 40 | 35 | **0.88x** |
| 10 | 8,700 | 13.2 % | 24.4 % | 7 | 16 | 2.29x |
| 301 | 30,001 | 8.0 % | 34.9 % | 23 | 92 | 4.00x |
| 301@1200-1800 | 9,972 | 9.5 % | 33.0 % | 8 | 37 | 4.62x |
| **total** | **78,953** | **11.5 %** | **34.1 %** | **100** | **238** | |

**Labeled rallies cover 11.5 percent of the examined footage against the 10.7
percent this file measured for broadcast footage on 2026-08-11**, independently
and before any of this. The labeling lands within a point of an external number,
so a production in unmarked footage is a real false positive rather than a rally
nobody wrote down. The segmenter claims 34.1 percent, three times reality. The
constant lives in `src/eval/phase4.py` as `RALLY_SHARE_OF_BROADCAST` with a test
pinning it. All of this reproduces from `python scripts/run_phase4.py --dry-run`.

**Precision is bounded at 0.420 by over production**, since 476 productions
against 200 labels cap it whatever the placement, and it reached 46.5 percent of
that ceiling.

**Replays are not the largest cause of false positives, and the spec predicted
they would be.** Spec section 16 expected them to be "the largest single cause",
reasoning from replays being 7.6 percent of annotated frames against 7.5 percent
for rallies. Measured, **12 of 383 false positives sit on a labeled replay
boundary, 3.1 percent**, and precision excluding them is **93/464 = 0.2004
[0.1665, 0.2392]** against 0.1954 as published, a move of 0.005 that stays well
inside the original interval. Frame share did not predict false positive share.

Only 20 replay spans were labeled, so 40 replay boundaries exist and at most 40
false positives could ever be attributed to them; 12 of 383 is a floor rather
than a complete accounting. **The second figure is not written to `eval_runs`**:
the spec asked for it in advance, but `claim_gates` seeds no threshold for it and
adding one now would be seeding a gate after the number exists. Raised for the
project owner, not taken.

### Two decisions taken in the schema, recorded rather than assumed

**The median offset rows are not proportions and do not claim to be.**
`ci_method = 'order_statistic'`, a distribution free interval from the binomial
order statistics; `numerator` null, because a median is not a count of successes;
`denominator` the matched pair count; `config.unit = 'frames'`. Writing
`'wilson'` beside a median would have been a lie in a column. `claim_gates` seeds
no threshold for this metric and **none was added**, because seeding a gate after
the number exists is what hard rule 3 forbids.

**`eligible_n` is null on every row, precision included.** Precision's
denominator does move with the model, which is the hazard the column exists for,
but there is no fixed count of candidate boundaries: a segmenter producing fewer
spans shrinks its own denominator. What is fixed is the footage, pinned by
`frame_set_id`, which is frozen and digested. Writing 78,953 there would compare
boundaries against frames through `denominator_within_eligible`. Each precision
row's config carries `denominator_is_model_chosen` instead.

### The open question this run raised and did not answer

The measurement cannot separate finding a rally from agreeing about its instant.
Three things could close that and none is available now: **re-centring the
tolerance** turns a seeded threshold into a dial; **restating the protocol**
needs relabeling against a frozen set; **a second seeded metric** carrying an
offset correction is legitimate but has to be seeded before anyone has seen what
it would give, which is no longer true of anything in this document. Raised for
the project owner rather than acted on.

---

## Not done, and why

**`requirements.txt` carries three lines that will not resolve from PyPI.**
`torch`, `torchvision` and `torchaudio` are pinned at `+cu124` local version
tags. The file says so and gives the `--index-url` command. `requirements-ci.txt`
has those three stripped, which is the only difference between the two.
