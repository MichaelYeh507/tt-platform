# Phase 0 Results

Go/no-go gate per `SETUP-GUIDE.md` Step 0. Measured 2026-08-10.

> **Historical.** This records one phase as it was built and is not a status
> document. Phases 0 through 4 are closed as of 2026-08-14. For current state
> read [`PROJECT-STATE.md`](PROJECT-STATE.md), which supersedes this file
> wherever the two disagree.

**Gate verdict: PASSED.** All three checks pass and the overlay renders on one
clip. Phase 1 may begin.

| Check | Result |
|---|---|
| 0.1 Hardware | PASS. CUDA GPU present, Python 3.12, Node 20+, ffmpeg installed during this session |
| 0.2 torch.hub loads without mmcv | PASS. `segformerpp_b0` loaded and ran inference on GPU. mmcv never installed, vitpose never loaded |
| 0.3 TTHQ videos still fetchable | PASS. 20 of 20 `video_list.txt` entries resolve. Zero dead |
| Exit condition: overlay renders | PASS. See `overlay.mp4` note below |

Every number below was measured on the machine labelled **M1**. No number in
this document is estimated or carried over from another machine.

---

## Machine M1

Hardware label for the `jobs.hardware` column and `HARDWARE_LABEL`:
`RTX 4060 Laptop GPU, 8188 MiB, Windows 11`

| Field | Value |
|---|---|
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU |
| VRAM | 8188 MiB |
| Compute capability | 8.9 |
| NVIDIA driver | 555.97 |
| CUDA reported by `nvidia-smi` | 12.5 |
| CUDA that torch was built against | 12.4 |
| cuDNN | 90100 |
| OS | Windows 11 Home 10.0.26200 |
| Python | 3.12.10 |
| Node | v26.7.0 |
| ffmpeg | 9.0-full_build (Gyan) |
| torch | 2.6.0+cu124 |
| torchvision | 0.21.0+cu124 |
| torchaudio | 2.6.0+cu124 |

`torch.cuda.is_available()` returns `True` on M1. A 2000x2000 matmul was
executed on the GPU to confirm the runtime works rather than only importing.

There is no CUDA 12.5 torch wheel. The cu124 build is the correct match for a
12.5 driver and is what `SETUP-GUIDE.md` Step 0.2 already pins.

---

## 0.2 Model load

Loaded with the `torch.hub` signature documented in
`tutorials/ball_detection.md` of `KieDani/UpliftingTableTennis`, read from the
repo during this session rather than recalled:

```python
repo = 'KieDani/UpliftingTableTennis'
ball_model = torch.hub.load(repo, 'ball_detection',
                            model_name='segformerpp_b0', trust_repo=True)
```

| Measurement | Value | Machine |
|---|---|---|
| Variant loaded | `segformerpp_b0` | M1 |
| Model input resolution | 1920 x 1088, 3 input frames | M1 |
| Weights archive size | 1.16 GB, downloaded once | M1 |
| First call, cold, including weights download | 148.79 s | M1 |
| Model construction on that first call | 8.45 s | M1 |
| Model load with weights already cached | 9.03 s | M1 |

The 148.79 s figure is dominated by the one time 1.16 GB weights download from
the Augsburg media store, which is triggered when `interface.py` is imported.
The recurring cost on this machine is the 9.03 s warm load.

`b0` was loaded first per `SETUP-GUIDE.md` Step 0.2. `b2` is a config change and
was not attempted in this phase.

---

## Detection on the test clip

Test clip is the 35 frame example sequence shipped by the upstream repo and
fetched through its own `download_example_images` helper. It was used instead of
a broadcast clip because a smoke test does not justify downloading third party
match footage, and `ENGINEERING-STANDARDS.md` Part 1 keeps such media out of the
tree. The frames are 1920x1080 WTT Incheon footage.

