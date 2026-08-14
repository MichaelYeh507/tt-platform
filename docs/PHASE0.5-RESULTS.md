# Phase 0.5 Results

Two investigations and a cleanup pass, run 2026-08-10 on machine **M1**
(`RTX 4060 Laptop GPU, 8188 MiB, Windows 11`, full spec in
`PHASE0-RESULTS.md`). Phase 1 was not started.

> **Historical.** This records one phase as it was built and is not a status
> document. Phases 0 through 4 are closed as of 2026-08-14. For current state
> read [`PROJECT-STATE.md`](PROJECT-STATE.md), which supersedes this file
> wherever the two disagree.

---

## Task 1: is the TTHQ train/test split recoverable

**FOUND.** Split membership is fully recoverable and deterministic. It is not
published as a split file or a field in the annotations. It is encoded in the
dataset loader, which is the code that produced the paper's numbers.

### Where it is expressed

`balldetection/dataset.py`, class `TTHQ`, three separate mechanisms:

```python
val_test_vids = [1, 3, 10]          # line 311, video level holdout

if mode == 'train' and video in val_test_vids:      # line 325
    continue
elif mode in ['val', 'test'] and video not in val_test_vids:   # line 327
    continue

rnd = np.random.RandomState(0)      # line 355, fixed seed
rnd.shuffle(data)

if mode == 'val':                   # line 359
    data = data[:len(data) // 2]
elif mode == 'test':                # line 361
    data = data[len(data) // 2:]
```

Three facts follow, and the second one has schema consequences.

1. **Video level holdout.** Videos 01, 03 and 10 are held out. The other 16
   annotated videos are train.
2. **Val and test are the same three videos.** They are separated at frame
   level, by a seeded shuffle and a halving, not by video. A per video
   `train | test | none` field cannot express this. See the schema note below.
3. **It is reproducible exactly.** `RandomState(0)` is a fixed seed and the row
   order it shuffles is deterministic, so the same 743 frames come out every
   time.

### Which videos

| Split video | `video_list.txt` entry | Source |
|---|---|---|
| 1 | 01, `e6jIpGHI1Eo` | FAN Zhendong / WANG Chuqin vs BOLL Timo / FRANZISKA Patrick, ITTF Worlds 2021 |
| 3 | 03, `p8jOT2-k_Co` | Pistej/Kukulkova vs Coton/Lutz, WTT Feeder Havirov 2025 |
| 10 | 10, `heviBtSlwbE` | Chen Xingtong vs Annett Kaufmann, ITTF Worlds 2025 |

Confirmed by `_check_if_frame_exists` at line 442, which formats the video id
with `f'{video:02d}'`. That only works on an integer, which confirms the `video`
column is read as an int and that `1`, `3`, `10` mean entries `01`, `03`, `10`.

**All three held out videos are WTT or ITTF broadcasts.** Spec §3 cut WTT as an
evaluation corpus because WTT clips risk landing in TTHQ's train split. The
sharper risk is the opposite one: the held out split is entirely WTT and ITTF, so
arbitrary WTT footage risks overlapping the **test** split. Exact video ids are
now known, so the guard is enforceable either way.

### Test split size

The evaluation path sets `use_invisible=False`. Both
`inference/inference_balldetection.py` line 81 and `inference/calc_statistics.py`
line 18 do this, and the repo README line 135 states that these scripts are how
the paper's evaluations are run. Training uses the `use_invisible=True` default.
The flag changes the size, so both are given.

| Config | Held out pool | val | test | Used by |
|---|---|---|---|---|
| `use_invisible=False` | 1485 | 742 | **743** | evaluation, the published numbers |
| `use_invisible=True` | 1556 | 778 | 778 | training default |

Test split composition under the evaluation config, by source video:

| Video | Test frames |
|---|---|
| 01 | 461 |
| 03 | 85 |
| 10 | 197 |
| **total** | **743** |

Val and test overlap by 0 frames, verified by replicating the shuffle.

**This closes the spec open item "TTHQ test split size, read from the repo".
The answer is 743 frames for the published protocol.**

### The evaluation metric, for completeness

`inference_balldetection.py` reports **PCK at fixed pixel tolerances of 2, 5, 10
and 20 px**, computed at 1920x1080, with `mode='test'` and `in_frames=3`. Number
one is therefore fully constructible: same split, same metric, same resolution.

### How these numbers were derived

`ball_detection.csv` is built by `extract_tthq_data.py` from the annotation
archive plus the videos. The videos are not needed to count the split, because
the only video dependent filter is the frame existence check at line 331, and
`extract_tthq_data.py` extracts every ball frame together with its `frame - 1`
and `frame + 1` neighbours. That filter can therefore only drop frames at a video
boundary. Checked for all three held out videos and it drops none:

