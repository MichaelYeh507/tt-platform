"""Rally segmentation on one clip, against what TTHQ annotates.

Reads the per frame detections `scripts/detector_off_rally.py run` recorded, the
ground truth table keypoints TTHQ ships, and produces rally spans. Nothing here
touches the database and nothing here is an evaluation.

**The comparison against `Begin` and `End` is a shape check, not a score.** The
videos on disk hold 58 boundary events against a seeded gate of 100, and a rate
computed from them would be a Phase 4 claim made without an `eval_runs` row,
without a Wilson interval and without a frozen frame set. What the comparison is
for is answering questions the code cannot answer about itself: whether the
number of spans is in the right order of magnitude, whether the boundaries land
near the annotated ones or hundreds of frames away, and which of the three
vetoes is doing the work. Offsets are printed as a median and a range because
that is what section 11 asks for and because a mean over a handful of spans is
not a summary of anything.

The calibration comes from the annotations rather than from a table detector.
TTHQ gives all 13 keypoints on a handful of frames per clip, and a broadcast
camera holds still between cuts, so each detection is calibrated from the
nearest annotated frame. That is enough for one clip, which is what Phase 2a
asks for, and it keeps the table detector out of a measurement about the ball.

Usage:
    python scripts/segment_clip.py --videos 01 03 10
"""

from __future__ import annotations

import argparse
import csv
import os
import statistics
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.detector_off_rally import read_run  # noqa: E402
from scripts.tthq_events import BEGIN, END, pair_rallies, read_events  # noqa: E402
from src.api.services import calibration as cal  # noqa: E402
from src.api.services import rally  # noqa: E402


def annotation_dir() -> Path:
    raw = os.environ.get("TTHQ_ANN_DIR")
    if not raw:
        raise SystemExit("set TTHQ_ANN_DIR")
    return Path(raw)


def read_keypoint_frames(video: str) -> dict[int, np.ndarray]:
    """Every frame where all 13 table keypoints are annotated, as (13, 2) pixels.

    A flag of 0 means the point is not labeled on that frame. Upstream uses 1
    and 2 for labeled points and this does not distinguish them: both carry a
    position, and the calibration's own reprojection residual is the check on
    whether that position is any good.
    """
    path = annotation_dir() / f"{video}_cut_keypoints.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    frames: dict[int, np.ndarray] = {}
    for row in csv.DictReader(lines[1:], delimiter=";"):
        flags = [float(row[f"{i:02d}_flag"]) for i in range(1, 14)]
        if any(flag == 0 for flag in flags):
            continue
        frames[int(row["frame"])] = np.array(
            [[float(row[f"{i:02d}_x"]), float(row[f"{i:02d}_y"])] for i in range(1, 14)]
        )
    return frames


def poses_for(video: str):
    """A camera pose per annotated keypoint frame, with its residual.

    A pose that does not fit its own keypoints is not used. The bound is 25 px
    on the two held out net top corners, which at the roughly 10 mm per pixel
    this project measured is a quarter of a metre of placement error: far too
    coarse to place a bounce, and this is not placing bounces. The vetoes ask
    whether a ray passes through a box the size of a table plus half a metre,
    and a pose good to a quarter of a metre answers that.
    """
    poses = {}
    for frame, image_xy in sorted(read_keypoint_frames(video).items()):
        try:
            pose = cal.camera_from_keypoints(image_xy)
        except cal.CalibrationError as error:
            print(f"  frame {frame}: no pose ({error})")
            continue
        if not np.isfinite(pose.net_top_residual_px) or pose.net_top_residual_px > 25.0:
            print(f"  frame {frame}: pose rejected, held out net tops reproject "
                  f"{pose.net_top_residual_px:.1f} px away")
            continue
        poses[frame] = pose
    return poses


