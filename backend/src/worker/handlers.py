"""Job handlers. Five now: `detect`, `rally`, `uplift`, `bounce` and `pose`.

`detect` shipped in Phase 1, because that phase's exit condition is a job
running end to end and writing rows. The next three are Phase 2a's exit
condition, which asks for one clip to produce rallies, bounces in table
coordinates and 3D trajectories, and they are in that order for a reason the
schema enforces: `trajectories.rally_id` and `bounces.rally_id` are `not null`,
so nothing downstream of segmentation can be written until a rally row exists.
`pose` was added 2026-08-15 with migration 0006, after the owner chose the
torchvision engine; it writes model output only and nothing derived from it.

The remaining kinds in the `jobs` check constraint are still deliberately not
stubbed. A registered handler that silently does nothing would let a job succeed
without producing anything, and a succeeded job with no rows is worse than a
failed one because nothing looks wrong.

**Every handler reads its inputs on one connection, computes, and writes on
another.** That is not style. A handler that holds a connection across minutes
of inference has it reaped by the session pooler, which cost a whole job on
2026-08-12; see `_write` and `docs/PROJECT-STATE.md`.
"""

from __future__ import annotations

import json
import math
import os
import time
from collections import deque
from pathlib import Path
from typing import Optional

import numpy as np

from src.db import connect
from src.worker.registry import register

BATCH_ROWS = 500


def _video_dir() -> Path:
    raw = os.environ.get("TTHQ_VIDEO_DIR")
    if not raw:
        raise RuntimeError(
            "TTHQ_VIDEO_DIR is not set, so there is no corpus to read. "
            "Rebuild one with `python fetch.py --split test`."
        )
    return Path(raw)


def _source_ref(job_id: str) -> tuple[str, Optional[int]]:
    with connect() as conn:
        row = conn.execute(
            "select v.source_ref, v.frame_count from jobs j "
            "join videos v on v.id = j.video_id where j.id = %s",
            (job_id,),
        ).fetchone()
    if row is None:
        raise RuntimeError(f"job {job_id} has no video")
    return row[0], row[1]


@register("detect")
def detect(job: dict) -> dict:
    """Run ball detection over a video and write one detections row per frame.

    Config, all optional:
        start_frame, end_frame   frame range, defaults to the whole file
        model_name               overrides the job column, which overrides the env

    Triplet t is (t-1, t, t+1), so the first and last frames of the range produce
    no detection. They are skipped rather than padded: a detection at a frame the
    model never saw a full triplet for is a fabricated row.
    """
    import cv2

    from src.engines.ball_detector import PEAK_THRESHOLD, BallDetectorEngine

    config = job.get("config") or {}
    source_ref, _ = _source_ref(job["id"])

    # Through media.py, never corpus.resolve. A `source_ref` is not always a
    # manifest key: a `--range` fetch produces `301@1200-1800`, which names its
    # own file and has no manifest entry, and `corpus.resolve` raises KeyError on
    # it. That is what this handler did until 2026-08-14, so no range fetched
    # source could be detected through the queue at all, and 2 of Phase 4's 5
    # examined extents are range fetches. CLAUDE.md already required this route.
    from src.api.services.media import resolve_source

    path = resolve_source(source_ref, _video_dir())
    if path is None:
        raise RuntimeError(
            f"no local media for {source_ref!r}. Rebuild it with `python fetch.py`."
        )

    model_name = (
        config.get("model_name")
        or job.get("model_name")
        or os.environ.get("MODEL_NAME")
        or "segformerpp_b0"
    )
    engine = BallDetectorEngine(model_name=model_name)

    start = int(config.get("start_frame", 0))
    end = config.get("end_frame")
    end = int(end) if end is not None else None

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"could not open {path}")
    if start:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start)

    window: deque = deque(maxlen=3)
    keys: deque = deque(maxlen=3)
    rows: list[tuple] = []
    index = start
    # Inference only. Excludes video decode, the write and connection setup,
    # which is the whole point: wall_clock_s already covers those and a compute
    # figure that quietly includes them is not comparable across machines or
    # regions.
    #
    # Kept per call rather than summed, because the sum alone cannot tell 299
    # triplets at 265 ms from 298 at 265 ms and one at 94 seconds. See
    # migration 0003. One float per triplet; a ten minute clip holds 30,000 of
    # them, well under a megabyte.
    call_s: list[float] = []

    try:
        while end is None or index <= end:
            ok, frame = cap.read()
            if not ok:
                break
            window.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            keys.append((source_ref, index))
            index += 1
            if len(window) < 3:
                continue

            _t0 = time.perf_counter()
            position, peak = engine.predict_triplet_with_peak(
                list(window), list(keys)
            )
            call_s.append(time.perf_counter() - _t0)
            x, y = position[0], position[1]
            # The centre frame of the triplet, which is one behind the last
            # frame read.
            centre = index - 2
            # `visible` is the threshold upstream's flag was supposed to carry
            # and does not: its own extractor overwrites the flag with "visible"
            # on every path, so the column would be true for every row. See
            # migration 0005 and `predict_triplet_with_peak`. The peak itself
            # goes in `confidence`, because it is the only number the model
            # produces that says how strongly it found anything.
            rows.append((job["id"], centre, float(x), float(y),
                         bool(peak >= PEAK_THRESHOLD), float(peak)))
    finally:
        cap.release()

    written = _write(rows)

    return {
        "detections_written": written,
        "frames_read": index - start,
        "engine": engine.describe(),
        "media": path.name,
        **compute_stats(call_s),
    }


