# Edgeball

*Rally structure and ball trajectories from table tennis broadcast footage, where every number the interface shows carries the denominator it was computed from.*

---

## Built on work that is not mine

The ball detector, the 3D uplift model, the annotations and the evaluation
protocol are all from **UpliftingTableTennis**: Kienzle, Ludwig, Lorenz, Satoh
and Lienhart, *Uplifting Table Tennis: A Robust, Real-Time Pipeline for 3D
Reconstruction*, WACV 2026 ([arXiv:2511.20250](https://arxiv.org/abs/2511.20250)).
Their weights are loaded through `torch.hub` and **nothing here was trained**.
The TrackNet lineage this builds on is [yastrebksv/TrackNet](https://github.com/yastrebksv/TrackNet).

What is mine is the layer on top: the measurement infrastructure, the labeling
tool, the rally segmenter, and the evaluation that says how well any of it works.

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
rendered as a small number, it is returned as `{gated: true, have: n, need: m}`.

The thresholds were written before any result existed, and the match tolerance
for the rally evaluation was fixed on 2026-08-13 while `eval_runs` was empty and
the evaluation harness did not exist. That ordering is the point: a threshold
chosen after seeing the result is a dial.

---

## Measured results

Machine **M1**: RTX 4060 Laptop GPU, 8188 MiB, Windows 11. Every figure below
was measured on it and carries its denominator.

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

### Rally boundary detection, the only fully original number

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
| Per triplet | p50 239.0 to 292.0 ms across five sources |

**On battery the same work runs at 0.701 s/frame**, a uniform 2.8x entirely in
the GPU, measured. Every throughput figure here is an on-AC figure.

### Tests

**840 passing, 0 failed, 0 skipped.** Written alongside the code that produces
numbers, not afterward.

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

**3D reconstruction heights are 5 to 72 cm out at annotated contacts on real
broadcast footage**, against 2.7 cm on synthetic input with exact ground truth.
This is the largest open question in the project and it has no measurement at
volume. Bounce placement therefore ships with no accuracy claim attached.

**One phase exit condition was missed and waived, by name.** Labeling throughput
came out at 138.2 boundaries/hr against the 150 the condition asks for. It was
recorded as missed rather than resolved by choosing a more favourable idle cut.

---

## What is built

| | |
|---|---|
| Ball detection | Upstream SegFormer++ through `torch.hub`, reproduced |
| Table calibration | Homography and camera pose, corrects a 6 to 8 cm bounce placement bias |
| 3D uplift | Upstream model, own windowing |
| Bounce detection | Two branch parabola fit, contact recovered to under 4 ms on synthetic input |
| Rally segmentation | Four vetoes, no learned score |
| Labeling tool | Frame accurate transport, protocol enforced in the write path, freeze proven immutable |
| Job queue | Postgres `FOR UPDATE SKIP LOCKED`, no Celery, no Redis |
| Evaluation harness | Wilson intervals, frozen digested frame sets, seeded gates |
| Analytics dashboard | **Not built.** Next phase |

---

## Running it

Requires Python 3.12, Node 20, a Postgres database, and an NVIDIA GPU for
anything that touches the model.

```bash
git clone https://github.com/MichaelYeh507/edgeball.git
cd edgeball/backend && python -m venv .venv
.venv/Scripts/activate      # .venv/bin/activate on Linux and macOS
pip install -r requirements.txt   # see the note on CUDA wheels below
```

Then copy `.env.example` to `.env`, fill in a Postgres connection string, apply
the numbered files in `migrations/` in order (`0001_init.sql` through
`0009_portrait_sources.sql`; `0000_local_auth_shim.sql` is for a plain local
Postgres only and must never reach Supabase), and run `python fetch.py` to
rebuild the corpus from source refs.

```bash
python -m pytest -q                        # 998 tests
python -m src.worker.runner                # the job worker
python scripts/run_phase4.py --dry-run     # the rally evaluation, writes nothing
```

`requirements.txt` pins `torch`, `torchvision` and `torchaudio` at `+cu124` local
version tags, which do not resolve from PyPI alone; the file gives the
`--index-url` to use. `requirements-ci.txt` has those three stripped and is what
the CI runner installs.

**No video, frames, model weights or credentials are committed**, by rule. The
corpus is rebuilt from source refs, timestamps and frame ranges by `fetch.py`.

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
LOCKED`. Next.js 16 App Router, TypeScript, Tailwind v4, Recharts, and three.js
for the trajectory viewer. pytest, and vitest for the frontend.
