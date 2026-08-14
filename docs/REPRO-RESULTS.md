# Reproduction Results

SegFormer++ B0 ball detection on the TTHQ test split, and a breakdown of where
the per triplet wall clock goes. Measured 2026-08-10 on machine **M1**
(`RTX 4060 Laptop GPU, 8188 MiB, Windows 11`, full spec in `PHASE0-RESULTS.md`).

Phase 1 was not started. No Supabase, no database, no API, no frontend.

> **Historical.** This records one phase as it was built and is not a status
> document. Phases 0 through 4 are closed as of 2026-08-14. For current state
> read [`PROJECT-STATE.md`](PROJECT-STATE.md), which supersedes this file
> wherever the two disagree.

Section 3 was added later, after the profile in section 2 was acted on. Sections
1 and 2 are the original measurements and are unchanged.

**Detector and dataset are not ours.** The weights, the architecture, the
annotations and the evaluation protocol are all from UpliftingTableTennis
(Kienzle, Ludwig, Lorenz, Satoh, Lienhart, WACV 2026, arXiv:2511.20250). What is
measured here is whether their published number reproduces on different hardware
from a fresh fetch. Nothing was trained.

---

## Headline

**PCK reproduces.** All three published values fall inside the 95 percent
interval of the measured value on the same 743 frames.

**Preprocessing is 72 percent of wall clock, and 60 percent of that is float64
arithmetic.** `image / 255.0` on a uint8 array promotes to double precision, and
nothing casts back down until after the 9 channel concatenate.

**Fixing both costs gives 1.71x with the output unchanged.** 1345 seconds per
minute of 50 fps footage down to 788. PCK is identical at every tolerance to the
same numerator, and the cache fix is bit for bit identical to upstream once the
GPU's kernels are pinned. Section 3.

---

## 1. Ball detection, measured against published

### Configuration

Every field here was read from the upstream repo or the checkpoint, not chosen.

| Field | Value | Source |
|---|---|---|
| Model | `segformerpp_b0` | `torch.hub.load(repo, 'ball_detection', model_name='segformerpp_b0')` |
| Input resolution | 1920 x 1088 | checkpoint `additional_info.image_resolution` |
| Evaluation resolution | 1920 x 1080 | `helper_balldetection.py` line 12 |
| Input frames | 3 | checkpoint `additional_info.in_frames` |
| Split | test | `dataset.py` class `TTHQ`, `mode='test'` |
| `use_invisible` | False | `inference_balldetection.py` line 81 |
| Visibility threshold | 0.1 | `helper_tabledetection.py` line 15 |
| Precision | fp32 | default |
| Batch size | 1 | `BallDetector.predict` is fixed at 1 |
| Metric | PCK at fixed pixel tolerance | upstream `calculate_pck_fixed_tolerance`, imported not reimplemented |
| torch | 2.6.0+cu124 | M1 |

Split composition, reconstructed by `backend/scripts/tthq_split.py`: 743 frames,
461 from video 01, 85 from video 03, 197 from video 10. Zero overlap with val.

### The table

Measured column is `segformerpp_b0` on M1. Published column is Table 1 of the
paper, "Comparison of different architectures for ball detection and results on
the TTHQ test set", which reports the metric as ACC@XXpx and defines it as the
percentage of detections within a radius of XX pixels of the ground truth. That
is the same quantity the repo's `calculate_pck_fixed_tolerance` computes.

| Tolerance | Measured | n | 95% CI (Wilson) | Published | Gap |
|---|---|---|---|---|---|
| 2 px | **74.83 %** | 556 / 743 | [71.59, 77.82] | 75.0 % | -0.17 pts |
| 5 px | **86.81 %** | 645 / 743 | [84.19, 89.06] | 85.9 % | +0.91 pts |
| 10 px | **90.85 %** | 675 / 743 | [88.56, 92.72] | 90.3 % | +0.55 pts |
| 20 px | **94.21 %** | 700 / 743 | [92.30, 95.68] | not published | n/a |