def compute_stats(call_s: list[float]) -> dict:
    """Summarise per call inference times into what `jobs` records.

    Returns `compute_s` as before plus the distribution behind it. An empty list
    gives every field as None rather than zeros: a job that ran no inference has
    no median, and a zero would be indistinguishable from an instant one.

    Percentiles are nearest rank on the sorted samples, not interpolated. With
    one sample every field is that sample, which is correct and is what makes
    the ordering constraints in migration 0003 hold at any n.
    """
    if not call_s:
        return {"compute_s": None, "compute_n": None, "compute_p50_ms": None,
                "compute_p95_ms": None, "compute_max_ms": None}

    ordered = sorted(call_s)
    n = len(ordered)

    def nearest_rank(p: float) -> float:
        # ceil(p * n) in 1-based ranks, clamped, then back to a 0-based index.
        rank = max(1, math.ceil(p * n))
        return ordered[min(rank, n) - 1]

    return {
        "compute_s": round(sum(ordered), 6),
        "compute_n": n,
        "compute_p50_ms": round(nearest_rank(0.50) * 1000, 3),
        "compute_p95_ms": round(nearest_rank(0.95) * 1000, 3),
        "compute_max_ms": round(ordered[-1] * 1000, 3),
    }


def _write(rows: list[tuple]) -> int:
    """Write every detection in one transaction, on a connection opened here.

    Opened after inference rather than held across it. The connection is the
    point: a `detect` job spends minutes in torch and touches the database only
    at the end, so a connection opened at the top sits idle for the whole run
    and the session pooler closes it. That is not hypothetical. On 2026-08-12 a
    job ran long, both connections the worker held were reaped, and the handler
    lost the write; the heartbeat's connection, which queries every 5 seconds,
    survived the same window. Idle is what gets reaped, so the fix is to not be
    idle rather than to reconnect afterwards.

    Still one transaction, which is the property that matters on retry. A job
    that fails partway writes nothing, so a requeued attempt cannot double up on
    rows the first attempt already inserted; `detections` has no unique
    constraint to catch that if it happened.

    Rows are held in memory until then. At 50 fps a ten minute clip is about
    30,000 tuples, single digit megabytes. A whole match is a few times that and
    still small next to the 1400 MiB the model itself takes.
    """
    if not rows:
        return 0
    with connect() as conn:
        with conn.cursor() as cur:
            for start in range(0, len(rows), BATCH_ROWS):
                cur.executemany(
                    "insert into detections (job_id, frame_idx, x_px, y_px, "
                    "visible, confidence) values (%s, %s, %s, %s, %s, %s)",
                    rows[start:start + BATCH_ROWS],
                )
        conn.commit()
    return len(rows)


