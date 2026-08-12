"""Run the Phase 2a pipeline over one clip, through the real job queue.

Enqueues `detect`, `rally`, `uplift` and `bounce` for one video and claims each
one with `runner.run_one`, so every job goes through the same claim, heartbeat,
lease and `finish` path a worker uses. Nothing here shortcuts the queue: a run
that succeeds here is a run the worker can do.

The order is the schema's. `rallies` has to exist before a trajectory can
reference it and a trajectory before its bounces can be found, and the jobs are
claimed oldest first, so enqueueing in order is what sequences them.

The table keypoints come from the TTHQ annotations rather than from a table
detector, and the job config records that in `keypoint_source`. On one clip the
ground truth is available and using it keeps a result about the ball from
carrying a second model's errors. Phase 2b needs a detector for this and does
not have one yet.

Usage:
    python scripts/run_2a.py --video 10 --start 0 --end 300
    python scripts/run_2a.py --video 10 --skip-detect      # reuse the last one
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db import connect, require_database_url  # noqa: E402
from src.worker import runner  # noqa: E402

KINDS = ("detect", "rally", "uplift", "bounce")


def keypoints_for(video: str, start: int = 0,
                  end: int | None = None) -> tuple[list, int]:
    """The fully annotated set of 13 table keypoints nearest the clip, and its frame.

    One set per clip. The table does not move within a shot, and upstream
    reduces a whole shot's keypoint detections to a single set for the same
    reason: they are repeated measurements of one thing.

    **Nearest the middle of the range, not the first in the file.** A broadcast
    cuts between cameras, so a keypoint set annotated 30 seconds away can be a
    different camera entirely, and every metre this pipeline produces would then
    be measured through the wrong one. TTHQ annotates a handful of frames per
    clip, roughly one per shot, so picking the closest is picking the shot.
    """
    raw = os.environ.get("TTHQ_ANN_DIR")
    if not raw:
        raise SystemExit("set TTHQ_ANN_DIR")
    path = Path(raw) / f"{video}_cut_keypoints.csv"
    lines = path.read_text(encoding="utf-8").splitlines()

    annotated: list[tuple[int, list]] = []
    for row in csv.DictReader(lines[1:], delimiter=";"):
        flags = [float(row[f"{i:02d}_flag"]) for i in range(1, 14)]
        if any(flag == 0 for flag in flags):
            continue
        annotated.append((
            int(row["frame"]),
            [[float(row[f"{i:02d}_x"]), float(row[f"{i:02d}_y"])] for i in range(1, 14)],
        ))
    if not annotated:
        raise SystemExit(
            f"video {video} has no frame with all 13 table keypoints annotated"
        )

    middle = start if end is None else (start + end) / 2
    frame, points = min(annotated, key=lambda row: abs(row[0] - middle))
    return points, frame


def video_id(source_ref: str) -> str:
    with connect() as conn:
        row = conn.execute("select id from videos where source_ref = %s",
                           (source_ref,)).fetchone()
    if row is None:
        raise SystemExit(
            f"no video row for {source_ref!r}. Run `python fetch.py` first."
        )
    return row[0]


def enqueue(video_uuid, kind: str, config: dict) -> str:
    with connect() as conn:
        row = conn.execute(
            "insert into jobs (video_id, kind, config) values (%s, %s, %s) "
            "returning id",
            (video_uuid, kind, json.dumps(config)),
        ).fetchone()
        conn.commit()
    return row[0]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True, help="source_ref, e.g. 10")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--end", type=int, default=None)
    parser.add_argument("--skip-detect", action="store_true",
                        help="reuse the video's most recent succeeded detect job")
    parser.add_argument("--kinds", nargs="+", default=None,
                        help="run only these kinds, in this order")
    parser.add_argument("--check-only", action="store_true",
                        help="run nothing, just compare existing rows to TTHQ")
    args = parser.parse_args()

    require_database_url()
    uuid = video_id(args.video)
    if args.check_only:
        _summarise(uuid)
        crosscheck(args.video, uuid)
        return 0
    keypoints, keypoint_frame = keypoints_for(args.video, args.start, args.end)
    print(f"video {args.video} is {uuid}")
    print(f"keypoints from annotated frame {keypoint_frame}")

    kinds = list(args.kinds) if args.kinds else [
        k for k in KINDS if not (args.skip_detect and k == "detect")
    ]

    shared = {
        "keypoints": keypoints,
        "keypoint_source": f"tthq {args.video}_cut_keypoints.csv frame {keypoint_frame}",
    }
    configs = {
        "detect": {"start_frame": args.start,
                   **({"end_frame": args.end} if args.end is not None else {})},
        "rally": {**shared, "start_frame": args.start,
                  **({"end_frame": args.end} if args.end is not None else {})},
        "uplift": shared,
        "bounce": {},
    }

    from src.worker import handlers  # noqa: F401  registers the handlers

    worker = runner.worker_identity()
    for kind in kinds:
        job_id = enqueue(uuid, kind, configs[kind])
        print(f"\n--- {kind} {job_id} ---", flush=True)
        with connect() as conn:
            ran = runner.run_one(conn, worker, kinds=[kind])
        if not ran:
            print(f"  nothing claimed for {kind}, which should not happen")
            return 1
        with connect() as conn:
            row = conn.execute(
                "select status, wall_clock_s, compute_s, compute_p50_ms, error "
                "from jobs where id = %s", (job_id,)
            ).fetchone()
        status, wall, compute, p50, error = row
        print(f"  status {status}  wall_clock_s {wall}  compute_s {compute}  "
              f"compute_p50_ms {p50}")
        if status != "succeeded":
            print(f"\n{error}")
            return 1

    _summarise(uuid)
    crosscheck(args.video, uuid)
    return 0


def crosscheck(video: str, uuid) -> None:
    """Compare the rows produced against what TTHQ annotates for the same frames.

    **A shape check, not a score, and the distinction is the whole point.** The
    clips on disk hold 58 rally boundary events against a seeded gate of 100, so
    a rate computed here would be a Phase 4 claim made without an `eval_runs`
    row, without a Wilson interval and without a frozen frame set. What this is
    for is the questions the pipeline cannot answer about itself: whether a
    produced rally lands anywhere near an annotated one, and when a bounce is
    missed, what the reconstruction was doing at that frame.

    That last column is the useful one. `bounce.CONTACT_TOLERANCE_M` refuses a
    contact whose fitted branches meet more than one ball diameter off the
    surface, so a missed bounce is either a bounce that was not there or a
    trajectory whose heights drifted. Printing the reconstructed height at the
    annotated frame says which, and it is a property of the trajectory rather
    than a judgement about the annotation.
    """
    import numpy as np

    from scripts.tthq_events import read_events

    events = read_events(Path(os.environ["TTHQ_ANN_DIR"]) / f"{video}_cut_events.csv")
    with connect() as conn:
        rallies = conn.execute(
            "select r.id, r.start_frame, r.end_frame, t.points from rallies r "
            "left join trajectories t on t.rally_id = r.id "
            "where r.video_id = %s order by r.start_frame", (uuid,)
        ).fetchall()

    print("\n=== against the TTHQ annotations, as a shape check ===")
    print("Not a recall and not a precision. No eval_runs row stands behind any "
          "of it.")
    matched = total = 0
    for rally_id, start, end, points in rallies:
        with connect() as conn:
            ours = [int(r[0]) for r in conn.execute(
                "select frame_idx from bounces where rally_id = %s order by frame_idx",
                (rally_id,)).fetchall()]
        annotated = [f for f, e in events if e == "Bounce" and start <= f <= end]
        begins = [f for f, e in events if e == "Begin" and start - 60 <= f <= end]
        ends = [f for f, e in events if e == "End" and start <= f <= end + 60]

        print(f"\nrally {start} to {end}")
        if begins:
            print(f"  start offset {start - begins[0]:+d} frames "
                  f"against Begin {begins[0]}")
        if ends:
            print(f"  end offset   {end - ends[0]:+d} frames against End {ends[0]}")

        heights = {}
        if points:
            frames = np.array([p["frame"] for p in points])
            z = np.array([p["z"] for p in points])
            heights = dict(zip(frames.tolist(), z.tolist()))

        for frame in annotated:
            total += 1
            near = [f for f in ours if abs(f - frame) <= 3]
            if near:
                matched += 1
                print(f"  bounce {frame}: found at {near[0]} "
                      f"({near[0] - frame:+d} frames)")
            else:
                window = [heights[f] for f in range(frame - 2, frame + 3)
                          if f in heights]
                where = (f"reconstructed height {min(window):+.3f} m at its lowest"
                         if window else "no trajectory samples there")
                print(f"  bounce {frame}: not found, {where}")
        spurious = [f for f in ours
                    if not any(abs(f - a) <= 3 for a in annotated)]
        for frame in spurious:
            print(f"  bounce at {frame} has no annotated bounce within 3 frames")

    if total:
        print(f"\n{matched} of {total} annotated bounces inside the produced "
              f"rallies were found. Denominator is annotated bounces in these "
              f"spans, on these clips, and nothing else.")


def _summarise(uuid) -> None:
    """What the clip produced, as rows, which is what Phase 2a asks for."""
    with connect() as conn:
        rallies = conn.execute(
            "select id, start_frame, end_frame from rallies where video_id = %s "
            "order by start_frame", (uuid,)
        ).fetchall()
        counts = conn.execute(
            "select (select count(*) from trajectories t join rallies r "
            "        on r.id = t.rally_id where r.video_id = %s),"
            "       (select count(*) from bounces b join rallies r "
            "        on r.id = b.rally_id where r.video_id = %s)",
            (uuid, uuid),
        ).fetchone()

    print(f"\n=== rows for this video ===")
    print(f"rallies {len(rallies)}, trajectories {counts[0]}, bounces {counts[1]}")
    with connect() as conn:
        for rally_id, start, end in rallies:
            bounces = conn.execute(
                "select frame_idx, x_m, y_m, side from bounces where rally_id = %s "
                "order by frame_idx", (rally_id,)
            ).fetchall()
            print(f"  rally {start} to {end}: {len(bounces)} bounces")
            for frame_idx, x_m, y_m, side in bounces:
                print(f"    frame {frame_idx:>6}  "
                      f"({float(x_m):+.3f}, {float(y_m):+.3f}) m  {side}")


if __name__ == "__main__":
    sys.exit(main())
