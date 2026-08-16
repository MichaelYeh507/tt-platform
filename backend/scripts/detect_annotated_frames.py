"""Queue detect jobs over the frames TTHQ annotated a ball on, and nothing else.

**Why this exists.** `ball_detection_rate` is gated at 500 and had 348 usable
frames on 2026-08-15: TTHQ's ball annotations and this project's detect job
ranges barely overlap. Video 03's annotations stop at frame 692 while its detect
job starts at 872, so it contributed nothing at all.

**Why it is narrow rather than a sweep.** The annotated frames cluster. Covering
every gap between the first and last annotation on the three videos is 13,177
frames; covering only the annotated clusters, bridged where a gap is shorter
than a seek is worth, is **1,973**. Same measurement, about a seventh of the GPU
time.

**It queues real `detect` jobs and adds no new inference path.** The rate is then
a join between `detections` and the annotations, so nothing here can produce a
number the ordinary pipeline would not have produced. That is deliberate: a
bespoke scorer would be measuring a code path the product does not use.

Nothing is written to `eval_runs` here. This only makes the evidence exist.

**`--model` added 2026-08-15 for the b2/wasb measurement.** Coverage is per
model: a frame detected by `segformerpp_b0` is still uncovered for
`segformerpp_b2`, because the point is to measure each model over the same
annotated frames. A job's model is `config->>'model_name'`, defaulting to
`segformerpp_b0` for every job queued before the key existed, and the jobs
queued here always carry it explicitly so the default cannot drift under them.

Usage:
    TTHQ_ANN_DIR=... python scripts/detect_annotated_frames.py \
        [--model segformerpp_b2] [--dry-run]
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pandas as pd
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# The three videos TTHQ holds out, and the only ones it annotates a ball on that
# this corpus also carries. `tthq_split.VAL_TEST_VIDS`.
SOURCES = ("01", "03", "10")

# `extract_tthq_data.py` lines 25 to 27. Flag 2 is a visible ball; flag 1 is
# annotated but not visible and upstream's evaluation path drops it; flag 0 is
# not annotated at all.
VISIBLE_KEYPOINT = 2

# Two frames of margin, because the detect handler consumes a triplet and so
# produces nothing for the first and last frame of a range.
MARGIN = 2

# Bridge two clusters into one range when the gap is shorter than this. A seek
# into a keyframe interval copy measures about 59 ms, and decoding a frame
# sequentially is far cheaper, so a short gap is not worth splitting a job over.
BRIDGE_FRAMES = 50

# `handlers.py` falls back to this when a detect job's config carries no
# model_name, so every detect job that predates the key ran this model.
DEFAULT_MODEL = "segformerpp_b0"

# The three the engine accepts, per `BallDetectorEngine`. Never vitpose.
MODELS = ("segformerpp_b0", "segformerpp_b2", "wasb")


def annotated_frames(ann_dir: Path, source: str) -> list[int]:
    df = pd.read_csv(ann_dir / f"{source}_cut_keypoints.csv", sep=";", header=1)
    visible = df[df["ball center_flag"] == VISIBLE_KEYPOINT]["frame"]
    return sorted(int(f) for f in visible)


def already_detected(cur, source: str, model: str) -> set[int]:
    cur.execute(
        "select distinct d.frame_idx from detections d "
        "join jobs j on j.id = d.job_id join videos v on v.id = j.video_id "
        "where j.kind = 'detect' and v.source_ref = %s "
        "and coalesce(j.config->>'model_name', %s) = %s",
        (source, DEFAULT_MODEL, model),
    )
    return {row[0] for row in cur.fetchall()}


def ranges_for(frames: list[int]) -> list[tuple[int, int]]:
    """Minimal ranges covering `frames` with a triplet margin."""
    wanted: set[int] = set()
    for f in frames:
        wanted.update(range(f - MARGIN, f + MARGIN + 1))
    wanted = {f for f in wanted if f >= 0}

    out: list[list[int]] = []
    for f in sorted(wanted):
        if out and f - out[-1][1] <= BRIDGE_FRAMES:
            out[-1][1] = f
        else:
            out.append([f, f])
    return [(a, b) for a, b in out]


def existing_job(cur, video_id: str, start: int, end: int, model: str) -> str | None:
    """A detect job already queued or run over exactly this range and model.

    Matched on the config's own frame range, the same rule `run_2b.py` uses, so
    re-running this script queues nothing twice.
    """
    cur.execute(
        "select id, config from jobs where video_id = %s and kind = 'detect'",
        (video_id,),
    )
    for job_id, config in cur.fetchall():
        config = config or {}
        if (
            config.get("start_frame") == start
            and config.get("end_frame") == end
            and config.get("model_name", DEFAULT_MODEL) == model
        ):
            return str(job_id)
    return None


def main() -> int:
    ann_raw = os.environ.get("TTHQ_ANN_DIR")
    if not ann_raw:
        print("set TTHQ_ANN_DIR to the extracted tthq_annotations directory")
        return 2
    ann_dir = Path(ann_raw)

    dry_run = "--dry-run" in sys.argv
    model = DEFAULT_MODEL
    if "--model" in sys.argv:
        model = sys.argv[sys.argv.index("--model") + 1]
    if model not in MODELS:
        print(f"unknown model {model!r}; one of {', '.join(MODELS)}")
        return 2

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

    queued = skipped = frames_total = 0
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        cur = conn.cursor()
        for source in SOURCES:
            cur.execute("select id from videos where source_ref = %s", (source,))
            row = cur.fetchone()
            if row is None:
                print(f"{source}: not in videos, skipped")
                continue
            video_id = str(row[0])

            annotated = annotated_frames(ann_dir, source)
            have = already_detected(cur, source, model)
            missing = [f for f in annotated if f not in have]
            if not missing:
                print(f"{source}: all {len(annotated)} annotated frames "
                      f"covered by {model}")
                continue

            spans = ranges_for(missing)
            frames = sum(b - a + 1 for a, b in spans)
            frames_total += frames
            print(
                f"{source}: {len(missing)} of {len(annotated)} annotated frames "
                f"uncovered -> {len(spans)} jobs, {frames} frames"
            )

            for start, end in spans:
                found = existing_job(cur, video_id, start, end, model)
                if found:
                    skipped += 1
                    continue
                if not dry_run:
                    cur.execute(
                        "insert into jobs (video_id, kind, config) "
                        "values (%s, 'detect', %s)",
                        (video_id, json.dumps({
                            "start_frame": start,
                            "end_frame": end,
                            "model_name": model,
                        })),
                    )
                queued += 1

        if not dry_run:
            conn.commit()

    print()
    print(f"{'would queue' if dry_run else 'queued'}: {queued} detect jobs "
          f"for {model}, {frames_total} frames")
    if skipped:
        print(f"already queued for the same range: {skipped}")
    print(f"about {frames_total * 0.267 / 60:.1f} minutes of inference on AC power")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