**All three published values fall inside the measured interval.** The paper
evaluated the same 743 frames, so the Wilson interval here describes uncertainty
from the finite test set rather than a difference in sample, and a published
value inside it means the two runs are consistent. The largest gap is 0.91
points at 5 px, against an interval half width of 2.4 points.

PCK at 20 px is reported because `inference_balldetection.py` computes it. The
paper does not publish it, so that row has no comparison and is not a
reproduction claim.

### The denominator, stated exactly

Upstream PCK divides by the number of predictions the model itself flagged
visible, not by the size of the test set. Those two counts can differ, and a rate
whose denominator moves with the model is a weaker claim than a rate over a fixed
set. On this split they do not differ:

| Count | Value |
|---|---|
| Frames in the test split | 743 |
| Predictions flagged visible | 743 |
| Frames excluded from the denominator | 0 |

The visibility flag is set when the peak heatmap activation is at least 0.1. It
rejected nothing here, so the denominator is the whole test set. That is a
property of this model on this split, not a guarantee.

**Correction, 2026-08-12. The sentence above describes an intention and not the
code, and the flag rejects nothing on any split.**
`tabledetection/helper_tabledetection.py::extract_position_torch_gaussian` sets
the flag to `KEYPOINT_INVISIBLE` when the peak activation is below its 0.1
threshold and then, at the end of the same loop body, overwrites the field with
`KEYPOINT_VISIBLE` on every path. A heatmap that is entirely zero comes back
flagged visible; `tests/test_ball_detector.py` now pins that, so a fix upstream
surfaces as a failing test.

What this changes and what it does not. **The PCK values in this document stand
unaltered**, because the denominator was the whole 743 frame split either way
and upstream's own PCK function agreed with the counts computed here to 1e-9 at
every tolerance, which is asserted in `repro_balldetection.py`. What it changes
is what the row "predictions flagged visible: 743" means: it is a count of the
split, not a filter that happened to pass everything, and "it rejected nothing
here" is true of every possible input rather than of this one. Item 2 under
*Items to raise* below is affected in the same way and its remedy,
`eval_runs.eligible_n`, is unaffected.

Recorded rather than edited away, and the reason it was found is worth keeping:
rally segmentation needed a per frame confidence, went looking for one in
`detections.visible`, and found a column that is true for every row of broadcast
footage including crowd shots. See `docs/PROJECT-STATE.md` and migration
`0005_detection_confidence_comments.sql`.

### Error distribution

| Measurement | Value |
|---|---|
| Median error | 1.12 px |
| Mean error | 31.81 px |
| Frames beyond 20 px | 43 of 743 |

Median 1.12 px against mean 31.81 px is the shape of the result: most detections
are sub pixel accurate and a small tail is grossly wrong. The 43 frames past 20
px are not near misses, they are the detector locking onto something else. A
failure mode worth a look in Phase 2, since a trajectory fit is far more
sensitive to a 200 px outlier than to a 3 px wobble.

### Is the footage the same footage

The annotations were made on a re-encoded cut of a YouTube download. If what was
fetched here were offset by even one frame, PCK would collapse for a reason that
has nothing to do with the model, so alignment was checked rather than assumed:
each prediction was compared against the annotation of its own frame and of its
neighbours.

| Video | offset -2 | offset -1 | **offset 0** | offset +1 | offset +2 |
|---|---|---|---|---|---|
| 01, median px | 37.91 | 19.16 | **1.29** | 18.89 | 37.07 |
| 01, within 5 px | 0.2 % | 1.1 % | **84.2 %** | 1.3 % | 0.0 % |
| 03, median px | 46.88 | 24.64 | **0.81** | 16.89 | 35.75 |
| 03, within 5 px | 2.4 % | 17.6 % | **89.4 %** | 13.1 % | 3.7 % |
| 10, median px | 28.28 | 14.67 | **0.88** | 14.71 | 27.75 |
| 10, within 5 px | 0.0 % | 1.2 % | **91.9 %** | 1.8 % | 0.0 % |

