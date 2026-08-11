"""Reproduce the published SegFormer++ ball detection number on the TTHQ test split.

This is not the Phase 4 harness. There is no database, no `eval_runs` row and no
job. It answers one question: does `segformerpp_b0`, loaded through the
documented `torch.hub` entry point, land where the paper says it lands, on the
same 743 frames and the same metric.

Fidelity to the upstream evaluation path, `inference/inference_balldetection.py`:

  * The split comes from `tthq_split.py`, which mirrors `balldetection/dataset.py`.
  * The metric is upstream's own `calculate_pck_fixed_tolerance`, imported rather
    than reimplemented. Upstream passes ground truth in place of both blur streak
    endpoints (lines 103 to 106), which collapses the point to segment distance
    to plain Euclidean distance. That collapse is upstream's choice, kept here.
  * Positions come from upstream's `extract_position_torch_gaussian`, scaled to
    1920x1080. `BallDetector.resolution` is already `(WIDTH, HEIGHT)`, so
    `predict` and the evaluation script agree on coordinates.
  * Frames are fed as RGB. `balldetection/dataset.py` line 381 converts BGR to
    RGB before the transform, and the transform normalises with ImageNet
    statistics in RGB order, so RGB is the channel order the weights were
    trained and evaluated in. The `BallDetector.predict` docstring says BGR,
    which contradicts it. Both are run so the size of that discrepancy is a
    measured number rather than an argument.

Denominator note. Upstream's PCK divides by the count of predictions the model
itself flagged visible, not by the number of test frames. Both counts are
reported below, because a rate whose denominator moves with the model is a
different claim from a rate over a fixed test set.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(SCRIPT_DIR.parent))

from src.eval.wilson import wilson  # noqa: E402
from tthq_split import Sample, build_split, frames_needed  # noqa: E402

REPO = "KieDani/UpliftingTableTennis"
TOLERANCES = (2, 5, 10, 20)

# video_list.txt cuts all three of these with -ss 00:00:00, so frame k of the
# annotated NN_cut.mp4 is frame k of the source, of the whole cut fetch.py
# produces, and of the head it produces with --split test. Resolution goes
# through the manifest rather than a filename table here, so this harness runs
# against a corpus rebuilt in either shape.


def video_path(video: int) -> Path:
    """Local file for a TTHQ video number, whole cut preferred over head."""
    from src.corpus import resolve_video_number

    path = resolve_video_number(video, video_dir())
    if path is None:
        raise RuntimeError(
            f"video {video:02d} is not in {video_dir()}. Rebuild it with "
            f"`python fetch.py --split test`"
        )
    return path


def upstream_pck():
    """Import upstream's PCK function from the torch.hub cache.

    Imported, not reimplemented. The brief is to measure against their
    implementation, and their implementation has choices in it that a
    reimplementation from the paper's description would not reproduce.
    """
    hub_dir = Path(torch.hub.get_dir()) / "KieDani_UpliftingTableTennis_main"
    if not hub_dir.is_dir():
        raise RuntimeError(f"torch.hub cache not found at {hub_dir}")
    sys.path.insert(0, str(hub_dir))
    from balldetection.helper_balldetection import calculate_pck_fixed_tolerance

    return calculate_pck_fixed_tolerance


def video_dir() -> Path:
    raw = os.environ.get("TTHQ_VIDEO_DIR")
    if not raw:
        raise RuntimeError("set TTHQ_VIDEO_DIR to the directory holding the heads")
    return Path(raw)


# The four configurations compared in the speedup table. `upstream` calls
# `BallDetector.predict` unmodified and is the reference every other row is
# checked against, so the reference is upstream's own code rather than our
# reimplementation of it.
ENGINES = {
    "upstream": None,
    # A second identical upstream run. Not redundant: it measures the floor of
    # run to run variation on this GPU, so "did our change move the output" can
    # be answered against something other than zero.
    "upstream_repeat": None,
    "float32": {"float32_normalize": True, "cache_frames": False},
    "cache": {"float32_normalize": False, "cache_frames": True},
    "both": {"float32_normalize": True, "cache_frames": True},
}


def build_predictor(name: str, model_name: str):
    """Return (callable(triplet, keys) -> (x, y, vis), description)."""
    if name in ("upstream", "upstream_repeat"):
        detector = torch.hub.load(
            REPO, "ball_detection", model_name=model_name, trust_repo=True
        )

        def predict(triplet, keys):
            positions, _ = detector.predict([triplet])
            return positions[0]

        return predict, {"engine": "upstream BallDetector.predict"}

    from src.engines.ball_detector import BallDetectorEngine

    engine = BallDetectorEngine(model_name=model_name, **ENGINES[name])
    return (lambda triplet, keys: engine.predict_triplet(triplet, keys)), engine.describe()


def predict_over_video(
    detector,  # callable(triplet, keys) -> (x, y, visibility)
    path: Path,
    samples: list[Sample],
    needed: set[int],
    channel_order: str,
    log,
) -> dict[int, np.ndarray]:
    """Run the detector over one video, streaming.

    Decodes sequentially with a small cache rather than seeking or holding the
    video in memory. An earlier benchmark in this project drove the machine to
    1.2 GiB free by keeping 600 decoded frames alive; the cache here never holds
    more than a handful.
    """
    by_centre = defaultdict(list)
    for sample in samples:
        by_centre[sample.frame].append(sample)
    pending = sorted(by_centre)
    last_needed = max(needed)

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"could not open {path}")

    cache: dict[int, np.ndarray] = {}
    results: dict[int, np.ndarray] = {}
    next_pending = 0
    decode_s = infer_s = 0.0
    idx = 0

    while idx <= last_needed and next_pending < len(pending):
        t0 = time.perf_counter()
        if idx in needed:
            ok, frame = cap.read()
            if not ok:
                raise RuntimeError(f"{path.name}: decode failed at frame {idx}")
            if channel_order == "rgb":
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            cache[idx] = frame
        else:
            if not cap.grab():  # skip the colour convert for frames we discard
                raise RuntimeError(f"{path.name}: grab failed at frame {idx}")
        decode_s += time.perf_counter() - t0

        while next_pending < len(pending) and pending[next_pending] + 1 <= idx:
            centre = pending[next_pending]
            triplet = [cache[centre - 1], cache[centre], cache[centre + 1]]
            keys = [(path.name, centre - 1), (path.name, centre), (path.name, centre + 1)]
            t1 = time.perf_counter()
            position = detector(triplet, keys)
            infer_s += time.perf_counter() - t1
            results[centre] = position
            next_pending += 1
            if next_pending < len(pending):
                keep_from = pending[next_pending] - 1
                for stale in [k for k in cache if k < keep_from]:
                    del cache[stale]
            if len(results) % 100 == 0:
                log(
                    f"  {path.name} [{channel_order}]: {len(results)}/{len(pending)} "
                    f"frames, decode {decode_s:.0f} s, infer {infer_s:.0f} s"
                )
        idx += 1

    cap.release()
    log(
        f"  {path.name} [{channel_order}]: done, {len(results)} predictions, "
        f"decode {decode_s:.1f} s, infer {infer_s:.1f} s"
    )
    return results


def ground_truth(sample: Sample) -> tuple[float, float]:
    """Ground truth in the 1920x1080 evaluation frame.

    `dataset.py` resizes the annotation to 1920x1088 in the transform and then
    rescales it back to 1920x1080 at lines 405 and 406. The round trip is the
    identity up to floating point, and it is written out here so the coordinate
    convention is visible rather than assumed.
    """
    model_w, model_h = 1920, 1088
    eval_w, eval_h = 1920, 1080
    x = (sample.ball_x + 0.5) * model_w / eval_w - 0.5
    y = (sample.ball_y + 0.5) * model_h / eval_h - 0.5
    x = (x + 0.5) * eval_w / model_w - 0.5
    y = (y + 0.5) * eval_h / model_h - 0.5
    return x, y


def score(preds: np.ndarray, gts: np.ndarray, pck_fn) -> dict:
    """PCK at each tolerance, with the counts that produced it."""
    valid = preds[:, 2] == 1  # BALL_VISIBLE, set when peak activation >= 0.1
    denominator = int(valid.sum())
    distances = np.linalg.norm(preds[:, :2] - gts[:, :2], axis=1)

    rows = []
    for tol in TOLERANCES:
        numerator = int(np.sum((distances <= tol) & valid))
        upstream_value = pck_fn(preds, gts, gts, gts, tolerance_pixels=tol)
        ci = wilson(numerator, denominator)
        # The upstream function and the counts here must agree, or one of the
        # two is wrong and the number is not trustworthy.
        assert abs(upstream_value - numerator / denominator) < 1e-9, (
            f"tolerance {tol}: upstream {upstream_value} disagrees with "
            f"{numerator}/{denominator}"
        )
        rows.append(
            {
                "tolerance_px": tol,
                "numerator": numerator,
                "denominator": denominator,
                "pck": ci.point,
                "ci_low": ci.low,
                "ci_high": ci.high,
            }
        )
    return {
        "frames_in_split": int(len(preds)),
        "flagged_visible": denominator,
        "median_error_px": float(np.median(distances[valid])),
        "mean_error_px": float(np.mean(distances[valid])),
        "rows": rows,
    }


def compare_to_reference(preds: np.ndarray, reference: np.ndarray) -> dict:
    """How far a faster configuration moved the model's output.

    A speedup that changes the output is not a speedup. The float64 to float32
    change cannot be bit identical by construction, since upstream rounds once at
    the end and the float32 path rounds at each step, so the question is whether
    any prediction moved enough to matter. The cache change does no arithmetic
    differently and must be bit identical.
    """
    delta = np.abs(preds[:, :2] - reference[:, :2])
    per_frame = np.linalg.norm(preds[:, :2] - reference[:, :2], axis=1)
    return {
        "bit_identical": bool(np.array_equal(preds, reference)),
        "max_abs_delta_px": float(delta.max()),
        "median_abs_delta_px": float(np.median(delta)),
        "frames_moved_over_1e4_px": int(np.sum(per_frame > 1e-4)),
        "frames_moved_over_1px": int(np.sum(per_frame > 1.0)),
        "visibility_flips": int(np.sum(preds[:, 2] != reference[:, 2])),
    }


def alignment_check(
    results: dict[int, np.ndarray], samples: list[Sample], all_annotations: dict
) -> dict:
    """Is the downloaded footage frame aligned with the annotations?

    The annotations were made on a re-encoded cut of a YouTube download. If the
    footage fetched here were offset by a frame, PCK would be low for a reason
    that has nothing to do with the model. So compare each prediction against
    the annotation of its own frame and of its neighbours: if offset zero is not
    the clear winner, the footage is misaligned and the run is meaningless.
    """
    per_offset = {}
    for offset in (-2, -1, 0, 1, 2):
        distances = []
        for sample in samples:
            key = (sample.video, sample.frame + offset)
            if key not in all_annotations:
                continue
            pred = results[sample.frame]
            gx, gy = all_annotations[key]
            distances.append(float(np.hypot(pred[0] - gx, pred[1] - gy)))
        per_offset[offset] = {
            "n": len(distances),
            "median_px": float(np.median(distances)) if distances else None,
            "within_5px": (
                float(np.mean([d <= 5 for d in distances])) if distances else None
            ),
        }
    return per_offset


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="segformerpp_b0")
    parser.add_argument(
        "--channel-orders",
        default="rgb,bgr",
        help="comma separated: rgb matches the eval path, bgr matches the docstring",
    )
    parser.add_argument("--out", default=None, help="path for the JSON result")
    parser.add_argument(
        "--engines",
        default="upstream",
        help="comma separated subset of " + ",".join(ENGINES),
    )
    parser.add_argument(
        "--deterministic",
        action="store_true",
        help="pin cuDNN and cuBLAS to deterministic kernels. Slower, and only "
        "for proving that a change did or did not alter the output, since by "
        "default this GPU does not reproduce itself bit for bit",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="smoke test only: cap samples per video. Any nonzero value makes "
        "the result a subset and not the published protocol",
    )
    args = parser.parse_args()

    log_path = args.out and Path(args.out).with_suffix(".log")
    handle = open(log_path, "w", encoding="utf-8") if log_path else None

    def log(message: str) -> None:
        print(message, flush=True)
        if handle:
            handle.write(message + "\n")
            handle.flush()

    pck_fn = upstream_pck()
    log(f"cuda: {torch.cuda.is_available()}")

    if args.deterministic:
        # Must be set before the first cuBLAS handle is created.
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True
        torch.use_deterministic_algorithms(True, warn_only=True)
        log("deterministic kernels requested")

    test = build_split("test", use_invisible=False)
    if args.limit:
        capped, seen = [], defaultdict(int)
        for sample in sorted(test, key=lambda s: (s.video, s.frame)):
            if seen[sample.video] < args.limit:
                capped.append(sample)
                seen[sample.video] += 1
        test = capped
        log(f"SMOKE TEST: capped to {args.limit} samples per video, not the protocol")
    needed = frames_needed(test)
    log(f"test split: {len(test)} frames across videos {sorted(needed)}")

    # Every annotated ball position, for the alignment check only.
    all_annotations = {}
    for mode in ("val", "test"):
        for sample in build_split(mode, use_invisible=True):
            all_annotations[(sample.video, sample.frame)] = ground_truth(sample)

    by_video = defaultdict(list)
    for sample in test:
        by_video[sample.video].append(sample)

    report = {
        "model": args.model,
        "split": {
            "source": "balldetection/dataset.py class TTHQ",
            "held_out_videos": [1, 3, 10],
            "use_invisible": False,
            "n": len(test),
            "by_video": {str(v): len(s) for v, s in sorted(by_video.items())},
        },
        "config": {
            "resolution_in": [1920, 1088],
            "resolution_eval": [1920, 1080],
            "in_frames": 3,
            "precision": "fp32",
            "batch_size": 1,
            "visibility_threshold": 0.1,
            "metric": "PCK at fixed pixel tolerance, upstream implementation",
            "torch": torch.__version__,
        },
        "runs": {},
    }

    gpu_name = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"
    report["config"]["gpu"] = gpu_name

    reference_preds = None
    gts = np.asarray([ground_truth(s) for s in test])

    for engine_name in args.engines.split(","):
        engine_name = engine_name.strip()
        for channel_order in args.channel_orders.split(","):
            channel_order = channel_order.strip()
            run_key = (
                channel_order
                if engine_name == "upstream" and args.engines.strip() == "upstream"
                else f"{engine_name}/{channel_order}"
            )
            log(f"\n=== engine: {engine_name}, channel order: {channel_order} ===")

            t0 = time.perf_counter()
            predict, description = build_predictor(engine_name, args.model)
            log(f"loaded in {time.perf_counter() - t0:.2f} s: {description}")

            results: dict[int, dict[int, np.ndarray]] = {}
            run_start = time.perf_counter()
            torch.cuda.reset_peak_memory_stats()
            for video in sorted(by_video):
                path = video_path(video)
                results[video] = predict_over_video(
                    predict,
                    path,
                    by_video[video],
                    needed[video],
                    channel_order,
                    log,
                )

            preds = np.asarray([results[s.video][s.frame] for s in test])
            summary = score(preds, gts, pck_fn)
            summary["engine"] = description
            summary["wall_clock_s"] = time.perf_counter() - run_start
            summary["gpu_peak_allocated_mib"] = (
                torch.cuda.max_memory_allocated() / 1024**2
                if torch.cuda.is_available()
                else None
            )
            # Per frame predictions, so a later configuration can be compared
            # coordinate by coordinate rather than only on the aggregate.
            summary["predictions"] = [
                [s.video, s.frame, float(p[0]), float(p[1]), int(p[2])]
                for s, p in zip(test, preds)
            ]
            if channel_order == "rgb" and engine_name == "upstream":
                summary["alignment"] = {
                    str(video): alignment_check(
                        results[video], by_video[video], all_annotations
                    )
                    for video in sorted(by_video)
                }

            if reference_preds is None:
                reference_preds = preds
                summary["equivalence"] = {"is_reference": True}
            else:
                summary["equivalence"] = compare_to_reference(preds, reference_preds)

            report["runs"][run_key] = summary

            log(f"frames in split      : {summary['frames_in_split']}")
            log(f"flagged visible      : {summary['flagged_visible']}")
            log(f"median error         : {summary['median_error_px']:.2f} px")
            for row in summary["rows"]:
                log(
                    f"PCK @ {row['tolerance_px']:2d} px : {row['pck'] * 100:6.2f} %  "
                    f"({row['numerator']}/{row['denominator']}, "
                    f"95% CI [{row['ci_low'] * 100:.2f}, {row['ci_high'] * 100:.2f}])"
                )
            eq = summary["equivalence"]
            if not eq.get("is_reference"):
                log(
                    f"vs reference: max coord delta {eq['max_abs_delta_px']:.3e} px, "
                    f"bit identical {eq['bit_identical']}, "
                    f"frames moved over 1e-4 px {eq['frames_moved_over_1e4_px']}, "
                    f"visibility flips {eq['visibility_flips']}"
                )
            del predict
            torch.cuda.empty_cache()

    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
        log(f"\nwrote {args.out}")
    if handle:
        handle.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