def segment(video: str, detections: dict[int, dict], poses: dict, fps: float) -> tuple:
    """Spans for one clip, plus the per frame vetoes behind them.

    Each detection is calibrated from the nearest annotated keypoint frame,
    which is what a broadcast camera holding still between cuts allows. The
    vetoes are computed per calibration group, because a speed in metres needs
    the scale of the camera that saw it.
    """
    frames = np.array(sorted(detections), dtype=np.int64)
    points = np.array([[detections[f]["x_px"], detections[f]["y_px"]] for f in frames])
    anchors = np.array(sorted(poses), dtype=np.int64)
    nearest = anchors[np.argmin(np.abs(frames[:, None] - anchors[None, :]), axis=1)]

    in_play = np.zeros(frames.shape, dtype=bool)
    plausible = np.zeros(frames.shape, dtype=bool)
    speeds = {name: np.full(frames.shape, np.nan) for name in ("step", "path", "net")}
    for anchor in np.unique(nearest):
        selected = nearest == anchor
        pose = poses[int(anchor)]
        scale = rally.metres_per_pixel_at_table(pose)
        in_play[selected] = rally.in_play_flags(
            frames[selected], points[selected], pose, scale, fps=fps
        )
        plausible[selected] = cal.is_plausible_ball(pose, points[selected])
        step, path, net = rally.track_speeds_ms(
            frames[selected], points[selected], scale, fps=fps
        )
        speeds["step"][selected] = step
        speeds["path"][selected] = path
        speeds["net"][selected] = net

    spans = rally.spans_from_flags(frames, in_play)
    return frames, in_play, plausible, speeds, spans


def truth_spans(video: str) -> list[tuple[int, int]]:
    events = read_events(annotation_dir() / f"{video}_cut_events.csv")
    spans, _, _ = pair_rallies([(f, e) for f, e in events if e in (BEGIN, END)])
    return spans


def report(video: str, frames, in_play, plausible, speeds, spans) -> dict:
    covered = (frames.min(), frames.max())
    truth = [s for s in truth_spans(video) if s[0] >= covered[0] and s[1] <= covered[1]]
    inside = np.zeros(frames.shape, dtype=bool)
    for a, b in truth:
        inside |= (frames >= a) & (frames <= b)

    print(f"\n=== video {video}: frames {covered[0]} to {covered[1]}, "
          f"{len(frames)} detections ===")
    print(f"annotated rally spans fully inside the range: {len(truth)}")

    print("\nwhat each veto keeps, by annotated kind")
    print(f"{'':<22}{'in a rally':>16}{'outside one':>16}")
    def under(name, bound):
        values = speeds[name]
        keep = np.zeros(frames.shape, dtype=bool)
        finite = np.isfinite(values)
        keep[finite] = values[finite] <= bound
        return keep

    def over(name, bound):
        values = speeds[name]
        keep = np.zeros(frames.shape, dtype=bool)
        finite = np.isfinite(values)
        keep[finite] = values[finite] >= bound
        return keep

    for name, mask in (("detected", np.ones(frames.shape, dtype=bool)),
                       ("ray through the box", plausible),
                       ("step under max", under("step", rally.MAX_BALL_SPEED_MS)),
                       ("path under max", under("path", rally.MAX_BALL_SPEED_MS)),
                       ("net over min", over("net", rally.MIN_BALL_SPEED_MS)),
                       ("all four", in_play)):
        print(f"{name:<22}"
              f"{_rate(mask & inside, inside):>16}"
              f"{_rate(mask & ~inside, ~inside):>16}")

    gaps = _dropout_gaps(frames, in_play, truth)
    if gaps:
        ordered = sorted(gaps)
        print(f"\ndropouts inside annotated rallies: n={len(ordered)} "
              f"median {statistics.median(ordered):.0f} "
              f"p90 {ordered[int(0.9 * len(ordered))]} max {max(ordered)} frames")
        print(f"  EXIT_GAP_FRAMES is {rally.EXIT_GAP_FRAMES}; "
              f"{sum(1 for g in ordered if g >= rally.EXIT_GAP_FRAMES)} of these "
              f"would split a rally in two")

    print(f"\nspans produced: {len(spans)}, annotated: {len(truth)}")
    for span in spans:
        match = _nearest(span, truth)
        print(f"  {span.start_frame:>6} to {span.end_frame:<6} "
              f"({span.frames_total:>4} frames, "
              f"{span.frames_in_play:>4} in play)   "
              f"nearest annotated {match}")

    offsets = _boundary_offsets(spans, truth)
    if offsets:
        ordered = sorted(abs(o) for o in offsets)
        print(f"\nboundary offset, matched boundaries only: n={len(ordered)} "
              f"median {statistics.median(ordered):.0f} frames, "
              f"range {min(ordered)} to {max(ordered)}")
        print("  A shape check against TTHQ, not a recall and not a precision. "
              "No eval_runs row stands behind it.")
    return {"spans": len(spans), "truth": len(truth), "offsets": offsets}