Offset zero wins by more than an order of magnitude on median error in all three
videos, and the neighbouring offsets are symmetric about it. The footage is frame
aligned with the annotations.

### One thing the upstream interface gets wrong

`BallDetector.predict` documents its input as BGR. The evaluation path does not
feed it BGR: `balldetection/dataset.py` line 381 converts BGR to RGB before the
transform, and the transform then normalises with ImageNet statistics in RGB
order. RGB is therefore the channel order the weights were trained and evaluated
in, and it is what this harness feeds.

The choice was made from the code before either number existed. Both were run so
the size of the discrepancy is measured rather than argued:

| Tolerance | RGB, the eval path | BGR, as the docstring says | Cost of following the docstring |
|---|---|---|---|
| 2 px | 74.83 % | 71.74 % | -3.09 pts |
| 5 px | 86.81 % | 81.56 % | -5.25 pts |
| 10 px | 90.85 % | 84.93 % | -5.92 pts |
| 20 px | 94.21 % | 88.43 % | -5.78 pts |

Following the documented interface costs about 5 points and reproduces nothing.
This matters beyond this run: it is the interface Phase 2 would call.

### Cost of the run

| Measurement | Value | Machine |
|---|---|---|
| Wall clock, 743 frames | 350.1 s | M1 |
| GPU peak allocated | 1402 MiB | M1 |
| Footage fetched | 185 MiB across 3 of 20 entries | M1 |

Only the opening 165 s of video 01, 40 s of 03 and 135 s of 10 were downloaded,
because the highest frame index the split needs in each is known before anything
is fetched. Nothing was committed.

---

## 2. Where the 374 ms goes

Phase 0.5 measured 492.1 ms per triplet end to end, of which 373.8 ms sat outside
the GPU forward, and found that fp16 and batching both failed because the
pipeline is CPU bound. This is the breakdown of that time, measured on 108
steady state triplets of `video_list.txt` entry 01 at 1920x1080, first 10
triplets discarded as warmup. The stages mirror `BallDetector.predict` operation
by operation.

| Stage | ms per triplet | Calls per triplet | Share of preprocess |
|---|---|---|---|
| `cv2.resize` to 1920x1088 | 5.8 | 3 | 2 % |
| `image / 255.0`, uint8 to **float64** | 48.5 | 3 | 14 % |
| `(image - mean) / std`, float64 | **151.8** | 3 | **45 %** |
| `np.concatenate` to 9 channels | 69.0 | 1 | 21 % |
| `einops.rearrange` hwc to chw | 0.0 | 1 | 0 % |
| `astype(np.float32)` | 26.9 | 1 | 8 % |
| `torch.tensor` from numpy | 5.5 | 1 | 2 % |
| host to device copy | 12.4 | 1 | 4 % |
| **preprocess total** | **334.9** | | 100 % |
| GPU forward | 123.1 | 1 | |
| subpixel gaussian fit, scipy L-BFGS-B on CPU | 7.4 | 1 | |
| heatmap device to host | 0.2 | 1 | |
| **sum** | **465.6** | | |

Preprocess share: **72 percent**.

Two remainders, both stated rather than absorbed. The individual stages sum to
319.9 ms against a measured preprocess total of 334.9 ms, so about 15 ms is
allocation and temporaries between the timed calls. And 465.6 ms accounted for
here sits about 26 ms under the 492.1 ms `predict` costs end to end, which is
interpreter overhead inside `predict` plus run to run variation. Neither is
attributed to a stage, because neither was measured as one.

Decode is not in the table because the caller pays it, not `predict`. Measured
separately at **5.4 ms per frame** including the BGR to RGB conversion. Streaming
a video advances by one new frame per triplet, so decode adds about 5.4 ms per
triplet, roughly 1 percent.

### The finding

