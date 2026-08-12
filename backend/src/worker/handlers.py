"""Job handlers. Phase 1 ships one: `detect`.

The rest of the kinds in the `jobs` check constraint are Phase 2 and are
deliberately not stubbed. A registered handler that silently does nothing would
let a job succeed without producing anything, and a succeeded job with no rows is
worse than a failed one because nothing looks wrong.

`detect` exists now because Phase 1's exit condition is a job running end to end
and writing rows, and detection is the only stage the project can already do.
"""

from __future__ import annotations

import math
import os
import time
from collections import deque
from pathlib import Path
from typing import Optional

from src.db import connect
from src.worker.runner import register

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

    from src.engines.ball_detector import BallDetectorEngine

    config = job.get("config") or {}
    source_ref, _ = _source_ref(job["id"])

    from src.corpus import resolve

    path = resolve(source_ref, _video_dir())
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
            x, y, visible = engine.predict_triplet(list(window), list(keys))
            call_s.append(time.perf_counter() - _t0)
            # The centre frame of the triplet, which is one behind the last
            # frame read.
            centre = index - 2
            rows.append((job["id"], centre, float(x), float(y), bool(visible)))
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
                    "insert into detections (job_id, frame_idx, x_px, y_px, visible) "
                    "values (%s, %s, %s, %s, %s)",
                    rows[start:start + BATCH_ROWS],
                )
        conn.commit()
    return len(rows)