# ---------------------------------------------------------------- Phase 2a
#
# Three handlers, run in this order, because the schema requires it. A rally row
# has to exist before a trajectory can reference it, and a trajectory has to
# exist before its bounces can be found.


def _video_row(job_id: str) -> dict:
    """The video a job is for, with the fields the pipeline needs from it."""
    with connect() as conn:
        row = conn.execute(
            "select v.id, v.source_ref, v.fps, v.frame_count from jobs j "
            "join videos v on v.id = j.video_id where j.id = %s",
            (job_id,),
        ).fetchone()
    if row is None:
        raise RuntimeError(f"job {job_id} has no video")
    return {"id": row[0], "source_ref": row[1],
            "fps": float(row[2]) if row[2] is not None else None,
            "frame_count": row[3]}


def _detections(video_id: str, detect_job_id: Optional[str],
                start: Optional[int], end: Optional[int]) -> tuple[str, list]:
    """Detections for one video, from one `detect` job.

    Defaults to the most recent succeeded `detect` job for the video rather than
    to every detection ever written for it. Two detect runs over the same frames
    are two opinions, and silently unioning them would give a frame two
    positions with no way to say which model held either.
    """
    with connect() as conn:
        if detect_job_id is None:
            found = conn.execute(
                "select id from jobs where video_id = %s and kind = 'detect' "
                "and status = 'succeeded' order by finished_at desc nulls last "
                "limit 1",
                (video_id,),
            ).fetchone()
            if found is None:
                raise RuntimeError(
                    f"video {video_id} has no succeeded detect job to read "
                    f"detections from"
                )
            detect_job_id = found[0]

        clauses = ["job_id = %s"]
        params: list = [detect_job_id]
        if start is not None:
            clauses.append("frame_idx >= %s")
            params.append(start)
        if end is not None:
            clauses.append("frame_idx <= %s")
            params.append(end)
        rows = conn.execute(
            f"select frame_idx, x_px, y_px from detections "
            f"where {' and '.join(clauses)} order by frame_idx",
            params,
        ).fetchall()
    return str(detect_job_id), rows


def _keypoints_from(config: dict, video_id: str) -> "np.ndarray":
    """The 13 table keypoints in pixels, from the config or from a calibration.

    Two sources and no third. A job may carry them in its config, which is how
    the first run over a clip gets them, or they are read back from the
    `calibrations` row an earlier job of the same video wrote. There is no
    fallback to a table detector: on one clip TTHQ's ground truth keypoints are
    available, and using them keeps a measurement about the ball from depending
    on a second model's errors.
    """
    raw = config.get("keypoints")
    if raw is not None:
        points = np.asarray(raw, dtype=float)
        if points.shape != (13, 2):
            raise RuntimeError(
                f"config keypoints must be 13 by 2 pixels, got {points.shape}"
            )
        return points

    with connect() as conn:
        row = conn.execute(
            "select c.keypoints from calibrations c join jobs j on j.id = c.job_id "
            "where j.video_id = %s order by c.frame_idx limit 1",
            (video_id,),
        ).fetchone()
    if row is None:
        raise RuntimeError(
            f"video {video_id} has no calibration and the job config carries no "
            f"keypoints"
        )
    return np.asarray(row[0], dtype=float)