**Four fifths of the preprocessing cost is double precision arithmetic and
memory traffic on data that ends up as float32 anyway.**

`NormalizeImage` divides a uint8 array by the Python float `255.0`. NumPy
promotes that to float64, so a single 1920x1088x3 frame becomes a 50 MiB double
precision array, and `(image - mean) / std` then makes two more passes over it.
Three frames per triplet gives 150 MiB of float64 to concatenate, and only after
that does `astype(np.float32)` throw half of it away.

The two float64 elementwise stages plus the concatenate are 269.3 of the 334.9
ms, which is 80 percent of preprocessing and 58 percent of the whole triplet.
Neither `cv2.resize` at 5.8 ms nor the host to device copy at 12.4 ms is
anywhere near the bottleneck, which is worth saying because both are the usual
suspects.

This also explains Phase 0.5 cleanly. fp16 touches the GPU forward, which is 26
percent of the time. Batching adds allocator pressure to a model that already
uses 1402 MiB for one sample. Neither optimisation was aimed at the 72 percent.

### The triple preprocessing hypothesis: confirmed

Confirmed by inspection first. `BallDetector.predict` (`interface.py` lines 102
to 111) applies `self.transform` to all three of `prev`, `current` and `next` on
every call, and holds no state between calls. Sliding triplets over a video make
triplet t equal (t-1, t, t+1) and triplet t+1 equal (t, t+1, t+2), so each frame
is resized and normalised in three separate triplets.

Measured over the 120 frame window:

| Measurement | Value |
|---|---|
| Frames | 120 |
| Triplets | 118 |
| Per frame preprocess calls as it runs today | 354 |
| Per frame preprocess calls a cache would need | 120 |
| Redundancy factor | **2.95x** |
| Per frame preprocess cost, measured | 68.7 ms |
| Removable work over this window | 16,071 ms |
| **Removable work per triplet** | **136.2 ms** |

136.2 ms of the 334.9 ms preprocessing is redundant, which is 41 percent of
preprocessing and 29 percent of the whole triplet. That is the ceiling a cache
alone reaches, and it is independent of the float64 finding: the concatenate,
the cast, the copy and the forward all still happen once per triplet.

Nothing was implemented. The two findings are reported so the decision about what
to build is made against measurements.

### One number that reframes the throughput question

The paper reports 26 FPS for this model on a single V100 at batch size 8. M1
measures 2.03 frames per second through `predict` at batch size 1. Those are not
the same measurement: the published figure is a GPU forward rate on a datacentre
card with 8 samples in flight, and this one is an end to end rate on a laptop
card through an interface that is fixed at batch size 1 and spends 72 percent of
its time in numpy. The gap is mostly not the hardware.

---

## 3. Acting on the profile: 1.71x, output unchanged

Both costs the profile identified were implemented and measured, separately and
together. They live in `backend/src/engines/ball_detector.py`. **The upstream
package is not modified**, so a fresh clone of KieDani/UpliftingTableTennis still
behaves exactly as published.

| Fix | What changed |
|---|---|
| **float32** | `NormalizeImage` divides a uint8 array by the Python float `255.0`, which numpy promotes to float64. The same three operations run in single precision instead, in place. |
| **cache** | `predict` transforms all three frames on every call and keeps no state. Preprocessed frames are reused across overlapping triplets, through an LRU bounded at 4 entries, about 100 MiB. A video is never held in memory. |

### Throughput

Continuous sliding pass over 400 frames of `video_list.txt` entry 01 at
1920x1080 and 50 fps, 398 triplets, first 50 discarded as warmup, 348 in steady
state. Timing covers the predict call only, so decode is not folded in. Same
protocol as Phase 0.5.