| Video | Declared length | First ball frame | Last ball frame | Boundary loss |
|---|---|---|---|---|
| 01 | 30000 | 148 | 7622 | none |
| 03 | 9000 | 80 | 692 | none |
| 10 | 15000 | 71 | 6043 | none |

Cross check that the archive is the same one the paper used: the archive holds
9,783 annotated ball rows, of which **9,092 are flagged visible**. 9,092 is the
figure quoted for TTHQ in spec §4. It is a visible-only count, and the remaining
691 rows are occluded.

### Schema consequence for Phase 1

`videos.in_tthq_split` is declared `check (in_tthq_split in ('train','test','none'))`,
one value per video. The real split does not fit that shape, because videos 01,
03 and 10 are **both** val and test at frame level.

This is raised, not fixed. Two readings, and it is your call:

- The column is a **contamination guard**, which is what its comment says. Then
  `train` versus held out is the distinction that matters, videos 01, 03 and 10
  are `test`, the other 16 are `train`, and the guard works as written.
- The column is meant to **reconstruct the paper's exact test set**. Then a per
  video field is not sufficient and frame level membership has to be stored.

The guard reading is enough for the contamination test. The reconstruction
reading is what number one needs. They are not the same requirement.

### Every location checked

| # | Location | Result |
|---|---|---|
| 1 | Annotation archive `tthq_annotation.zip`, downloaded and extracted, 41 entries | **No split field.** 19 video pairs of `_keypoints.csv` and `_events.csv`, plus an `old_10` pair. Columns are `frame`, ball centre, blur min and max, and 13 table keypoints. Grep for `split`, `train`, `test` across every file returns nothing |
| 2 | Repo eval and dataset code | **FOUND.** `balldetection/dataset.py` class `TTHQ` lines 311, 325, 327, 355, 359 to 362. Confirmed as the published path by `inference/inference_balldetection.py` and README line 135 |
| 3 | Paper experimental setup | Not needed. The split was recovered from the code that generated the numbers, which is stronger than a prose restatement. Not consulted further |
| 4 | TTST dataset | Different split, and deprecated here. `dataset.py` class `TableTennisBall` holds the TTST split as train `[1, 3, 4, 6]`, val `[2, 5]`, test `[2, 5]`, but the class raises `NotImplementedError` on construction and its docstring redirects to TTHQ. TTST is a separate CVPRW 2025 dataset and its split is not TTHQ's |
| 5 | Repo issues and README | No stated split protocol. Two open issues, neither about splits: #1 on the full pipeline tutorial, #2 reporting a possible label problem in video 06. Video 06 is in the **train** split, so that issue does not contaminate the test set. README documents dataset download and evaluation commands only |

No substitute split was constructed at any point.

---

## Task 2: steady state detection throughput

Clip is a fresh 16 second slice of `video_list.txt` entry 02 at 1920x1080 and
50 fps, fetched with the documented yt-dlp and ffmpeg commands. 600 frames were
decoded, giving 598 triplets, which is 12.0 s of footage. All numbers on M1.

### The short answer: warmup was not the explanation

`PHASE0-RESULTS.md` reported 2.06 triplets/s over 33 triplets and flagged it as
untrustworthy because CUDA warmup might dominate. It does not.

| Regime | Triplets | Mean per triplet | Throughput |
|---|---|---|---|
| Cold start, first 50 triplets | 50 | 534.8 ms | 1.870 triplets/s |
| **Steady state** | **548** | **492.1 ms** (median 488.9) | **2.032 triplets/s** |

Warmup costs about 43 ms per triplet and is gone within the first chunk. Steady
state at 548 triplets is 2.032 triplets/s against 2.06 measured over 33. The
original number was already right.

One triplet produces one ball position for its centre frame, so triplets per
second equals frames of footage per second.

| Measurement | Value | Machine |
|---|---|---|
| Steady state throughput | 2.032 frames/s | M1 |
| **Seconds per minute of 50 fps footage** | **1476 s, which is 24.6 min** | M1 |
| GPU peak allocated, steady state | 1402 MiB | M1 |
| GPU peak reserved, steady state | 1920 MiB | M1 |

### Optimization 1: fp16 autocast

Applied by wrapping `torch.autocast('cuda', dtype=torch.float16)` around the same
`predict` call, so the documented interface is unchanged.

| Measurement | fp32 | fp16 autocast |
|---|---|---|
| Mean per triplet | 492.1 ms | 495.7 ms |
| Median per triplet | 488.9 ms | 482.0 ms |
| Throughput | 2.032 triplets/s | 2.017 triplets/s |
| Seconds per min of 50 fps | 1476 s | 1487 s |
| GPU peak allocated | 1402 MiB | 1471 MiB |

**No material change.** The 0.7 percent difference is within run to run noise and
sits in the wrong direction. The next measurement explains why.

### Where the time actually goes

| Stage | Time per triplet | Share |
|---|---|---|
| Preprocess plus host to device copy | 373.8 ms | 78 % |
| GPU forward | 106.7 ms | 22 % |