@register("rally")
def rally(job: dict) -> dict:
    """Segment a video into rallies and write `rallies` rows.

    Config, all optional except the keypoints on a clip's first run:
        keypoints        13 table keypoints in 1920x1080 pixels
        keypoint_source  free text provenance, echoed into the job result
        detect_job_id    which detect job's detections to read
        start_frame, end_frame
        fps              overrides the video row

    Writes one `calibrations` row for the keypoints it used and then the
    rallies, in one transaction. A rally whose calibration is missing cannot be
    interpreted, and a calibration with no rallies is not evidence of anything.

    **The calibration is written even though the keypoints came in from
    outside.** They are what the spans were computed from, so recording them is
    the difference between a reproducible result and one whose inputs live in a
    job's config and nowhere else.

    **The segmentation parameters are not configurable per job, deliberately.**
    The entry density, the exit gap, the floor and the support ratio live in
    `src/api/services/rally.py`, so they are versioned in git and every run of
    every video used the same ones. A config override would let two rallies in
    the same table be produced by two different rules with nothing in the row
    saying which, and the whole point of Phase 4 is comparing rates that are
    comparable. Changing one is a commit.
    """
    from src.api.services import calibration as cal
    from src.api.services import rally as segmentation

    config = job.get("config") or {}
    video = _video_row(job["id"])
    fps = float(config.get("fps") or video["fps"] or 50.0)

    detect_job_id, rows = _detections(
        video["id"], config.get("detect_job_id"),
        config.get("start_frame"), config.get("end_frame"),
    )
    if not rows:
        raise RuntimeError(
            f"detect job {detect_job_id} wrote no detections in that range, so "
            f"there is nothing to segment"
        )

    keypoints = _keypoints_from(config, video["id"])
    pose = cal.camera_from_keypoints(keypoints)
    scale = segmentation.metres_per_pixel_at_table(pose)

    frames = np.array([r[0] for r in rows], dtype=np.int64)
    points = np.array([[float(r[1]), float(r[2])] for r in rows])
    in_play = segmentation.in_play_flags(frames, points, pose, scale, fps=fps)
    spans = segmentation.spans_from_flags(frames, in_play)

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "insert into calibrations (job_id, frame_idx, keypoints, homography) "
                "values (%s, %s, %s, %s)",
                (job["id"], int(frames[0]), json.dumps(keypoints.tolist()),
                 json.dumps(pose.homography.tolist())),
            )
            for span in spans:
                cur.execute(
                    "insert into rallies (video_id, job_id, start_frame, end_frame, "
                    "shot_count, source) values (%(video_id)s, %(job_id)s, "
                    "%(start_frame)s, %(end_frame)s, %(shot_count)s, %(source)s)",
                    span.as_row(video["id"], job["id"]),
                )
        conn.commit()

    return {
        "rallies_written": len(spans),
        "detections_read": len(rows),
        "detect_job_id": detect_job_id,
        "frames_in_play": int(np.count_nonzero(in_play)),
        "frame_range": [int(frames[0]), int(frames[-1])],
        "keypoint_source": config.get("keypoint_source"),
        "net_top_residual_px": round(float(pose.net_top_residual_px), 3),
        "spans": [span.as_dict() for span in spans],
    }


@register("uplift")
def uplift(job: dict) -> dict:
    """Reconstruct a 3D trajectory per rally and write `trajectories` rows.

    Config, all optional:
        detect_job_id, keypoints, checkpoint, fps

    One trajectory per rally that has none. A rally whose detections are too
    sparse to uplift is skipped and counted rather than raising: one bad rally
    is not a reason to lose the rest of a match, and the count of skipped
    rallies in the job result is what keeps the omission visible.
    """
    from src.api.services.uplift import uplift_span
    from src.engines.uplifter import UpliftEngine

    config = job.get("config") or {}
    video = _video_row(job["id"])
    fps = float(config.get("fps") or video["fps"] or 50.0)
    keypoints = _keypoints_from(config, video["id"])

    with connect() as conn:
        rallies = conn.execute(
            "select r.id, r.start_frame, r.end_frame from rallies r "
            "where r.video_id = %s and not exists ("
            "  select 1 from trajectories t where t.rally_id = r.id) "
            "order by r.start_frame",
            (video["id"],),
        ).fetchall()
    if not rallies:
        raise RuntimeError(
            f"video {video['id']} has no rally without a trajectory. Run a "
            f"rally job first; trajectories.rally_id is not null"
        )

    detect_job_id, rows = _detections(video["id"], config.get("detect_job_id"),
                                      None, None)
    by_frame = {int(r[0]): (float(r[1]), float(r[2])) for r in rows}

    engine = UpliftEngine(checkpoint=config.get("checkpoint", "ours"))
    written: list[tuple] = []
    skipped: list[dict] = []
    call_s: list[float] = []
    for rally_id, start, end in rallies:
        frames = np.array([f for f in sorted(by_frame) if start <= f <= end],
                          dtype=np.int64)
        if len(frames) < 2:
            skipped.append({"rally_id": str(rally_id), "detections": int(len(frames)),
                            "why": "fewer than two detections in the span"})
            continue
        ball_px = np.array([by_frame[int(f)] for f in frames])

        _t0 = time.perf_counter()
        trajectory = uplift_span(engine, frames, ball_px, keypoints, fps=fps)
        call_s.append(time.perf_counter() - _t0)

        finite = np.isfinite(trajectory.positions_m).all(axis=1)
        if not finite.any():
            skipped.append({"rally_id": str(rally_id), "detections": int(len(frames)),
                            "why": "no window produced a finite position"})
            continue
        points = [
            {"t": round(float(f - frames[0]) / fps, 6), "frame": int(f),
             "x": round(float(p[0]), 6), "y": round(float(p[1]), 6),
             "z": round(float(p[2]), 6)}
            for f, p, ok in zip(trajectory.frames, trajectory.positions_m, finite)
            if ok
        ]
        written.append((rally_id, job["id"], json.dumps(points),
                        json.dumps(trajectory.spin.tolist())))

    with connect() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "insert into trajectories (rally_id, job_id, points, spin) "
                "values (%s, %s, %s, %s)",
                written,
            )
        conn.commit()

    return {
        "trajectories_written": len(written),
        "rallies_considered": len(rallies),
        "rallies_skipped": skipped,
        "detect_job_id": detect_job_id,
        "engine": engine.describe(),
        **compute_stats(call_s),
    }


