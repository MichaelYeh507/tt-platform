"""What the ball detector does on footage that is not a rally.

Rally segmentation is about to be designed on top of detector behaviour, and
nothing has ever measured that behaviour outside a rally. Rallies are 10.7
percent of annotated broadcast footage; the other 89.3 percent is replays, crowd
shots, serve preparation and dead time, and no figure exists for what the
detector reports there. A threshold designed without that figure is a guess.

Two modes, deliberately separate, because one costs GPU minutes per hundred
frames and the other is arithmetic over a CSV:

    python scripts/detector_off_rally.py run --video 01 --end 7850
    python scripts/detector_off_rally.py report

`run` writes one row per triplet to `corpus/off_rally/<video>.csv` and appends as
it goes, so a run that is interrupted still leaves a usable sample with its own
denominator. `report` reads whatever is there, labels each frame from the TTHQ
event annotations, and prints the comparison.

Three things this records that the `detect` handler does not.

  * **The peak heatmap activation.** Upstream's visibility flag is 1 for every
    input, always, so it cannot say whether the detector found anything. See
    `BallDetectorEngine.predict_triplet_with_peak`. The peak is the quantity the
    flag was supposed to be.

  * **Power state at the start of the run.** Inference on this machine is 2.8x
    slower on battery, measured. No timing from this script may be quoted as a
    throughput figure at all, and the sidecar JSON records the state so a reader
    can see why rather than having to trust a habit.

  * **Nothing in the database.** These runs are a measurement of the detector,
    not a pipeline job, and a `detections` row implies a `jobs` row that implies
    a real run. Rows come later, from the handler.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.tthq_events import BEGIN, END, pair_rallies, read_events  # noqa: E402

FLUSH_ROWS = 100
FIELDS = ("frame_idx", "x_px", "y_px", "upstream_flag", "peak")

# `Begin SloMo` and `Begin Cut` mark replays and camera cuts. They are not rally
# boundaries, which is why `tthq_events.py` excludes them, but they are exactly
# the footage this script exists to characterise, so here they are read.
REPLAY = ("Begin SloMo", "End SloMo")
CUT = ("Begin Cut", "End Cut")


def default_out_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "corpus" / "off_rally"


def video_path(video: str) -> Path:
    raw = os.environ.get("TTHQ_VIDEO_DIR")
    if not raw:
        raise SystemExit("set TTHQ_VIDEO_DIR")
    path = Path(raw) / f"{video}_head.mp4"
    if not path.is_file():
        raise SystemExit(f"no such file: {path}")
    return path


def annotation_path(video: str) -> Path:
    raw = os.environ.get("TTHQ_ANN_DIR")
    if not raw:
        raise SystemExit("set TTHQ_ANN_DIR")
    return Path(raw) / f"{video}_cut_events.csv"


def battery_status() -> str:
    """`discharging`, `on_ac`, or `unknown`, from WMI.

    `Win32_Battery.BatteryStatus` is 1 while discharging and 2 while on mains.
    A machine with no battery returns nothing, which is `on_ac` for the purpose
    this is recorded for.
    """
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Battery).BatteryStatus"],
            capture_output=True, text=True, timeout=30,
        ).stdout.strip()
    except Exception:
        return "unknown"
    if not out:
        return "on_ac"
    return {"1": "discharging", "2": "on_ac"}.get(out.splitlines()[0].strip(), f"code_{out}")


# ---------------------------------------------------------------- run mode


def run(video: str, start: int, end: int | None, model: str, out_dir: Path) -> int:
    import cv2

    from src.engines.ball_detector import BallDetectorEngine

    path = video_path(video)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"{video}.csv"
    meta_path = out_dir / f"{video}.json"

    done = set(read_run(csv_path))
    handle = csv_path.open("a", newline="", encoding="utf-8")
    writer = csv.writer(handle)
    if not done:
        writer.writerow(FIELDS)

    engine = BallDetectorEngine(model_name=model)
    power = battery_status()
    print(f"{video}: {path.name}, model {model}, power {power}, "
          f"{len(done)} frames already recorded")

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise SystemExit(f"could not open {path}")
    if start:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start)

    window: deque = deque(maxlen=3)
    keys: deque = deque(maxlen=3)
    index = start
    written = 0
    pending = 0
    t0 = time.perf_counter()
    try:
        while end is None or index <= end:
            ok, frame = cap.read()
            if not ok:
                break
            window.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            keys.append((video, index))
            index += 1
            if len(window) < 3:
                continue
            centre = index - 2
            if centre in done:
                continue

            position, peak = engine.predict_triplet_with_peak(list(window), list(keys))
            writer.writerow([centre, round(float(position[0]), 3),
                             round(float(position[1]), 3), int(position[2]),
                             round(peak, 6)])
            written += 1
            pending += 1
            if pending >= FLUSH_ROWS:
                handle.flush()
                pending = 0
                elapsed = time.perf_counter() - t0
                print(f"  frame {centre}, {written} written, "
                      f"{elapsed / written:.3f} s/frame (power {power}, not a "
                      f"throughput figure)", flush=True)
    finally:
        handle.flush()
        handle.close()
        cap.release()

    meta_path.write_text(json.dumps({
        "video": video,
        "media": path.name,
        "engine": engine.describe(),
        "start_frame": start,
        "end_frame": end,
        "frames_written_this_run": written,
        "power_at_start": power,
        "wall_clock_s": round(time.perf_counter() - t0, 3),
        "note": "wall clock is recorded for the record, not as a throughput "
                "figure. Power state above decides whether it means anything.",
    }, indent=2) + "\n", encoding="utf-8")
    print(f"{video}: {written} frames written to {csv_path}")
    return 0


def read_run(csv_path: Path) -> dict[int, dict]:
    """Every recorded frame, keyed by frame index. Missing file reads as empty."""
    if not csv_path.is_file():
        return {}
    rows: dict[int, dict] = {}
    with csv_path.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("frame_idx") in (None, "frame_idx"):
                continue
            rows[int(row["frame_idx"])] = {
                "x_px": float(row["x_px"]),
                "y_px": float(row["y_px"]),
                "upstream_flag": int(row["upstream_flag"]),
                "peak": float(row["peak"]),
            }
    return rows


# ------------------------------------------------------------- report mode


def label_frames(video: str, frames) -> dict[int, str]:
    """Label each frame `rally`, `replay`, `cut` or `other` from the annotations.

    A rally frame is one inside a paired Begin/End span. Replay and cut spans
    come from the SloMo and Cut event pairs, which the rally counting script
    excludes by design and which are the most interesting part of the other 89
    percent. Everything else is `other`: serve preparation, crowd, dead time.

    An unpaired Begin or End is not extrapolated to the end of the clip. A span
    whose other half was never annotated is not a span, and inventing one would
    put footage of unknown kind into whichever bucket the guess picked.
    """
    events = read_events(annotation_path(video))
    spans = {
        "rally": pair_rallies([(f, e) for f, e in events if e in (BEGIN, END)])[0],
        "replay": _pair(events, *REPLAY),
        "cut": _pair(events, *CUT),
    }
    labels = {f: "other" for f in frames}
    # Rally last, so a rally inside a cut span reads as a rally. Replays are
    # scored before cuts for the same reason: the narrower kind wins.
    for kind in ("cut", "replay", "rally"):
        for a, b in spans[kind]:
            for f in range(a, b + 1):
                if f in labels:
                    labels[f] = kind
    return labels


def _pair(events, begin: str, end: str) -> list[tuple[int, int]]:
    spans, open_at = [], None
    for frame, event in events:
        if event == begin:
            open_at = frame
        elif event == end and open_at is not None:
            spans.append((open_at, frame))
            open_at = None
    return spans


def describe(name: str, peaks: list[float], thresholds) -> dict:
    ordered = sorted(peaks)
    n = len(ordered)
    row = {"kind": name, "n": n}
    if n:
        row.update({
            "p05": ordered[int(0.05 * n)],
            "p50": statistics.median(ordered),
            "p95": ordered[min(n - 1, int(0.95 * n))],
            "max": ordered[-1],
        })
        for t in thresholds:
            row[f"ge_{t}"] = sum(1 for p in ordered if p >= t)
    return row


def report(videos, out_dir: Path, thresholds) -> int:
    from src.eval.wilson import wilson

    grand: dict[str, list[float]] = {}
    for video in videos:
        rows = read_run(out_dir / f"{video}.csv")
        if not rows:
            print(f"{video}: nothing recorded yet")
            continue
        labels = label_frames(video, rows)
        pools: dict[str, list[float]] = {}
        for frame, row in rows.items():
            pools.setdefault(labels[frame], []).append(row["peak"])
            grand.setdefault(labels[frame], []).append(row["peak"])

        flags = {row["upstream_flag"] for row in rows.values()}
        print(f"\n=== video {video}: {len(rows)} frames "
              f"{min(rows)} to {max(rows)} ===")
        print(f"upstream visibility flag values present: {sorted(flags)}")
        _print_table(pools, thresholds)

    if len(videos) > 1 and grand:
        print("\n=== pooled ===")
        _print_table(grand, thresholds)

    if grand.get("rally") and any(grand.get(k) for k in ("replay", "cut", "other")):
        print("\nfire rate by threshold, with Wilson intervals")
        header = f"{'threshold':>10}{'in rally':>26}{'outside a rally':>26}"
        print(header)
        outside = [p for k, v in grand.items() if k != "rally" for p in v]
        inside = grand["rally"]
        for t in thresholds:
            a = wilson(sum(1 for p in inside if p >= t), len(inside))
            b = wilson(sum(1 for p in outside if p >= t), len(outside))
            left = f"{a.numerator}/{a.denominator} {a.point:.3f} [{a.low:.3f},{a.high:.3f}]"
            right = f"{b.numerator}/{b.denominator} {b.point:.3f} [{b.low:.3f},{b.high:.3f}]"
            print(f"{t:>10}{left:>26}{right:>26}")
        print("\nThese are rates over the frames recorded here, on three head "
              "clips. They are not an eval_runs row and they are not a claim "
              "about the corpus.")
    return 0


def _print_table(pools: dict[str, list[float]], thresholds) -> None:
    cols = f"{'kind':<8}{'n':>7}{'p05':>9}{'p50':>9}{'p95':>9}{'max':>9}"
    cols += "".join(f"{'>=' + str(t):>12}" for t in thresholds)
    print(cols)
    for kind in ("rally", "replay", "cut", "other"):
        if not pools.get(kind):
            continue
        row = describe(kind, pools[kind], thresholds)
        line = (f"{kind:<8}{row['n']:>7}{row['p05']:>9.4f}{row['p50']:>9.4f}"
                f"{row['p95']:>9.4f}{row['max']:>9.4f}")
        for t in thresholds:
            count = row[f"ge_{t}"]
            cell = f"{count} ({100 * count / row['n']:.1f}%)"
            line += f"{cell:>12}"
        print(line)


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)

    runner = sub.add_parser("run")
    runner.add_argument("--video", required=True)
    runner.add_argument("--start", type=int, default=0)
    runner.add_argument("--end", type=int, default=None)
    runner.add_argument("--model", default="segformerpp_b0")
    runner.add_argument("--out", default=None)

    reporter = sub.add_parser("report")
    reporter.add_argument("--videos", nargs="+", default=["01", "03", "10"])
    reporter.add_argument("--out", default=None)
    reporter.add_argument("--thresholds", nargs="+", type=float,
                          default=[0.1, 0.3, 0.5, 0.7])

    args = parser.parse_args()
    out_dir = Path(args.out) if args.out else default_out_dir()
    if args.mode == "run":
        return run(args.video, args.start, args.end, args.model, out_dir)
    return report(args.videos, out_dir, args.thresholds)


if __name__ == "__main__":
    sys.exit(main())