The two sum to 480.5 ms against the 492.1 ms measured end to end, so this
accounts for essentially all of it.

**The pipeline is CPU bound, not GPU bound.** fp16 only touches the 22 percent
that runs on the GPU, which is why it does nothing measurable. The preprocessing
is the per triplet resize and normalise of three 1920x1080 frames, a
`np.concatenate` into 9 channels, an einops rearrange and an `astype(np.float32)`,
all single threaded inside `BallDetector.predict`.

### Optimization 2: batching

**The documented interface does not support batching.** `BallDetector.predict`
loops one triplet at a time and calls the model with `unsqueeze(0)`, so batch
size is fixed at 1. To measure batching at all the GPU forward had to be called
directly, bypassing `predict`. These numbers are therefore GPU forward only and
are not comparable to the end to end figures above.

| Batch | GPU forward per triplet | GPU peak allocated |
|---|---|---|
| 1 | 128.7 ms | 1402 MiB |
| 2 | 139.6 ms | 2778 MiB |
| 4 | 180.9 ms | 5533 MiB |

**Batching makes it worse per triplet and the trend is monotonic.** The model
input is 9 channels at 1920x1088, so a single sample already saturates the GPU
and larger batches only add allocator pressure. Batch 8 was not measured; batch 4
already reserves 5533 MiB of the 8188 MiB available, so batch 8 would not fit.

### Table keypoint detection

Timed because number three is end to end, not detection alone. Same model family,
`segformerpp_b0`, measured on 30 frames of the same clip.

| Measurement | Value | Machine |
|---|---|---|
| Model load, warm cache | 10.96 s | M1 |
| Cold, first 5 frames | 501.4 ms/frame | M1 |
| Steady state | 324.6 ms/frame, 3.08 frames/s | M1 |
| GPU peak allocated | 1360 MiB | M1 |
| GPU peak reserved | 1874 MiB | M1 |

**This does not simply add to the ball detection cost.** Table keypoints are
needed per calibration frame, not per video frame, and the camera is static for
long stretches. How often calibration is actually required is a Phase 2 question
and was not measured here.

### Arithmetic that follows, not measurements

Marked separately because these are consequences of the numbers above, not
independent observations.

- A 10 minute cut at 50 fps is 30,000 frames. At 2.032 frames/s that is
  14,764 s, which is **4.10 hours** for ball detection alone.
- If preprocessing cost were driven to zero, the GPU forward at 106.7 ms would
  cap throughput at 9.37 frames/s, which is 3,202 s or **53 minutes** per 10
  minute cut. That is the ceiling for this model on this machine without changing
  the model or the resolution.

Both figures are for `segformerpp_b0`, which is the smallest variant. `b2` runs
at 1600x896 rather than 1920x1088 and was not timed.

Uplifting was not timed and nothing was built to make it timeable, per the brief.

### What was not measured, and why

The first benchmark run held 600 decoded frames plus accumulated heatmaps in RAM
and drove a 15.2 GiB machine to 1.2 GiB free. It was killed after 23 minutes
while stuck in the table detection stage. Runs A through D had already completed
and their numbers are the ones above. Table detection was then re-measured
separately with 30 frames, which is where that table comes from. Batch 8 was lost
to the same kill and is not reported.

---

## Task 3: cleanups

| # | Change | File | Status |
|---|---|---|---|
| 1 | `--extra-index-url` to `--index-url`, with the silent CPU wheel failure explained | `SETUP-GUIDE.md` Step 0.2 | done |
| 2 | Three Windows prerequisites added as a new Step 0.0 | `SETUP-GUIDE.md` | done |
| 3 | Stale `docs/PROJECT-STANDARDS.md` references corrected | `SETUP-GUIDE.md` line 96, `TT-PLATFORM-SPEC.md` lines 8 and 605 | done |
| 4 | TTHQ video counts corrected | `TT-PLATFORM-SPEC.md` §4 | done, **see note** |
| 5 | Unused empty `.venv` at repo root deleted | repo root | done |
| 6 | Source composition note, entry 103 amateur and 01 to 11 professional broadcast | `TT-PLATFORM-SPEC.md` §4 | done |

**Note on item 4.** The instruction was to write "14 match videos plus six
highlight compilations, 20 total". Evidence found during Task 1 says that is
right about `video_list.txt` and wrong about the dataset, so §4 now records both
rather than replacing one error with another:

- `video_list.txt` lists 20 videos, 14 match plus 6 highlight compilations.
- The **annotated** dataset is 19 videos. Entry 206 has no annotation files and
  appears in neither `video_names` nor `additional_video_names` in
  `extract_tthq_data.py`. It is listed but never used.
- So the original "14 match videos plus 5 highlight compilations" was correct
  about the dataset. Both counts are right about different things.

No README was written. No results, resume bullets or unmeasured numbers were
added to any document.