| Config | ms per triplet | frames/s | s per min of 50 fps | Speedup | GPU peak |
|---|---|---|---|---|---|
| upstream (baseline) | 448.5 | 2.230 | 1345 s (22.4 min) | 1.00x | 1425 MiB |
| float32 alone | 342.9 | 2.917 | 1029 s (17.2 min) | **1.31x** | 1424 MiB |
| cache alone | 310.5 | 3.221 | 931 s (15.5 min) | **1.44x** | 1424 MiB |
| **both** | **262.7** | **3.806** | **788 s (13.1 min)** | **1.71x** | 1424 MiB |

A 10 minute cut at 50 fps drops from 3.74 hours to 2.19 hours on M1.

The two fixes are not additive, and should not be. The cache saves 138.0 ms on
top of float64 but only 80.2 ms on top of float32, because what it removes is
per frame preprocessing and float32 already made that cheaper.

Measured against what the profile predicted: the cache was predicted to remove
136.2 ms per triplet and removed 138.0 ms. The float32 change was the looser
prediction and underdelivered, removing 105.6 ms where the float64 stages alone
accounted for 200.3 ms; halving the width of a memory bound operation does not
halve its cost.

Baseline here is 448.5 ms against the 492.1 ms Phase 0.5 measured. Different
clip position, and this harness synchronises around the call and excludes decode.
The comparison inside this table is like for like; the comparison to Phase 0.5 is
not, and the speedup column is the number that carries over.

### Output equivalence, on the full 743 frame split

**PCK is identical for every configuration, at every tolerance, to the same
numerator.**

| Tolerance | upstream | float32 | cache | both | REPRO baseline |
|---|---|---|---|---|---|
| 2 px | 556 / 743 | 556 / 743 | 556 / 743 | 556 / 743 | 74.83 % |
| 5 px | 645 / 743 | 645 / 743 | 645 / 743 | 645 / 743 | 86.81 % |
| 10 px | 675 / 743 | 675 / 743 | 675 / 743 | 675 / 743 | 90.85 % |
| 20 px | 700 / 743 | 700 / 743 | 700 / 743 | 700 / 743 | 94.21 % |

Not just the same percentages: the same frames were counted correct. Zero
visibility flips in any configuration.

### Bit for bit, and the floor that makes that question answerable

Comparing coordinates exposed something that had to be measured before the
equivalence claim meant anything. **This GPU does not reproduce itself.** Running
upstream twice on identical input, changing nothing, gives predictions that
differ. So "did our change alter the output" cannot be answered against zero
until the kernels are pinned.

Under default kernels, on the 743 frame split, against upstream as reference:

| Config | Max coordinate delta | Frames moved over 1e-4 px | Over 1 px | Visibility flips |
|---|---|---|---|---|
| cache | 1.209e-03 px | 365 | 0 | 0 |
| float32 | 1.430e-03 px | 569 | 0 | 0 |
| both | 1.684e-03 px | 564 | 0 | 0 |

The `cache` row is the control. It performs no arithmetic differently, only less
often, so its 1.2e-03 px is entirely run to run variation and sets the floor.
float32 sits at the same order of magnitude.

Repeating with `torch.use_deterministic_algorithms`, cuDNN benchmarking off and
`CUBLAS_WORKSPACE_CONFIG=:4096:8`, on a 325 frame subset:

| Config | Max coordinate delta | Bit identical | Frames moved | Visibility flips |
|---|---|---|---|---|
| upstream, run twice | 0.000e+00 px | **yes** | 0 | 0 |
| **cache** | **0.000e+00 px** | **yes** | 0 | 0 |
| float32 | 1.064e-03 px | no | 238 of 325 | 0 |
| both | 1.064e-03 px | no | 238 of 325 | 0 |

Three things follow.

1. **The cache fix provably does not change the output.** Bit for bit identical
   to upstream once the GPU is pinned, which is the strongest form of the claim.
2. **float32 shifts coordinates by at most 1.1e-03 px**, on a ball roughly 20 px
   across, with no frame moving as much as a thousandth of a pixel and no
   visibility flag changing. It cannot be bit identical by construction: upstream
   computes in double precision and rounds once, this rounds at every step.
