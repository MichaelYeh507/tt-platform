"""Job handlers. Phase 1 ships one: `detect`.

The rest of the kinds in the `jobs` check constraint are Phase 2 and are
deliberately not stubbed. A registered handler that silently does nothing would
let a job succeed without producing anything, and a succeeded job with no rows is
worse than a failed one because nothing looks wrong.

`detect` exists now because Phase 1's exit condition is a job running end to end
and writing rows, and detection is the only stage the project can already do.
"""

from __future__ import annotations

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
    written = 0
    index = start
    # Inference only. Excludes video decode, the batch flushes and connection
    # setup, which is the whole point: wall_clock_s already covers those and a
    # compute figure that quietly includes them is not comparable across
    # machines or regions.
    compute_s = 0.0

    try:
        with connect() as conn:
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
                compute_s += time.perf_counter() - _t0
                # The centre frame of the triplet, which is one behind the last
                # frame read.
                centre = index - 2
                rows.append((job["id"], centre, float(x), float(y), bool(visible)))

                if len(rows) >= BATCH_ROWS:
                    written += _flush(conn, rows)
                    rows.clear()

            if rows:
                written += _flush(conn, rows)
            conn.commit()
    finally:
        cap.release()

    return {
        "detections_written": written,
        "frames_read": index - start,
        "engine": engine.describe(),
        "media": path.name,
        "compute_s": round(compute_s, 6),
    }


def _flush(conn, rows: list[tuple]) -> int:
    with conn.cursor() as cur:
        cur.executemany(
            "insert into detections (job_id, frame_idx, x_px, y_px, visible) "
            "values (%s, %s, %s, %s, %s)",
            rows,
        )
    return len(rows)