def _rate(mask, denominator) -> str:
    total = int(np.count_nonzero(denominator))
    if not total:
        return "no frames"
    count = int(np.count_nonzero(mask))
    return f"{count}/{total} {100 * count / total:.1f}%"


def _dropout_gaps(frames, in_play, truth) -> list[int]:
    """Runs of frames with no evidence inside an annotated rally span."""
    gaps = []
    for a, b in truth:
        selected = (frames >= a) & (frames <= b)
        hits = frames[selected & in_play]
        if hits.size < 2:
            continue
        gaps += [int(d - 1) for d in np.diff(hits) if d > 1]
    return gaps


def _nearest(span, truth) -> str:
    if not truth:
        return "none annotated"
    a, b = min(truth, key=lambda s: abs(s[0] - span.start_frame))
    return (f"{a} to {b}  (start {span.start_frame - a:+d}, "
            f"end {span.end_frame - b:+d})")


def _boundary_offsets(spans, truth) -> list[int]:
    """Signed offsets for annotated boundaries a produced span landed near.

    Only boundaries with a produced span whose matching boundary is within 100
    frames are counted, and the count is printed beside the total so the
    unmatched ones are visible. This is deliberately not a recall: a recall
    needs a matching rule fixed in advance and a denominator that includes the
    boundaries nothing matched, which is Phase 4's job.

    **The matching rule that was missing is now seeded**, 2026-08-13, before any
    result existed: same kind, within 0.6 s, assigned one to one. See
    `docs/PROJECT-STATE.md`. The 100 frames here is **not** that rule and must
    not be mistaken for it. This function is a shape check on development
    footage, its window is loose on purpose so that badly placed boundaries stay
    visible rather than dropping out of the median, and nothing it prints is a
    rate.
    """
    offsets = []
    for a, b in truth:
        starts = [s.start_frame - a for s in spans if abs(s.start_frame - a) <= 100]
        ends = [s.end_frame - b for s in spans if abs(s.end_frame - b) <= 100]
        if starts:
            offsets.append(min(starts, key=abs))
        if ends:
            offsets.append(min(ends, key=abs))
    return offsets


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--videos", nargs="+", default=["01", "03", "10"])
    parser.add_argument("--runs", default=None,
                        help="directory of recorded detections, "
                             "default backend/corpus/off_rally")
    args = parser.parse_args()

    runs = Path(args.runs) if args.runs else \
        Path(__file__).resolve().parents[1] / "corpus" / "off_rally"

    for video in args.videos:
        detections = read_run(runs / f"{video}.csv")
        if not detections:
            print(f"\n=== video {video}: nothing recorded yet ===")
            continue
        poses = poses_for(video)
        if not poses:
            print(f"\n=== video {video}: no usable calibration ===")
            continue
        report(video, *segment(video, detections, poses, frame_rate(video)))
    return 0


def frame_rate(video: str) -> float:
    """Frames per second, read from the media rather than assumed.

    Not a formality. The clips on disk are not all the same rate: 01 and 10 are
    50 fps and 03 is 30, and every speed veto divides by this. Assuming 50 makes
    every speed on video 03 1.67x too large, which is a veto refusing real
    rally frames for a reason that is not in the footage.
    """
    import cv2

    raw = os.environ.get("TTHQ_VIDEO_DIR")
    if not raw:
        raise SystemExit("set TTHQ_VIDEO_DIR")
    capture = cv2.VideoCapture(str(Path(raw) / f"{video}_head.mp4"))
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS))
    finally:
        capture.release()
    if not np.isfinite(fps) or fps <= 0:
        raise SystemExit(f"video {video} reports no frame rate")
    return fps


if __name__ == "__main__":
    sys.exit(main())