@register("bounce")
def bounce(job: dict) -> dict:
    """Find contacts in each trajectory and write `bounces` rows.

    Reads `trajectories`, never detections. A bounce is a fact about height,
    which is what a single camera does not measure and what uplift is for.

    **`bounces.frame_idx` is an integer and a contact is not.** The two fitted
    free fall branches meet between samples, and `bounce.find_bounces` returns
    that fractional frame because the timing precision is real. The column
    rounds it, so up to half a frame, 10 ms at 50 fps, is lost from the
    timestamp. Nothing is lost from the placement: `x_m` and `y_m` are evaluated
    at the fractional time before any rounding happens.

    Off table contacts are written with `side` null rather than dropped, for the
    reason `bounce.py` gives: a ball hitting the floor is an event, and
    discarding it silently would make the count of contacts disagree with the
    count of bounces for a reason nothing recorded.
    """
    from src.api.services.bounce import find_bounces

    config = job.get("config") or {}
    video = _video_row(job["id"])
    fps = float(config.get("fps") or video["fps"] or 50.0)

    with connect() as conn:
        trajectories = conn.execute(
            "select t.id, t.rally_id, t.points from trajectories t "
            "join rallies r on r.id = t.rally_id "
            "where r.video_id = %s and not exists ("
            "  select 1 from bounces b where b.rally_id = t.rally_id) "
            "order by r.start_frame",
            (video["id"],),
        ).fetchall()
    if not trajectories:
        raise RuntimeError(
            f"video {video['id']} has no trajectory without bounces. Run an "
            f"uplift job first"
        )

    rows: list[tuple] = []
    per_rally: list[dict] = []
    for _, rally_id, points in trajectories:
        frames = np.array([p["frame"] for p in points], dtype=float)
        positions = np.array([[p["x"], p["y"], p["z"]] for p in points])
        found = find_bounces(frames, positions, fps=fps)
        per_rally.append({
            "rally_id": str(rally_id),
            "samples": len(points),
            "bounces": len(found),
            "off_table": sum(1 for b in found if not b.on_table),
            "contact_height_m": [round(b.contact_height_m, 4) for b in found],
        })
        for contact in found:
            rows.append((
                rally_id, job["id"], int(round(contact.frame)),
                float(contact.x_m), float(contact.y_m),
                ("near" if contact.x_m < 0 else "far") if contact.on_table else None,
                "model",
            ))

    with connect() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "insert into bounces (rally_id, job_id, frame_idx, x_m, y_m, "
                "side, source) values (%s, %s, %s, %s, %s, %s, %s)",
                rows,
            )
        conn.commit()

    return {
        "bounces_written": len(rows),
        "trajectories_read": len(trajectories),
        "off_table": sum(1 for r in rows if r[5] is None),
        "per_rally": per_rally,
    }


# ---------------------------------------------------------------- pose


