"""Steady state throughput for each preprocessing configuration.

Measured on a continuous sliding pass over one video, not on the evaluation
split. That distinction decides the answer for the cache: the test split is 743
scattered annotated frames whose triplets overlap only sometimes, while a real
video pass advances one frame at a time and every frame is shared by three
consecutive triplets. Benchmarking the cache on scattered frames would understate
it, and the number the spec cares about, seconds per minute of footage, is a
continuous pass number.

Protocol matches Phase 0.5: warmup triplets discarded, mean over steady state,
timing covers the predict call only so decode is not folded in.

Frames are streamed through a three frame window rather than held in memory. An
earlier benchmark in this project drove a 15.2 GiB machine to 1.2 GiB free by
keeping 600 decoded frames alive.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np
import torch

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(SCRIPT_DIR.parent))

from repro_balldetection import ENGINES, build_predictor  # noqa: E402

SOURCE_FPS = 50.0  # video_list.txt entry 01


def run_config(name: str, model_name: str, video: str, frames: int, warmup: int, log):
    predict, description = build_predictor(name, model_name)

    cap = cv2.VideoCapture(video)
    if not cap.isOpened():
        raise RuntimeError(f"could not open {video}")

    window: deque = deque(maxlen=3)
    keys: deque = deque(maxlen=3)
    per_triplet: list[float] = []
    torch.cuda.reset_peak_memory_stats()

    index = 0
    while index < frames:
        ok, frame = cap.read()
        if not ok:
            break
        window.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        keys.append(index)
        index += 1
        if len(window) < 3:
            continue

        torch.cuda.synchronize()
        t0 = time.perf_counter()
        predict(list(window), list(keys))
        torch.cuda.synchronize()
        per_triplet.append(time.perf_counter() - t0)

        if len(per_triplet) % 100 == 0:
            log(f"  {name}: {len(per_triplet)} triplets, "
                f"last {per_triplet[-1] * 1000:.0f} ms")

    cap.release()

    cold = per_triplet[:warmup]
    steady = per_triplet[warmup:]
    if not steady:
        raise RuntimeError("no steady state triplets, raise --frames")

    mean_s = statistics.mean(steady)
    result = {
        "engine": name,
        "description": description,
        "triplets_total": len(per_triplet),
        "triplets_steady": len(steady),
        "cold_ms": statistics.mean(cold) * 1000 if cold else None,
        "mean_ms": mean_s * 1000,
        "median_ms": statistics.median(steady) * 1000,
        "frames_per_s": 1.0 / mean_s,
        # One triplet yields one ball position for its centre frame, so triplets
        # per second is frames of footage per second.
        "seconds_per_minute_of_50fps": mean_s * 60 * SOURCE_FPS,
        "gpu_peak_allocated_mib": torch.cuda.max_memory_allocated() / 1024**2,
    }
    del predict
    torch.cuda.empty_cache()
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--model", default="segformerpp_b0")
    parser.add_argument("--frames", type=int, default=400)
    parser.add_argument("--warmup", type=int, default=50)
    parser.add_argument(
        "--engines", default="upstream,float32,cache,both",
        help="comma separated subset of " + ",".join(ENGINES),
    )
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    handle = open(args.out, "w", encoding="utf-8") if args.out else None

    def log(message: str = "") -> None:
        print(message, flush=True)
        if handle:
            handle.write(message + "\n")
            handle.flush()

    log(f"video: {Path(args.video).name}, {args.frames} frames, "
        f"warmup {args.warmup} triplets discarded")

    results = []
    for name in args.engines.split(","):
        name = name.strip()
        log(f"\n=== {name} ===")
        results.append(run_config(name, args.model, args.video, args.frames,
                                  args.warmup, log))

    baseline = results[0]["mean_ms"]
    log()
    log(f"{'config':<12} {'ms/triplet':>11} {'frames/s':>9} "
        f"{'s per min 50fps':>16} {'speedup':>8} {'gpu MiB':>8}")
    log("-" * 70)
    for row in results:
        log(f"{row['engine']:<12} {row['mean_ms']:11.1f} {row['frames_per_s']:9.3f} "
            f"{row['seconds_per_minute_of_50fps']:16.0f} "
            f"{baseline / row['mean_ms']:7.2f}x {row['gpu_peak_allocated_mib']:8.0f}")

    if args.out:
        Path(str(args.out) + ".json").write_text(
            json.dumps(results, indent=2), encoding="utf-8"
        )
    if handle:
        handle.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