3. **`both` has exactly the same delta as `float32`**, 1.064e-03 px on the same
   238 frames. The cache contributes nothing on top, which is the same
   conclusion as row 2 arrived at independently.

The 325 frame run is a subset for the bitwise proof and is not the published
protocol. Its PCK is not comparable to the 743 frame table above and is not
quoted as a result.

Unit level, without a GPU: `tests/test_ball_detector.py` asserts our float64 path
is bit identical to upstream's own `get_transform('test')` on synthetic frames,
and that the float32 path is not merely a cast of it, which would silently undo
the saving while leaving every other test green.

### What was not done

Fusing the normalise into a single pass, `x * (1 / (255 * std)) - mean / std`,
would cut another pass over the data. Not implemented at the time, on the
grounds that it changes the operation order and therefore the rounding, and that
the brief was to normalise in float32 rather than to rewrite the arithmetic.
Recorded then as unexplored, not rejected.

**Closed as declined on 2026-08-11.** Two corrections to the paragraph above.

**Rounding risk was the wrong objection, and the table in this section is what
disproves it.** Changed rounding is not a reason on its own, because the float32
change already altered rounding and shipped: 1.064e-03 px maximum coordinate
delta, zero visibility flips, and PCK numerators identical to upstream at all
four tolerances. The bar this project actually applies is not "does the
arithmetic change" but "does the measurement change, and can that be shown". A
fused pass would have to clear that bar again, which is work, but it is not a
reason to expect failure.

**The real reason is priority, and it turns on a number that now exists.** Phase
2 processes clips, not full matches. At clip scale the 1.71x already measured is
sufficient, so the remaining pass costs nothing anyone is waiting on. Spending
the equivalence argument a second time to save time no one needs is the wrong
trade while the schema is the critical path.

Declined rather than deferred, because the conditions are unlikely to return: it
reopens only if Phase 2 volume changes from clips to full matches. In that case
a fused normalise is the wrong lever anyway, since a workload that large is
answered by batching and GPU utilisation rather than by removing one pass over
an array.

---

## Items to raise

1. **`BallDetector.predict` documents BGR and the evaluation path uses RGB.**
   Costs about 5 points of PCK. Upstream issue, and a trap for any Phase 2 code
   that calls the documented interface. Our engine takes RGB and says so.

2. **The upstream PCK denominator is model dependent.** It divides by predictions
   the model flagged visible. It happens to equal 743 here. Addressed:
   `eval_runs.eligible_n` now records the fixed set size separately, with a check
   constraint refusing any `pck%` row that omits it, and §11 of the spec states
   that PCK is not comparable across variants without both counts.

3. **43 of 743 frames miss by more than 20 px, and 34 of those by more than 100
   px.** Investigated in `FAILURE-MODES.md`. The detector fires on small bright
   round distractors, failures recur at the same few screen locations, and
   temporal lock-on is refuted.

4. **This GPU is not deterministic by default.** Any future claim that a change
   preserved model output has to be made under pinned kernels or against the
   measured floor, otherwise it is comparing against noise. The harness carries a
   `--deterministic` flag for this.

5. **`videos.in_tthq_split` cannot express the real split.** Resolved in Phase 1.
   The column stays as a contamination guard at video grain, with `test` renamed
   to `holdout` because no video holds only test frames, and frame level
   membership moved to `frame_sets` and `frame_set_members`: one row per frame,
   frozen, with a sha256 digest over the membership so drift is detectable rather
   than merely forbidden. `eval_runs.frame_set_id` is now `not null`, so every
   number names the exact frames it was computed over. Decision, measurement and
   tradeoff in `PHASE1-RESULTS.md` Task 0.

6. **Upstream's own answer to the outlier problem costs a second forward pass.**
   `filter_trajectory_ball` runs two detectors and drops frames where they
   disagree by more than 20 px. That would spend most of the 1.71x gained here.
   Worth measuring in Phase 2 before adopting.