| Measurement | Value | Units | Machine |
|---|---|---|---|
| Clip length | 35 | frames | M1 |
| Frame size | 1920 x 1080 | pixels | M1 |
| Triplets evaluated | 33 | triplets | M1 |
| Inference wall clock | 16.03 | seconds | M1 |
| Throughput | 2.06 | triplets per second | M1 |
| GPU peak allocated | 1402 | MiB | M1 |
| GPU peak reserved | 1920 | MiB | M1 |
| Host RSS peak | 2033 | MiB | M1 |
| Triplets returning a position | 33 of 33 | count | M1 |

**The 33 of 33 count is not an accuracy number.** These frames have no ground
truth labels in this repo, so nothing was checked against a reference. It says
the model returned a position for every triplet, not that any position is
correct. Detection accuracy has no denominator yet and does not exist until a
label set is built in Phase 3 and the harness runs in Phase 4.

Peak memory sits far below the 8188 MiB available, so `b2` is worth attempting
on this machine when Phase 2 needs it.

### Overlay

`overlay.mp4` and `overlay_frame15.png` render the detection as a green circle
with a fading trajectory trail. The ball is tracked in flight across the table
through the sequence. These files were written outside the repo and are not
committed, per hard rule 4.

---

## 0.3 Fetchability of `video_list.txt`

Tested with `yt-dlp 2026.07.04` in simulate mode, which downloads nothing. Two
questions were asked per entry because they fail differently: whether the video
still resolves, and whether the exact format code `video_list.txt` specifies is
still offered.

| Measurement | Value | Machine |
|---|---|---|
| Unique entries in `video_list.txt` | 20 | M1 |
| Entries that resolve | 20 of 20 | M1 |
| Entries whose documented format code is still offered | 20 of 20 | M1 |
| Dead entries | 0 of 20 | M1 |

**No dead entries.** There are none to list by name.

### Every entry, by name

Local number is the filename `video_list.txt` assigns. Format is the code its
`yt-dlp` line requests.

| Local | Video ID | Fmt | Name | Resolves | Format |
|---|---|---|---|---|---|
| 01 | e6jIpGHI1Eo | 299 | FAN Zhendong / WANG Chuqin vs BOLL Timo / FRANZISKA Patrick | yes | yes |
| 02 | z0YsVE6fNjA | 299 | Ma Long vs Truls Moregard | yes | yes |
| 03 | p8jOT2-k_Co | 137 | Pistej/Kukulkova vs Coton/Lutz | yes | yes |
| 04 | lN8uwGVbB1k | 299 | FAN Zhendong vs LEBRUN Alexis | yes | yes |
| 05 | zi8GB78upXw | 299 | NODIN Alexia vs GUO ZHENG Nina | yes | yes |
| 06 | ZgrXQFdiyao | 299 | Felix LEBRUN vs Thibault PORET | yes | yes |
| 07 | Gm19EMHqoKo | 137 | Nina Mittelham vs. Annett Kaufmann | yes | yes |
| 08 | Zf0Mi_Qznn8 | 299 | FULDA vs. GRENZAU | yes | yes |
| 09 | F5H-Eq_Kcxw | 137 | Rio 2016 Replays | yes | yes |
| 10 | heviBtSlwbE | 299 | Chen Xingtong vs Annett Kaufmann | yes | yes |
| 11 | G1E8JEFSjFI | 299 | A.Manukyan - E.Grigoryan | yes | yes |
| 101 | hBvyU6guwm8 | 299 | Felix LEBRUN vs Alexis LEBRUN | yes | yes |
| 102 | i7Bc782hS5c | 137 | 2. Bundesliga Damen Bayernderby TTC Langweid vs. TuS Fuerstenfeldbruck | yes | yes |
| 103 | sVyLxXyhC18 | 299 | "Street table tennis" in China, Chinese amateur players | yes | yes |
| 201 | dokC3iGTmSw | 136 | Top 10 Best Table Tennis Points | yes | yes |
| 202 | 4Ks4fJTFTXU | 299 | Table tennis Top 14 Impossible Rallies | yes | yes |
| 203 | msn0zfdEk58 | 299 | Top Table Tennis Points of 2021, Best of 2021 | yes | yes |
| 204 | v4G6EZj3-f0 | 137 | Top 50 lustigsten Momente im Tischtennis | yes | yes |
| 205 | IMuoOkm9NTg | 137 | Top 50 best table tennis points of 2020 HD | yes | yes |
| 206 | Zz-orE6hi9Y | 137 | Table Tennis Top 10 Impossible Shots and Rallies | yes | yes |

