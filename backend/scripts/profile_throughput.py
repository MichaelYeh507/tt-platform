"""Where the 2.2x throughput gap between the bench and the job handler lives.

`docs/REPRO-RESULTS.md` section 3 measured 262.7 ms per triplet for the
`float32 + cache` configuration. The one end to end `detect` job measured
173.481 s of `compute_s` over 299 detections, which is 580 ms per triplet. Same
model, same configuration, same machine, same video. Something between the two
harnesses costs 2.2x and no footage budget is trustworthy until it is named.

Four differences exist between `scripts/bench_engine.py` and
`src/worker/handlers.py`, and this script is built to separate them:

  warmup       The bench discards the first 50 triplets and averages the rest.
               The handler's `compute_s` is a running sum over every triplet
               from the first, and the job was only 297 triplets long, so a
               costly warmup is amortised over a third of the bench's window.

  process age  The bench runs four configurations in one process and `both` is
               the fourth, so it is measured on a GPU that has already been
               driven hard for several minutes. The job's process had loaded
               the model seconds earlier.

  cache keys   The bench keys the frame cache on an int. The handler keys it on
               `(source_ref, index)`. A key that fails to repeat turns every
               lookup into a miss and silently costs the whole cache saving.

  synchronise  The bench calls `torch.cuda.synchronize()` on both sides of the
               timed region. The handler does not, so its `compute_s` charges
               each triplet for launch time rather than for completion.

Thermal behaviour is the fifth candidate and is not a harness difference, so it
is sampled rather than reasoned about: SM clock, temperature and power are read
from `nvidia-smi` on a background thread and reported per bucket.

Nothing here writes to the database and nothing here is the job handler. The
loop below is a copy of `detect`'s loop, and `--verify-handler-parity` asserts
the copy still matches the original.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import cv2
import torch

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(SCRIPT_DIR.parent))

# Bucket edges in triplets. The first three are deliberately narrow: if warmup
# is the answer it is visible between triplet 1 and triplet 50, and a bucket
# wide enough to hide it would be a bucket that cannot answer the question.
BUCKET_EDGES = [1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 1500, 2000, 2500, 3000]

# A triplet costing more than this many times the steady state median is a stall
# rather than a slow triplet. Set well above observed run to run spread, which is
# under 1.3x, so the classification does not depend on where the line is drawn.
STALL_FACTOR = 3.0

# Triplets before this index are exempt from the stall test. The first one costs
# about 4x the median on a cold process, every time, and calling that a stall
# would put a known and bounded startup cost in the same bucket as an unexplained
# machine freeze. Measured warmup is confined to the first five triplets and
# totals about one second, so ten is comfortably clear of it.
WARMUP_TRIPLETS = 10


class GpuSampler:
    """Poll nvidia-smi on a thread. Absent nvidia-smi is not fatal."""

    FIELDS = "clocks.sm,clocks.mem,temperature.gpu,power.draw,utilization.gpu"

    def __init__(self, interval_s: float = 2.0) -> None:
        self.interval_s = interval_s
        self.samples: list[dict] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.available = self._read() is not None

    def _read(self):
        try:
            out = subprocess.run(
                ["nvidia-smi", f"--query-gpu={self.FIELDS}",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if out.returncode != 0 or not out.stdout.strip():
            return None
        parts = [p.strip() for p in out.stdout.strip().splitlines()[0].split(",")]
        try:
            return {
                "sm_mhz": float(parts[0]),
                "mem_mhz": float(parts[1]),
                "temp_c": float(parts[2]),
                "power_w": float(parts[3]),
                "util_pct": float(parts[4]),
            }
        except (IndexError, ValueError):
            return None

    def _loop(self) -> None:
        while not self._stop.is_set():
            sample = self._read()
            if sample is not None:
                sample["t"] = time.perf_counter()
                self.samples.append(sample)
            self._stop.wait(self.interval_s)

    def start(self) -> None:
        if not self.available:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def between(self, t0: float, t1: float) -> dict | None:
        window = [s for s in self.samples if t0 <= s["t"] <= t1]
        if not window:
            return None
        return {
            "sm_mhz": statistics.mean(s["sm_mhz"] for s in window),
            "temp_c": statistics.mean(s["temp_c"] for s in window),
            "power_w": statistics.mean(s["power_w"] for s in window),
            "util_pct": statistics.mean(s["util_pct"] for s in window),
            "n": len(window),
        }


class StageTimer:
    """Attribute triplet time to preprocess, assemble, transfer, forward, fit.

    Wraps the engine's own methods rather than reimplementing them, so what is
    timed is the code that runs in production. `sync` makes each GPU stage wait
    for completion, which perturbs the total and is therefore off by default and
    reported separately.
    """

    STAGES = ("preprocess", "assemble", "forward", "extract")

    def __init__(self, engine, sync: bool) -> None:
        self.engine = engine
        self.sync = sync
        self.totals = dict.fromkeys(self.STAGES, 0.0)
        self.calls = dict.fromkeys(self.STAGES, 0)
        self._installed = False

    def _wrap(self, name: str, fn):
        def wrapped(*args, **kwargs):
            t0 = time.perf_counter()
            out = fn(*args, **kwargs)
            if self.sync:
                torch.cuda.synchronize()
            self.totals[name] += time.perf_counter() - t0
            self.calls[name] += 1
            return out

        return wrapped

    def install(self) -> None:
        e = self.engine
        e._preprocess = self._wrap("preprocess", e._preprocess)
        e._assemble = self._wrap("assemble", e._assemble)
        e.model = self._wrap("forward", e.model)
        e._extract_position = self._wrap("extract", e._extract_position)
        self._installed = True

    def report(self, triplets: int) -> dict:
        return {
            stage: {
                "ms_per_triplet": self.totals[stage] * 1000 / triplets,
                "calls_per_triplet": self.calls[stage] / triplets,
            }
            for stage in self.STAGES
        }


def bucketise(times: list[float], starts: list[float], sampler: GpuSampler) -> list[dict]:
    rows = []
    edges = [e for e in BUCKET_EDGES if e <= len(times)]
    if not edges or edges[-1] < len(times):
        edges.append(len(times))
    lo = 0
    for hi in edges:
        chunk = times[lo:hi]
        if not chunk:
            lo = hi
            continue
        gpu = sampler.between(starts[lo], starts[hi - 1]) if starts else None
        rows.append({
            "from": lo + 1,
            "to": hi,
            "n": len(chunk),
            "mean_ms": statistics.mean(chunk) * 1000,
            "median_ms": statistics.median(chunk) * 1000,
            "min_ms": min(chunk) * 1000,
            "max_ms": max(chunk) * 1000,
            "gpu": gpu,
        })
        lo = hi
    return rows


def run(arm: str, video: Path, frames: int, model_name: str,
        stage_sync: bool, source_ref: str, log) -> dict:
    """One measurement arm over a continuous sliding pass.

    `handler` copies `src/worker/handlers.py::detect`'s loop: tuple cache keys,
    no synchronise, every triplet counted from the first.
    `bench` copies `scripts/bench_engine.py`: int cache keys, synchronise on
    both sides of the timed region.
    """
    from src.engines.ball_detector import BallDetectorEngine

    t_load0 = time.perf_counter()
    engine = BallDetectorEngine(model_name=model_name)
    model_load_s = time.perf_counter() - t_load0
    log(f"  model loaded in {model_load_s:.1f} s, {engine.describe()}")

    stages = StageTimer(engine, sync=stage_sync)
    stages.install()

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"could not open {video}")

    torch.cuda.reset_peak_memory_stats()
    window: deque = deque(maxlen=3)
    keys: deque = deque(maxlen=3)
    per_triplet: list[float] = []
    starts: list[float] = []
    decode_s = 0.0
    index = 0

    sampler = GpuSampler()
    sampler.start()
    t_wall0 = time.perf_counter()

    while index < frames:
        t_d = time.perf_counter()
        ok, frame = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        decode_s += time.perf_counter() - t_d

        window.append(rgb)
        keys.append((source_ref, index) if arm == "handler" else index)
        index += 1
        if len(window) < 3:
            continue

        if arm == "bench":
            torch.cuda.synchronize()
        t0 = time.perf_counter()
        out = engine.predict_triplet(list(window), list(keys))
        if arm == "bench":
            torch.cuda.synchronize()
        per_triplet.append(time.perf_counter() - t0)
        starts.append(t0)

        # The handler does this outside its timed region. Kept here, outside
        # the timer, for the same reason: it is what forces the pending GPU
        # work to complete, and moving it inside would change the arm.
        if arm == "handler":
            float(out[0]), float(out[1]), bool(out[2])

        if len(per_triplet) % 250 == 0:
            log(f"  {arm}: {len(per_triplet)} triplets, "
                f"last {per_triplet[-1] * 1000:.0f} ms, "
                f"hits {engine.cache_hits} misses {engine.cache_misses}")

    wall_s = time.perf_counter() - t_wall0
    sampler.stop()
    cap.release()

    if not per_triplet:
        raise RuntimeError("no triplets, raise --frames")

    total_s = sum(per_triplet)
    tail = per_triplet[50:] if len(per_triplet) > 50 else per_triplet

    # A stall is a triplet that took more than STALL_FACTOR times the steady
    # state median. They are listed individually rather than folded into a mean,
    # because a mean is exactly what they destroy: the sum a job records as
    # `compute_s` charges every stall to throughput, and one of them over a short
    # run moves the per frame figure by more than any optimisation in this
    # project has.
    median_s = statistics.median(tail)
    def is_stall(i: int, t: float) -> bool:
        return i >= WARMUP_TRIPLETS and t > STALL_FACTOR * median_s

    stalls = [
        {"triplet": i + 1, "ms": t * 1000, "at_s": starts[i] - t_wall0,
         "x_median": t / median_s}
        for i, t in enumerate(per_triplet)
        if is_stall(i, t)
    ]
    clean = [t for i, t in enumerate(per_triplet) if not is_stall(i, t)]

    result = {
        "arm": arm,
        "video": video.name,
        "model": model_name,
        "engine": engine.describe(),
        "model_load_s": model_load_s,
        "frames_read": index,
        "triplets": len(per_triplet),
        "stage_sync": stage_sync,
        # The number the job reports. Sum over every triplet including warmup,
        # divided by triplets, which is what 0.580 s/frame was.
        "compute_s_total": total_s,
        "s_per_frame_all_triplets": total_s / len(per_triplet),
        # The number the bench reports.
        "mean_ms_after_50": statistics.mean(tail) * 1000,
        "median_ms_after_50": statistics.median(tail) * 1000,
        # The same sum with stalls removed. Not a throughput claim on its own:
        # a stall is real time the job spent and a footage budget has to pay it.
        # It is here to size how much of the sum is steady state work.
        "s_per_frame_excluding_stalls": (
            sum(clean) / len(clean) if clean else None
        ),
        "stall_factor": STALL_FACTOR,
        "stalls": stalls,
        "stall_s_total": sum(s["ms"] for s in stalls) / 1000,
        "per_triplet_ms": [t * 1000 for t in per_triplet],
        "decode_s": decode_s,
        "decode_ms_per_frame": decode_s * 1000 / max(index, 1),
        "wall_s": wall_s,
        "cache_hits": engine.cache_hits,
        "cache_misses": engine.cache_misses,
        "cache_hit_rate": engine.cache_hits / max(engine.cache_hits + engine.cache_misses, 1),
        "gpu_peak_allocated_mib": torch.cuda.max_memory_allocated() / 1024**2,
        "buckets": bucketise(per_triplet, starts, sampler),
        "stages_ms_per_triplet": stages.report(len(per_triplet)),
        "gpu_sampler_available": sampler.available,
        "gpu_samples": len(sampler.samples),
    }
    return result


def verify_handler_parity() -> list[str]:
    """Assert this script's loop still matches the handler it copies.

    A profiling harness that has drifted from the code it profiles measures
    nothing. These are the four properties the `handler` arm depends on.
    """
    import inspect

    from src.worker import handlers

    src = inspect.getsource(handlers.detect)
    problems = []
    if "keys.append((source_ref, index))" not in src:
        problems.append("handler no longer keys the cache on (source_ref, index)")
    if "torch.cuda.synchronize" in src:
        problems.append("handler now synchronises; the handler arm must too")
    if "compute_s += time.perf_counter() - _t0" not in src:
        problems.append("handler no longer sums every triplet into compute_s")
    if "engine.predict_triplet(list(window), list(keys))" not in src:
        problems.append("handler no longer calls predict_triplet(window, keys)")
    sig = inspect.signature(
        __import__("src.engines.ball_detector", fromlist=["BallDetectorEngine"])
        .BallDetectorEngine.__init__
    )
    defaults = {p.name: p.default for p in sig.parameters.values()}
    if defaults.get("float32_normalize") is not True or defaults.get("cache_frames") is not True:
        problems.append("engine defaults are no longer float32 + cache")
    return problems


def print_report(results: list[dict], log) -> None:
    for r in results:
        log()
        log(f"=== {r['arm']}{' (stage sync)' if r['stage_sync'] else ''} ===")
        log(f"  {r['triplets']} triplets over {r['frames_read']} frames of {r['video']}")
        log(f"  model load                 {r['model_load_s']:8.1f} s")
        log(f"  compute_s total            {r['compute_s_total']:8.1f} s")
        log(f"  s/frame, all triplets      {r['s_per_frame_all_triplets']:8.3f}   "
            f"<- the job's 0.580 figure")
        log(f"  ms/triplet, after 50       {r['mean_ms_after_50']:8.1f}   "
            f"<- the bench's 262.7 figure")
        log(f"  median ms/triplet after 50 {r['median_ms_after_50']:8.1f}")
        if r["s_per_frame_excluding_stalls"] is not None:
            log(f"  s/frame excluding stalls   {r['s_per_frame_excluding_stalls']:8.3f}")
        log(f"  stalls over {r['stall_factor']:.0f}x median      "
            f"(triplets 1 to {WARMUP_TRIPLETS} exempt as warmup)")
        log(f"  {'':<26} "
            f"{len(r['stalls']):8d}, {r['stall_s_total']:.1f} s total, "
            f"{r['stall_s_total'] / max(r['compute_s_total'], 1e-9) * 100:.1f} % of compute_s")
        for s in r["stalls"]:
            log(f"    triplet {s['triplet']:>6d} at {s['at_s']:7.0f} s in: "
                f"{s['ms'] / 1000:8.1f} s, {s['x_median']:.0f}x median")
        log(f"  decode                     {r['decode_ms_per_frame']:8.1f} ms/frame")
        log(f"  cache                      {r['cache_hits']} hits, "
            f"{r['cache_misses']} misses, {r['cache_hit_rate'] * 100:.1f} % hit rate")
        log(f"  gpu peak allocated         {r['gpu_peak_allocated_mib']:8.0f} MiB")

        log()
        log(f"  {'triplets':>12}  {'n':>5} {'mean ms':>9} {'median':>9} "
            f"{'min':>8} {'max':>9}  {'sm MHz':>7} {'temp C':>7} {'watt':>6} {'util%':>6}")
        for b in r["buckets"]:
            gpu = b["gpu"]
            tail = (f"  {gpu['sm_mhz']:7.0f} {gpu['temp_c']:7.1f} "
                    f"{gpu['power_w']:6.1f} {gpu['util_pct']:6.0f}") if gpu else "        (no gpu sample)"
            log(f"  {b['from']:5d}-{b['to']:<6d} {b['n']:5d} {b['mean_ms']:9.1f} "
                f"{b['median_ms']:9.1f} {b['min_ms']:8.1f} {b['max_ms']:9.1f}{tail}")

        log()
        log(f"  {'stage':<12} {'ms/triplet':>11} {'calls/triplet':>14}")
        for stage, s in r["stages_ms_per_triplet"].items():
            log(f"  {stage:<12} {s['ms_per_triplet']:11.1f} {s['calls_per_triplet']:14.2f}")
        if not r["stage_sync"]:
            log("  (stages unsynchronised: `forward` is launch time, not GPU time)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--model", default="segformerpp_b0")
    parser.add_argument("--frames", type=int, default=3000)
    parser.add_argument("--arms", default="handler",
                        help="comma separated subset of handler,bench")
    parser.add_argument("--stage-sync", action="store_true",
                        help="synchronise inside each stage timer. Attributes GPU "
                             "time correctly and inflates the total; do not quote "
                             "a throughput figure from a run with this on.")
    parser.add_argument("--source-ref", default="01_head.mp4",
                        help="cache key prefix for the handler arm")
    parser.add_argument("--verify-handler-parity", action="store_true")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    handle = open(args.out, "w", encoding="utf-8") if args.out else None

    def log(message: str = "") -> None:
        print(message, flush=True)
        if handle:
            handle.write(message + "\n")
            handle.flush()

    if args.verify_handler_parity:
        problems = verify_handler_parity()
        if problems:
            for p in problems:
                log(f"PARITY FAILURE: {p}")
            return 1
        log("handler parity: ok")

    video = Path(args.video)
    log(f"video {video.name}, {args.frames} frames, arms {args.arms}, "
        f"stage_sync={args.stage_sync}")
    log(f"torch {torch.__version__}, cuda {torch.version.cuda}, "
        f"device {torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu'}")
    log(f"deterministic algorithms: {torch.are_deterministic_algorithms_enabled()}, "
        f"cudnn.benchmark: {torch.backends.cudnn.benchmark}")

    results = []
    for arm in [a.strip() for a in args.arms.split(",") if a.strip()]:
        log()
        log(f"--- running arm {arm} ---")
        results.append(run(arm, video, args.frames, args.model,
                           args.stage_sync, args.source_ref, log))

    print_report(results, log)

    if args.out:
        Path(str(args.out) + ".json").write_text(
            json.dumps(results, indent=2), encoding="utf-8"
        )
    if handle:
        handle.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
