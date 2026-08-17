# Edgeball

*Rally structure and ball trajectories from table tennis broadcast footage, where every number the interface shows carries the denominator it was computed from.*

<p align="center">
  <img src="docs/demo.gif" width="800" alt="A rally from Fan Zhendong vs Wang Chuqin with the detector's ball marker and both players' pose skeletons drawn on the footage, frame by frame">
</p>

*Rally #34 of Fan Zhendong vs Wang Chuqin, stepped frame by frame: the teal
marker is the detector's own output, the skeletons are the pose model's, and
the readouts underneath say exactly what was detected in the window.*

<p align="center">
  <img src="docs/evidence.jpg" width="800" alt="The evidence page: measured metrics with denominators and confidence intervals beside gated metrics showing label counts">
</p>

*The evidence page. Every measured number carries its denominator, interval and
method; a metric with no labels behind it renders as gated with the count that
would unlock it, not as a hopeful estimate.*

<p align="center">
  <img src="docs/home.jpg" width="800" alt="The Edgeball homepage: a dark arena hero with the wordmark and entry points to matches and evidence">
</p>

---

## What it is

Edgeball turns raw table tennis broadcast footage into coach facing analysis:
where the rallies are, where the ball went, where it bounced, and how sure any
of that is. It runs entirely on one machine with a GPU, a Postgres database,
and a browser. The detection and 3D models are borrowed and cited, not trained
here ([acknowledgements below](#acknowledgements)); the layer on top, the
segmentation, the labeling tool, the measurement infrastructure and the
analytics surfaces, is what this project is.

**What you can do with it:**

- **Watch a match with the detector's own output drawn on the footage**: a
  ball marker and player skeletons, frame accurate, with an honest readout of
  what was detected in the window and what was not. The overlay stops drawing
  between points rather than guessing.
- **See a match's structure at a glance**: rally count and durations, a bounce
  map in table coordinates with off table contacts excluded rather than
  clamped, and 3D trajectories for every produced rally, drawn with their
  errors visible rather than smoothed away.
- **Browse players and compare them**, with names and portraits derived from
  the broadcasts' own titles and cited sources, never inferred by a model.
- **Read every number's evidence** on a dedicated page: the value, the
  denominator it was computed over, the confidence interval, and the method.
  A metric with no ground truth behind it renders as gated with a label count,
  not as a hopeful estimate.
- **Label footage in a built in tool** with frame accurate transport, a write
  path that enforces the protocol, and provably immutable frozen label sets.
- **Run the whole pipeline yourself**: fetch the corpus from source refs,
  queue detection, segmentation, uplift, bounce and pose jobs through a
  Postgres backed worker, and reproduce the published evaluation with one
  script.

---

## The one thing this does differently

Most analysis demos show a number. This one cannot show a number that has no
denominator, because the database refuses to store one.

```sql
create table eval_runs (
  frame_set_id  uuid not null references frame_sets(id),  -- which frames, exactly
  metric        text not null,
  numerator     int,
  denominator   int not null,        -- the divisor that produced point_est
  eligible_n    int,                 -- the set size before the model got a say
  point_est     numeric,
  ci_low        numeric,
  ci_high       numeric,
  ci_method     text not null default 'wilson',
  ...
);
```

`frame_set_id` must point at a **frozen, digested** set of frames or a trigger
rejects the row. A second trigger rejects any frame set containing footage the
detector was trained on. A rate below its seeded `claim_gates` threshold is not
rendered as a small number, it is returned as `{gated: true, have: n, need: m}`,
and the frontend renders that as a first class state. There is no third way to
return a rate, and a property test enforces it.

The thresholds were written before any result existed, and the match tolerance
for the rally evaluation was fixed on 2026-08-13 while `eval_runs` was empty and
the evaluation harness did not exist. That ordering is the point: a threshold
chosen after seeing the result is a dial.

---

## Measured results

Machine **M1**: RTX 4060 Laptop GPU, 8188 MiB, Windows 11. Every figure below
was measured on it and carries its denominator. `eval_runs` holds 66 rows;
everything quotable is in `docs/`.

### Reproduction fidelity

Does the published detector reproduce here, on different hardware, from a fresh
fetch? SegFormer++ B0 on the recovered TTHQ test split, 743 frames.

| Tolerance | Measured PCK | Numerator | 95% Wilson | Published | Gap |
|---|---|---|---|---|---|
| 2 px | **74.83 %** | 556 / 743 | 71.59 to 77.82 | 75.0 % | -0.17 pts |
| 5 px | **86.81 %** | 645 / 743 | 84.19 to 89.06 | 85.9 % | +0.91 pts |
| 10 px | **90.85 %** | 675 / 743 | 88.56 to 92.72 | 90.3 % | +0.55 pts |

**All three published values fall inside the measured interval.** The split was
reconstructed rather than estimated, and upstream's own PCK function was imported
rather than reimplemented.

### Ball detection rate on held out footage

How often is the shipped detector's marker actually on the ball, measured
against TTHQ's own per frame annotations on three holdout videos.

| Metric | Value | 95% Wilson | n | Tolerance |
|---|---|---|---|---|
| ball_detection_rate | **0.879** | 0.861 to 0.894 | 1305 / 1485 | 5 px, about one ball diameter |

One caveat travels with this number: the 5 px tolerance was fixed **after** a
ladder of candidate tolerances had been computed, which is the wrong order, and
the row records that in its config along with every other tolerance. 5 px is
not the flattering choice; 20 px scores 6.5 points higher.

Two candidate detectors were then measured under the identical protocol over
the same 1,485 frames: `segformerpp_b2` at 88.35 % [86.62, 89.88] and `wasb`
at 86.60 % [84.77, 88.24] against the shipped b0's 87.88 % [86.12, 89.44].
The intervals overlap, so nothing separates at 5 px and **no swap was earned**.

### Rally boundary detection, the only number with ground truth this project labeled itself

200 rally boundaries hand labeled across 5 sources and 4 distinct matches, frozen
before the evaluation ran. A boundary is one event, a start or an end, so 200
boundaries is about 100 rallies.

| Metric | Value | 95% interval | n | Method |
|---|---|---|---|---|
| Recall | **0.465** | 0.397 to 0.534 | 93 / 200 | Wilson |
| Precision | **0.195** | 0.162 to 0.233 | 93 / 476 | Wilson |
| Median boundary offset | **+12 frames** | 8 to 15 | 93 | order statistic |

A produced boundary matches a labeled one when it is the same kind, within
0.6 seconds, assigned one to one nearest first. The frame set is 78,953 frames
of footage a human actually watched, frozen and digested.

**These are not good numbers, and the section below says why in detail.** They
are here because a project whose whole claim is that its numbers are trustworthy
does not get to publish only the flattering ones.

### Deployment cost

| | |
|---|---|
| Detection throughput | 0.267 s/frame on AC power, reproduced four times |
| Pipeline at volume | 78,943 detections over 78,948 frames in **5.89 GPU hours** |
| Output | 242 rallies, 242 trajectories, 167 bounces |
| Pose pass | 242 of 242 rally spans, 133,992 pose rows, about 1.15 GPU hours |
| Per triplet | p50 239.0 to 292.0 ms across five sources |

**On battery the same work runs at 0.701 s/frame**, a uniform 2.8x entirely in
the GPU, measured. Every throughput figure here is an on-AC figure.

### Tests

**998 backend and 157 frontend, 0 failed, 0 skipped**, written alongside the
code that produces numbers, not afterward.

```
$ python -m pytest -q          # backend, 2026-08-16
998 passed, 2 warnings in 252.24s (0:04:12)

$ npm test                     # frontend, 2026-08-16
Test Files  8 passed (8)
     Tests  157 passed (157)
```

---

## Known limitations, stated plainly

**Rally boundary recall of 0.465 is a joint test and cannot be split into
parts.** The segmenter opens a rally a median 31 frames early and closes it 19
frames late, against a tolerance of 30, so a large share of boundaries fall
outside by definition rather than by failure. The measurement cannot separate
"did it find the rally" from "does it agree about which instant the rally
begins".

**Comparing three independent annotations of the same footage says who moved.**
On starts, these labels agree with the dataset authors' own annotation at a
median of 0.0 frames, and the segmenter is displaced from both by the same
amount, so the model is the outlier. On ends, the dataset authors and the
segmenter agree with each other to within 2 frames and this project's protocol
is the one that differs, by a deliberate choice of "last contact" over "ball goes
dead".

**Precision is capped at 0.420 by over production**, before placement quality
enters at all: the segmenter produced 476 boundaries where 200 were labeled.
There is no shot change signal, so it cannot tell a replay or a crowd shot from
live play. Building one needs table keypoint detection, which is not built.

**The 383 false positives split exactly, and most of them are beyond any
redefinition.** 276 are surplus by count, having no labeled boundary to match
under any definition, and 107 are labeled boundaries the segmenter placed outside
the tolerance. So fixing the boundary definition perfectly is worth 2.15x and
lands at 0.420; **72 percent of the false positives cannot be recovered by it at
all.** Two thirds of them sit in footage a human watched and marked nothing in.

**That reading depends on the labeling being complete, so it was checked against
a number measured before any of it.** Labeled rallies cover 11.5 % of the
examined footage, against 10.7 % measured independently for broadcast footage
while the compute budget was being planned. The segmenter claims 34.1 %.

**Slow motion replays turned out not to be the cause, against a prediction made
in advance.** The spec expected replays to be the largest single source of false
positives, reasoning from their frame share. Measured, they are **12 of 383**,
3.1 percent, and excluding them moves precision from 0.195 to 0.200, inside its
own interval. Frame share did not predict false positive share.

**Almost none of the misses is a rally the segmenter failed to see.** Of the 107
labeled boundaries that matched nothing, zero had no nearby production of the
same kind, and 36 of one source's 40 labeled rallies lie wholly inside a produced
span. The failure is placement and merging, not detection.

**The segmenter's start displacement roughly doubles off its development set**,
17.5 frames on the clips its thresholds were chosen on and about 31 past them.
Labeling inside those clips is refused in the write path for exactly this reason.

**The 3D reconstruction is physically impossible at volume, and the cause is
measured.** 11.0 percent of consecutive reconstructed steps exceed the fastest
recorded smash, and pairing each impossible 3D step with the 2D pixel step
underneath it shows nine in ten sit on a detector jump. That is consistent with
the detector's measured tail: 5.59 percent of frames land beyond 20 px, and a
lone bad frame makes two impossible steps. The trajectory viewer draws the
strays rather than hiding them, and nothing smooths, clamps or filters the
measurement to make it look plausible.

**3D reconstruction heights are 5 to 72 cm out at annotated contacts on real
broadcast footage**, against 2.7 cm on synthetic input with exact ground truth.
This is the largest open question in the project and it has no measurement at
volume. Bounce placement therefore ships with no accuracy claim attached, and
its gate reads 0 of 150 labels.

**One phase exit condition was missed and waived, by name.** Labeling throughput
came out at 138.2 boundaries/hr against the 150 the condition asks for. It was
recorded as missed rather than resolved by choosing a more favourable idle cut.

**The dashboard sits behind a sign in.** Row level security scopes footage and
everything derived from it to the account that created it, and the evidence
tables grant no anonymous read, so an anonymous visitor would see a project with
no measurements rather than an error. The Phase 5 exit condition was restated to
a signed in stranger for exactly this reason, and that restatement is recorded.

---

## What is built

| | |
|---|---|
| Ball detection | Upstream SegFormer++ through `torch.hub`, reproduced, then measured on holdout footage |
| Table calibration | Homography and camera pose, corrects a 6 to 8 cm bounce placement bias |
| 3D uplift | Upstream model, own windowing |
| Bounce detection | Two branch parabola fit, contact recovered to under 4 ms on synthetic input |
| Rally segmentation | Four vetoes, no learned score |
| Pose extraction | torchvision Keypoint R-CNN over every produced rally span, raw output stored, nothing derived |
| Labeling tool | Frame accurate transport, protocol enforced in the write path, freeze proven immutable |
| Job queue | Postgres `FOR UPDATE SKIP LOCKED`, no Celery, no Redis |
| Evaluation harness | Wilson intervals, frozen digested frame sets, seeded gates |
| Analytics dashboard | All ten spec surfaces: matches with the detector overlay on footage, evidence, per match analytics, players, compare, jobs, settings, labeling |

---

## Running it

Requires Python 3.12, Node 20, a Postgres database (Supabase or local), and an
NVIDIA GPU for anything that touches the model. The dashboard and the evidence
surfaces run without the GPU; only detection, uplift and pose jobs need it.

```bash
git clone https://github.com/MichaelYeh507/edgeball.git
cd edgeball/backend && python -m venv .venv
.venv/Scripts/activate      # .venv/bin/activate on Linux and macOS
pip install -r requirements.txt   # see the note on CUDA wheels below
```

Then copy `backend/.env.example` to `backend/.env`, fill in a Postgres
connection string, and apply the migrations **by name, in order**:
`0001_init.sql` through `0009_portrait_sources.sql`. Do not glob the directory:
`0000_local_auth_shim.sql` exists only so the same migrations apply to a bare
local Postgres, and it must never reach Supabase, where it would replace a real
identity function. `backend/tests/test_migrations.py` pins the exact list.

```bash
python fetch.py                            # rebuild the corpus from source refs
python -m pytest -q                        # 998 tests
python -m src.worker.runner                # the job worker
python scripts/run_phase4.py --dry-run     # the rally evaluation, writes nothing
```

The frontend:

```bash
cd ../frontend && npm install
cp .env.example .env.local                 # Supabase URL, anon key, API URL
npm run dev                                # dashboard on localhost:3000
npm test                                   # 157 tests
```

Four optional derivation scripts turn raw video rows into named matches and
players: `link_matches.py`, `derive_match_titles.py`, `link_players.py`,
`set_player_portraits.py`, run in that order after the corpus is fetched. Every
one is optional because every surface that reads their output degrades to a
designed empty state when the data is absent. Details in the setup guide.

`requirements.txt` pins `torch`, `torchvision` and `torchaudio` at `+cu124` local
version tags, which do not resolve from PyPI alone; the file gives the
`--index-url` to use. `requirements-ci.txt` has those three stripped and is what
the CI runner installs.

**No corpus video, frames, model weights or credentials are committed**, by
rule. The corpus is rebuilt from source refs, timestamps and frame ranges by
`fetch.py`. The demo GIF and screenshots above are captures of this project's
own UI, which the same rule explicitly permits as authored assets.

Full setup in [`docs/SETUP-GUIDE.md`](docs/SETUP-GUIDE.md).

---

## Documentation

| | |
|---|---|
| [`docs/PROJECT-STATE.md`](docs/PROJECT-STATE.md) | The single current-state document. What is measured, what is broken, what was decided |
| [`docs/TT-PLATFORM-SPEC.md`](docs/TT-PLATFORM-SPEC.md) | Intent |
| [`docs/PHASE4-RESULTS.md`](docs/PHASE4-RESULTS.md) | The rally boundary measurement in full, including two readings that were published and then withdrawn |
| [`docs/REPRO-RESULTS.md`](docs/REPRO-RESULTS.md) | The reproduction, and where the wall clock goes |
| [`docs/FAILURE-MODES.md`](docs/FAILURE-MODES.md) | Where the detector breaks, characterised rather than described |
| [`CLAUDE.md`](CLAUDE.md) | The operating contract, including the rules above stated as rules |

---

## Stack

FastAPI, Python 3.12, psycopg. Supabase Postgres with row level security on every
user owned table. A separate worker process claiming jobs with `FOR UPDATE SKIP
LOCKED`. Next.js 16 App Router, TypeScript, Tailwind v4, Radix primitives,
Recharts, framer-motion, and three.js via react-three-fiber for the trajectory
viewer. pytest, and vitest for the frontend.

---

## Acknowledgements

The ball detector, the 3D uplift model, the annotations and the evaluation
protocol are all from **UpliftingTableTennis**: Kienzle, Ludwig, Lorenz, Satoh
and Lienhart, *Uplifting Table Tennis: A Robust, Real-Time Pipeline for 3D
Reconstruction*, WACV 2026 ([arXiv:2511.20250](https://arxiv.org/abs/2511.20250)).
Their weights are loaded through `torch.hub` and **nothing here was trained**.
The TrackNet lineage this builds on is [yastrebksv/TrackNet](https://github.com/yastrebksv/TrackNet),
and the pose skeletons are torchvision's Keypoint R-CNN, also downloaded, not
trained.