### One real download, to prove the chain

Simulate mode proves a format is listed, not that it downloads. Entry 02 was
fetched for real as a 10 second slice through the documented `yt-dlp` plus
ffmpeg path, then inspected with ffprobe.

| Measurement | Value | Machine |
|---|---|---|
| Slice duration | 10.04 s | M1 |
| Downloaded size | 7.24 MiB | M1 |
| Codec | h264 | M1 |
| Resolution | 1920 x 1080 | M1 |
| Frame rate | 50 fps | M1 |

This matches what `video_list.txt` claims for entry 02, which is 1920x1080 at
50 fps. The downloaded file was deleted after inspection and never entered the
repo.

---

## Environment changes made during this gate

Recorded because a fresh clone on another machine will hit the same three walls.

1. **ffmpeg was not installed.** Installed `Gyan.FFmpeg` 9.0 via winget. It does
   not land on `PATH` until the shell restarts, so it was invoked by absolute
   path for the rest of this session.

2. **The x64 Visual C++ runtime was absent.** `torch 2.6.0+cu124` installed
   cleanly but `import torch` failed with `OSError WinError 126` loading
   `c10.dll`. All four of `vcruntime140.dll`, `vcruntime140_1.dll`,
   `msvcp140.dll`, and `concrt140.dll` were missing from System32 and no
   `VisualStudio\14.0\VC\Runtimes\x64` registry key existed, so torch's own
   diagnostic was correct. Installed `Microsoft.VCRedist.2015+.x64` 14.51.36247.0
   via winget, after which `torch.cuda.is_available()` returned `True`.

3. **No CA bundle for `urllib`.** The first hub call failed with
   `CERTIFICATE_VERIFY_FAILED` fetching weights from
   `mediastore.rz.uni-augsburg.de`. The host is healthy: curl verified its
   certificate with `ssl_verify_result=0`. The venv had no `certifi` and
   Python's default verify path pointed at
   `C:\Program Files\Common Files\SSL/cert.pem`, which does not exist on M1.
   Installed `certifi` and set `SSL_CERT_FILE` to its bundle. The documented
   `torch.hub.load` call was not modified.

`SETUP-GUIDE.md` Step 0.2 writes `pip install ... --extra-index-url`. That form
lets pip see the CPU only Windows wheel on PyPI alongside the CUDA build and can
silently install CPU torch. `--index-url` was used instead so only the cu124
index is consulted. The installed versions carry the `+cu124` suffix, which is
the check that this worked.

---

## Items to raise

1. **`TT-PLATFORM-SPEC.md` section 4 and `video_list.txt` disagree.** The spec
   describes TTHQ as 14 match videos plus 5 highlight compilations. The current
   `video_list.txt` has 14 match videos and 6 highlight compilations, numbered
   201 through 206, for 20 total. The repo is the authority here. The spec line
   needs correcting, and the spec's open item asking for the TTHQ test split size
   read from the repo is still open, since `video_list.txt` does not carry split
   membership.

2. **`docs/PROJECT-STANDARDS.md` is referenced but does not exist.** Fixed in
   `CLAUDE.md` as instructed. Three further references were left untouched and
   still point at the old name: `docs/SETUP-GUIDE.md` line 96,
   `docs/TT-PLATFORM-SPEC.md` line 8, and `docs/TT-PLATFORM-SPEC.md` line 605.

3. **Two virtual environments exist.** `backend/.venv` is the one provisioned
   here and holds torch. A second empty `.venv` sits at the repo root. Both are
   gitignored. The root one appears unused and is a trip hazard.

4. **The contamination guard has nothing to read yet.** `video_list.txt` records
   no TTHQ train and test split membership, so `videos.in_tthq_split` cannot be
   populated from it. Phase 1 needs that mapping from somewhere else in the
   upstream repo before any evaluation runs.
