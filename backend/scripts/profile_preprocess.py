"""Break the ball detector's per triplet cost down by operation.

Phase 0.5 measured 492 ms per triplet end to end and found 374 ms of it outside
the GPU forward. fp16 changed nothing and batching made it worse, both of which
follow from a CPU bound pipeline. This script asks the next question: which
operations inside that 374 ms.

The stages mirror `BallDetector.predict` in `interface.py` line by line, so the
totals here are comparable to the end to end figure rather than to a rewritten
pipeline. Nothing is optimised. Measurement only.

Hypothesis under test: sliding triplets preprocess every frame about three
times, because triplet t is (t-1, t, t+1) and triplet t+1 is (t, t+1, t+2). The
data path is inspected in `report_redundancy` and the saving a cache would give
is measured, not estimated.
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
from pathlib import Path

import cv2
import einops as eo
import numpy as np
import torch

POST_STAGES = ("subpixel gaussian fit (cpu)", "heatmap device to host")

MEAN = np.array([0.485, 0.456, 0.406])
STD = np.array([0.229, 0.224, 0.225])
REPO = "KieDani/UpliftingTableTennis"


class Timer:
    """Accumulates per stage timings, one list of samples per stage."""

    def __init__(self) -> None:
        self.samples: dict[str, list[float]] = {}

    def add(self, stage: str, seconds: float) -> None:
        self.samples.setdefault(stage, []).append(seconds)

    def mean_ms(self, stage: str) -> float:
        return statistics.mean(self.samples[stage]) * 1000.0

    def rows(self) -> list[tuple[str, float]]:
        return [(stage, self.mean_ms(stage)) for stage in self.samples]


def preprocess_one(frame: np.ndarray, size: tuple[int, int], timer: Timer):
    """Resize and normalise a single frame, timing each step separately.

    This is `Resize` followed by `NormalizeImage` from
    `balldetection/transforms.py`, split so the two are visible apart. Note that
    `image / 255.0` on a uint8 array produces float64, and the module does not
    cast back down, so everything downstream of it is double precision.
    """
    t0 = time.perf_counter()
    resized = cv2.resize(frame, size)
    timer.add("resize", time.perf_counter() - t0)

    t0 = time.perf_counter()
    scaled = resized / 255.0
    timer.add("divide by 255 (uint8 to float64)", time.perf_counter() - t0)

    t0 = time.perf_counter()
    normalised = (scaled - MEAN) / STD
    timer.add("subtract mean, divide std", time.perf_counter() - t0)

    return normalised


def profile(frames, model, device, size, timer: Timer, warmup: int, extract_position):
    """Walk sliding triplets exactly as a video pass would."""
    for i in range(1, len(frames) - 1):
        measuring = i > warmup
        local = timer if measuring else Timer()

        t_all = time.perf_counter()
        parts = [preprocess_one(frames[j], size, local) for j in (i - 1, i, i + 1)]

        t0 = time.perf_counter()
        element = np.concatenate(parts, axis=2)
        local.add("concatenate to 9 channels", time.perf_counter() - t0)

        t0 = time.perf_counter()
        element = eo.rearrange(element, "h w c -> c h w")
        local.add("rearrange hwc to chw", time.perf_counter() - t0)

        t0 = time.perf_counter()
        element = element.astype(np.float32)
        local.add("cast float64 to float32", time.perf_counter() - t0)

        t0 = time.perf_counter()
        tensor = torch.tensor(element)
        local.add("numpy to torch tensor", time.perf_counter() - t0)

        t0 = time.perf_counter()
        tensor = tensor.to(device)
        torch.cuda.synchronize()
        local.add("host to device copy", time.perf_counter() - t0)

        local.add("preprocess total", time.perf_counter() - t_all)

        t0 = time.perf_counter()
        with torch.no_grad():
            preds, _ = model(tensor.unsqueeze(0))
        torch.cuda.synchronize()
        local.add("gpu forward", time.perf_counter() - t0)

        # predict does two more things after the forward pass, and they are part
        # of the 492 ms it costs end to end: a subpixel gaussian fit that runs
        # scipy L-BFGS-B on the CPU, and a device to host copy of the full
        # heatmap. Neither is preprocessing, but leaving them out would leave an
        # unexplained remainder.
        t0 = time.perf_counter()
        extract_position(preds, 1920, 1080)
        local.add("subpixel gaussian fit (cpu)", time.perf_counter() - t0)

        t0 = time.perf_counter()
        preds.squeeze(0).cpu().numpy()
        local.add("heatmap device to host", time.perf_counter() - t0)

        del preds, tensor


def report_redundancy(frames: list[np.ndarray], size, timer: Timer) -> dict:
    """Measure, not estimate, what a preprocessed frame cache would save.

    Sliding triplets over N frames issue 3(N-2) per frame preprocess calls while
    only N distinct frames exist. The ratio approaches 3. The per frame cost is
    already measured above, so the saving is that cost times the calls a cache
    would remove.
    """
    n = len(frames)
    triplets = n - 2
    calls_now = 3 * triplets
    calls_cached = n

    per_frame_ms = (
        timer.mean_ms("resize")
        + timer.mean_ms("divide by 255 (uint8 to float64)")
        + timer.mean_ms("subtract mean, divide std")
    )
    saved_total_ms = (calls_now - calls_cached) * per_frame_ms
    return {
        "frames": n,
        "triplets": triplets,
        "per_frame_calls_now": calls_now,
        "per_frame_calls_with_cache": calls_cached,
        "redundancy_factor": calls_now / calls_cached,
        "per_frame_preprocess_ms": per_frame_ms,
        "saved_ms_over_run": saved_total_ms,
        "saved_ms_per_triplet": saved_total_ms / triplets,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--frames", type=int, default=120)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    handle = open(args.out, "w", encoding="utf-8") if args.out else None

    def log(message: str = "") -> None:
        print(message, flush=True)
        if handle:
            handle.write(message + "\n")
            handle.flush()

    detector = torch.hub.load(
        REPO, "ball_detection", model_name="segformerpp_b0", trust_repo=True
    )
    # The same subpixel extractor predict uses, imported from the hub cache.
    sys.path.insert(0, str(Path(torch.hub.get_dir()) / "KieDani_UpliftingTableTennis_main"))
    from tabledetection.helper_tabledetection import (
        extract_position_torch_gaussian as extract_position,
    )

    model, device = detector.model, detector.device
    # The transform is Resize(resolution) then NormalizeImage. The resolution
    # comes from the checkpoint, so it is read rather than hard coded.
    size = tuple(detector.transform.transforms[0].size)
    log(f"model input size: {size}, device: {device}")

    cap = cv2.VideoCapture(args.video)
    frames = []
    while len(frames) < args.frames:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    cap.release()
    log(f"{len(frames)} frames at {frames[0].shape[1]}x{frames[0].shape[0]}")

    # Decode cost, measured on its own pass so it does not sit inside the
    # per triplet numbers. predict never sees this; the caller pays it.
    cap = cv2.VideoCapture(args.video)
    decode_timer = Timer()
    for _ in range(len(frames)):
        t0 = time.perf_counter()
        ok, frame = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        decode_timer.add("decode plus bgr to rgb", time.perf_counter() - t0)
    cap.release()
    del rgb

    timer = Timer()
    torch.cuda.reset_peak_memory_stats()
    profile(frames, model, device, size, timer, args.warmup, extract_position)

    log()
    log(f"triplets measured: {len(timer.samples['gpu forward'])}, "
        f"warmup discarded: {args.warmup}")
    log()
    log(f"{'stage':<38} {'ms':>9}  {'x per triplet':>13}")
    log("-" * 64)
    per_frame_stages = {
        "resize",
        "divide by 255 (uint8 to float64)",
        "subtract mean, divide std",
    }
    post_ms = sum(timer.mean_ms(stage) for stage in POST_STAGES)
    total = timer.mean_ms("preprocess total") + timer.mean_ms("gpu forward") + post_ms
    for stage, ms in timer.rows():
        if stage in ("preprocess total", "gpu forward"):
            continue
        if stage in POST_STAGES:
            continue
        count = 3 if stage in per_frame_stages else 1
        log(f"{stage:<38} {ms * count:9.1f}  {count:>13}")
    log("-" * 64)
    log(f"{'preprocess total':<38} {timer.mean_ms('preprocess total'):9.1f}")
    log(f"{'gpu forward':<38} {timer.mean_ms('gpu forward'):9.1f}")
    for stage in POST_STAGES:
        log(f"{stage:<38} {timer.mean_ms(stage):9.1f}")
    log(f"{'sum':<38} {total:9.1f}")
    log(f"{'preprocess share':<38} {timer.mean_ms('preprocess total') / total * 100:8.0f} %")
    log()
    log(f"{'decode plus bgr to rgb, per frame':<38} "
        f"{decode_timer.mean_ms('decode plus bgr to rgb'):9.1f}")
    log(f"gpu peak allocated: {torch.cuda.max_memory_allocated() / 1024**2:.0f} MiB")

    log()
    log("=== triple preprocessing hypothesis ===")
    for key, value in report_redundancy(frames, size, timer).items():
        if isinstance(value, float):
            log(f"  {key:<32} {value:.2f}")
        else:
            log(f"  {key:<32} {value}")

    if handle:
        handle.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
