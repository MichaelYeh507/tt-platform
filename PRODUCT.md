# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Coaches and analysts first, players second, confirmed by the owner 2026-08-15
as "both, coach-led": the coach is the buyer and power user, and the
player-facing feel is a presentation goal rather than a product pivot. The
coach studies broadcast footage of matches, hunting for rally structure,
bounce placement and stroke patterns. A secondary audience is technical
reviewers reading the public repository, because success is defined as a
published portfolio piece.

## Product Purpose

Edgeball (repository `MichaelYeh507/edgeball`, renamed from tt-platform by
the owner 2026-08-16) analyses table tennis broadcast
footage: ball trajectories, 3D reconstruction, rally structure, bounce
placement, stroke classification, player comparison. Success, confirmed by
the owner 2026-08-15, is Phase 6 as specified: a public repository a stranger
clones and runs in five minutes, with a demo GIF and defensible measurements.
Reviewers' first five minutes outrank a returning user's fiftieth session.

## Positioning

The differentiator is not feature count. Every number on screen carries the
denominator it was computed over and a confidence interval, or arrives gated
with the count of labels standing between it and existing. Gating happens in
the database and the API rather than in a notebook. A neighbouring product
cannot truthfully copy this claim; the one examined (ProVision) renders
asserted ideal-angle scores and model-generated matchup numbers as
measurement.

## Operating Context

Footage is public broadcast video (WTT/ITTF), fetched by script and never
committed. Evaluation runs against frozen, digested frame sets with
thresholds seeded before results are seen. The labeling tool is a product
surface: ground truth is made in it, frozen, and measured against. All
compute happens on one RTX 4060 Windows laptop; long runs are launched
detached and plugged in.

## Capabilities and Constraints

Measured today (2026-08-15): rally boundary recall 0.465 [0.397, 0.534] on
93/200, precision 0.195 [0.162, 0.233] on 93/476, median boundary offset
+12.0 frames [8, 15] on n=93, ball detection rate 0.879 [0.861, 0.894] on
1305/1485. Gated with zero labels: bounce placement (needs 150), stroke side
(needs 200). One recorded exception ships unvalidated (in_flight_speed) in
its own amber visual state.

Hard constraints future work must preserve, from CLAUDE.md at the repository
root, which is the operating contract and outranks this file where they
overlap:

- No rate without a denominator and an interval, or the gated shape. There
  is no third way to render a number.
- Never invent a metric. Banned by name: shot quality scores, technique
  efficiency, player similarity, matchup recommendations, win probability,
  form ratings, any composite index.
- The median boundary offset is in frames and must never render as a
  percentage.
- Never commit corpus video, extracted frames, model weights, or .env.
  Authored product assets at 10MB or less per asset are allowed.
- The labeling UI never shows model predictions while a label set is open.
- No em dashes in prose.

Terminology: a claim is measured, gated, or no_interval. A boundary is one
event (a start or an end), not a rally. A marker on footage is the model's
output, not evidence the ball is there.

## Brand Commitments

The product is named Edgeball in the UI ("ball" set in the accent cyan) and,
since the owner's decision on 2026-08-16, in the repository name too. Type
is Geist Sans and Geist Mono; numbers always in mono with tabular figures.
One accent (cyan), spent on measurement and on nothing else. Amber is
reserved for the single unvalidated metric. Dark by default, light supported.

## Evidence on Hand

Real data throughout: 80,936 ball detections, 242 rallies, 242 trajectories,
167 bounces, 58 eval_runs rows, 10 named players and 4 real match titles
derived from source video titles as cited provenance. Measurements and their
caveats live in docs/PROJECT-STATE.md and docs/PHASE4-RESULTS.md. Design
inspiration, labeled 2026-08-15, in C:/dev/tt-platform-data/design-inspo/
(local, uncommittable). There are no testimonials, no customers and no
benchmarks beyond the measurements above; none may be fabricated.

## Product Principles

1. A number arrives with its denominator or does not arrive.
2. Honesty is rendered, not footnoted: gated and unvalidated states are
   designed as first class, and model output is drawn as model output.
3. The footage is the hero; chrome floats over it as glass.
4. Coach-first depth with player-grade approachability, in that order.
5. The repository is the product: a stranger's first five minutes are the
   fiftieth session.
