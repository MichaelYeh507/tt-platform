"""What do the mislocalized frames have in common.

PCK is a threshold count, so it hides the shape of the error entirely. The
reproduction run has a median error of 1.12 px and a mean of 31.81 px, which is
a bimodal distribution reported as one number. A trajectory fit in Phase 2 will
be far more sensitive to the tail than to the median, so the tail gets looked at
now rather than after a fit starts producing bad curves.

Every hypothesis below is checked against the annotations, which carry more than
the ball centre: `blur min` and `blur max` bound the motion blur streak, and 13
table keypoints per frame give the table geometry. Nothing here infers a cause
from a single example. If a hypothesis does not separate the groups, it is
reported as not separating them.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from tthq_split import VIDEO_NAMES, ADDITIONAL_VIDEO_NAMES  # noqa: E402

OUTLIER_PX = 20.0  # the largest tolerance the upstream evaluation reports
FRAME_W, FRAME_H = 1920, 1080


def load_annotations(ann_dir: Path) -> dict:
    """Every annotated frame, with blur endpoints and table keypoints."""
    out = {}
    for name in VIDEO_NAMES + ADDITIONAL_VIDEO_NAMES:
        path = ann_dir / f"{name}_cut_keypoints.csv"
        if not path.exists():
            continue
        df = pd.read_csv(path, sep=";", header=1)
        for _, row in df.iterrows():
            key = (int(name), int(row["frame"]))
            blur = None
            if row["blur min_flag"] != 0 and row["blur max_flag"] != 0:
                blur = (
                    float(row["blur min_x"]),
                    float(row["blur min_y"]),
                    float(row["blur max_x"]),
                    float(row["blur max_y"]),
                )
            table = [
                (float(row[f"{i:02d}_x"]), float(row[f"{i:02d}_y"]))
                for i in range(1, 14)
                if row[f"{i:02d}_flag"] == 2
            ]
            out[key] = {
                "ball": (float(row["ball center_x"]), float(row["ball center_y"])),
                "ball_flag": int(row["ball center_flag"]),
                "blur": blur,
                "table": table,
            }
    return out


def blur_length(record) -> float | None:
    """Length of the annotated motion blur streak, in pixels.

    The annotators marked the two ends of the streak the ball leaves in a frame.
    A long streak means the ball moved far during the exposure, which is the
    direct measure of motion blur rather than a proxy for it.
    """
    if record["blur"] is None:
        return None
    x0, y0, x1, y1 = record["blur"]
    if (x0, y0) == (0.0, 0.0) or (x1, y1) == (0.0, 0.0):
        return None
    return float(np.hypot(x1 - x0, y1 - y0))


def nearest_table_keypoint(point, record) -> float | None:
    if not record["table"]:
        return None
    pts = np.asarray(record["table"])
    return float(np.min(np.linalg.norm(pts - np.asarray(point), axis=1)))


def describe(values, label: str) -> str:
    clean = [v for v in values if v is not None]
    if not clean:
        return f"{label:<34} no data"
    arr = np.asarray(clean, dtype=float)
    return (
        f"{label:<34} n={len(arr):<5} median={np.median(arr):8.2f} "
        f"mean={arr.mean():8.2f} p90={np.percentile(arr, 90):8.2f}"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", required=True, help="equivalence JSON")
    parser.add_argument("--run", default="upstream/rgb", help="run key inside it")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    handle = open(args.out, "w", encoding="utf-8") if args.out else None

    def log(message: str = "") -> None:
        print(message, flush=True)
        if handle:
            handle.write(message + "\n")
            handle.flush()

    report = json.loads(Path(args.predictions).read_text(encoding="utf-8"))
    runs = report["runs"]
    key = args.run if args.run in runs else next(iter(runs))
    predictions = runs[key]["predictions"]
    log(f"run: {key}, {len(predictions)} predictions")

    ann_dir = Path(os.environ["TTHQ_ANN_DIR"])
    annotations = load_annotations(ann_dir)

    rows = []
    for video, frame, px, py, vis in predictions:
        record = annotations[(video, frame)]
        gx, gy = record["ball"]
        error = float(np.hypot(px - gx, py - gy))

        # Did the prediction land on the ball as it was in a nearby frame? That
        # is temporal lock-on, and it is a different failure from a random miss.
        temporal = {}
        for offset in (-5, -4, -3, -2, -1, 1, 2, 3, 4, 5):
            other = annotations.get((video, frame + offset))
            if other is None or other["ball_flag"] == 0:
                continue
            ox, oy = other["ball"]
            temporal[offset] = float(np.hypot(px - ox, py - oy))

        # Ball speed, from where it was one frame either side.
        speed = None
        before = annotations.get((video, frame - 1))
        after = annotations.get((video, frame + 1))
        if before and after and before["ball_flag"] and after["ball_flag"]:
            bx, by = before["ball"]
            ax, ay = after["ball"]
            speed = float(np.hypot(ax - bx, ay - by) / 2.0)

        rows.append(
            {
                "video": video,
                "frame": frame,
                "error": error,
                "outlier": error > OUTLIER_PX,
                "blur": blur_length(record),
                "speed": speed,
                "gt_x": gx,
                "gt_y": gy,
                "edge_dist": float(min(gx, gy, FRAME_W - gx, FRAME_H - gy)),
                "pred_to_table": nearest_table_keypoint((px, py), record),
                "gt_to_table": nearest_table_keypoint((gx, gy), record),
                "temporal_min": min(temporal.values()) if temporal else None,
                "n_table_kp": len(record["table"]),
            }
        )

    outliers = [r for r in rows if r["outlier"]]
    inliers = [r for r in rows if not r["outlier"]]

    log()
    log("=== error distribution ===")
    errors = np.asarray([r["error"] for r in rows])
    for pct in (50, 75, 90, 95, 99):
        log(f"  p{pct:<3} {np.percentile(errors, pct):10.2f} px")
    log(f"  mean {errors.mean():10.2f} px")
    log(f"  max  {errors.max():10.2f} px")
    log()
    for lo, hi in [(0, 2), (2, 5), (5, 10), (10, 20), (20, 100), (100, 1e9)]:
        n = int(np.sum((errors >= lo) & (errors < hi)))
        label = f"{lo} to {hi} px" if hi < 1e9 else f"over {lo} px"
        log(f"  {label:<16} {n:4d} of {len(errors)}  ({n / len(errors) * 100:5.2f} %)")

    log()
    log(f"=== {len(outliers)} outliers over {OUTLIER_PX:.0f} px, "
        f"of {len(rows)} frames ===")
    log()
    log("by video, against that video's share of the split:")
    out_by_video = Counter(r["video"] for r in outliers)
    all_by_video = Counter(r["video"] for r in rows)
    for video in sorted(all_by_video):
        n_out, n_all = out_by_video[video], all_by_video[video]
        log(f"  video {video:02d}: {n_out:3d} of {n_all:3d}  "
            f"({n_out / n_all * 100:5.2f} % of that video)")

    log()
    log("hypothesis checks, outliers against the rest:")
    for field, label in [
        ("blur", "motion blur streak, px"),
        ("speed", "ball speed, px per frame"),
        ("edge_dist", "distance to frame edge, px"),
        ("gt_to_table", "ball to nearest table keypoint"),
        ("pred_to_table", "prediction to nearest table keypoint"),
        ("n_table_kp", "visible table keypoints"),
    ]:
        log(f"  {label}")
        log("    " + describe([r[field] for r in outliers], "outliers"))
        log("    " + describe([r[field] for r in inliers], "rest"))

    log()
    log("temporal lock-on: did the prediction land on the ball's position in a")
    log("neighbouring frame rather than this one")
    for group, name in ((outliers, "outliers"), (inliers, "rest")):
        have = [r for r in group if r["temporal_min"] is not None]
        if not have:
            log(f"  {name}: no neighbours annotated")
            continue
        for tol in (5, 20):
            hit = sum(1 for r in have if r["temporal_min"] <= tol)
            log(f"  {name}: within {tol:2d} px of a neighbouring frame's ball: "
                f"{hit} of {len(have)}  ({hit / len(have) * 100:5.1f} %)")

    log()
    log("clustering: are outliers consecutive, or scattered")
    by_video_frames = {}
    for r in outliers:
        by_video_frames.setdefault(r["video"], []).append(r["frame"])
    runs_found = []
    for video, frames in by_video_frames.items():
        frames.sort()
        current = [frames[0]]
        for f in frames[1:]:
            if f - current[-1] <= 3:
                current.append(f)
            else:
                runs_found.append((video, current))
                current = [f]
        runs_found.append((video, current))
    sizes = Counter(len(c) for c in [c for _, c in runs_found])
    log(f"  {len(runs_found)} clusters, sizes: {dict(sorted(sizes.items()))}")
    log("  (frames within 3 of each other counted as one cluster)")
    for video, cluster in sorted(runs_found, key=lambda x: -len(x[1]))[:8]:
        log(f"    video {video:02d}: frames {cluster}")

    log()
    log("the ten worst frames:")
    for r in sorted(rows, key=lambda r: -r["error"])[:10]:
        log(f"  video {r['video']:02d} frame {r['frame']:6d}  "
            f"error {r['error']:8.1f} px  "
            f"blur {r['blur'] if r['blur'] is None else round(r['blur'], 1)}  "
            f"speed {r['speed'] if r['speed'] is None else round(r['speed'], 1)}  "
            f"pred to table {r['pred_to_table'] if r['pred_to_table'] is None else round(r['pred_to_table'], 1)}")

    if handle:
        handle.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