def _write_poses(rows: list[tuple]) -> int:
    """One transaction on a connection opened after inference, like `_write`.

    The same two properties for the same reasons: nothing idle across minutes
    of torch, and a job that fails partway writes nothing so a requeued attempt
    cannot duplicate rows. `poses` has no unique constraint to catch it if it
    did.
    """
    if not rows:
        return 0
    with connect() as conn:
        with conn.cursor() as cur:
            for start in range(0, len(rows), BATCH_ROWS):
                cur.executemany(
                    "insert into poses (job_id, frame_idx, person_idx, score, "
                    "keypoints) values (%s, %s, %s, %s, %s)",
                    rows[start:start + BATCH_ROWS],
                )
        conn.commit()
    return len(rows)


# Frames handed to the engine per call. A memory bound, not a tuning knob: the
# engine batches internally, and holding a whole range of decoded 1080p frames
# would be gigabytes.
POSE_CHUNK_FRAMES = 8


@register("pose")
def pose(job: dict) -> dict:
    """Run person keypoint detection over a frame range and write poses rows.

    Config, all optional:
        start_frame, end_frame   frame range, defaults to the whole file
        frame_stride             process every Nth frame, default 1. Keypoint
                                 R-CNN is two stage and slow, so a stride is a
                                 recorded cost decision. A skipped frame gets
                                 no row rather than an interpolated one.
        person_score             the engine's person filter, defaulting to the
                                 engine's own documented default

    Writes the model's output and nothing else: pixel keypoints in COCO order
    with the raw heatmap score per joint, which is not a probability and is
    stored untransformed. Frames stay BGR here; the engine owns the RGB
    conversion, so it happens exactly once.
    """
    import cv2

    from src.engines.pose_torchvision import TorchvisionPoseEngine

    config = job.get("config") or {}
    source_ref, _ = _source_ref(job["id"])

    from src.api.services.media import resolve_source

    path = resolve_source(source_ref, _video_dir())
    if path is None:
        raise RuntimeError(
            f"no local media for {source_ref!r}. Rebuild it with `python fetch.py`."
        )

    kwargs = {}
    if "person_score" in config:
        kwargs["person_score"] = float(config["person_score"])
    engine = TorchvisionPoseEngine(**kwargs)

    start = int(config.get("start_frame", 0))
    end = config.get("end_frame")
    end = int(end) if end is not None else None
    stride = int(config.get("frame_stride", 1))
    if stride < 1:
        raise RuntimeError(f"frame_stride must be at least 1, got {stride}")

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"could not open {path}")
    if start:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start)

    rows: list[tuple] = []
    frames: list = []
    indices: list[int] = []
    index = start
    frames_processed = 0
    people_found = 0
    # One sample per engine call rather than per frame, so compute_n counts
    # forward passes. See compute_stats for why the distribution is kept.
    call_s: list[float] = []

    def flush() -> None:
        nonlocal people_found
        if not frames:
            return
        _t0 = time.perf_counter()
        per_frame = engine.keypoints_for(frames, indices)
        call_s.append(time.perf_counter() - _t0)
        for found in per_frame:
            for person_idx, found_pose in enumerate(found):
                people_found += 1
                rows.append((
                    job["id"],
                    found_pose.frame_idx,
                    person_idx,
                    found_pose.score,
                    json.dumps([
                        [point.x, point.y, point.score]
                        for point in found_pose.keypoints
                    ]),
                ))
        frames.clear()
        indices.clear()

    try:
        while end is None or index <= end:
            ok, frame = cap.read()
            if not ok:
                break
            if (index - start) % stride == 0:
                frames.append(frame)
                indices.append(index)
                frames_processed += 1
                if len(frames) >= POSE_CHUNK_FRAMES:
                    flush()
            index += 1
        flush()
    finally:
        cap.release()

    written = _write_poses(rows)

    return {
        "poses_written": written,
        "frames_processed": frames_processed,
        "frames_read": index - start,
        "people_found": people_found,
        "frame_stride": stride,
        "engine": {
            "model": "keypointrcnn_resnet50_fpn",
            "weights": "COCO_V1",
            "person_score": engine.person_score,
        },
        "media": path.name,
        **compute_stats(call_s),
    }
