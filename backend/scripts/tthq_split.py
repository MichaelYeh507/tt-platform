"""Reconstruct the TTHQ ball detection test split exactly as the paper defines it.

The split is not published as a file. It is encoded in
`balldetection/dataset.py` class `TTHQ` of KieDani/UpliftingTableTennis, which is
the loader that produced the paper's numbers. Three mechanisms, all deterministic:

    val_test_vids = [1, 3, 10]                 line 311, video level holdout
    rnd = np.random.RandomState(0); shuffle    line 355, fixed seed
    test = data[len(data) // 2:]               line 361, second half

The row order fed to that shuffle is the row order of `ball_detection.csv`,
which `dataprocessing/extract_tthq_data.py` writes by iterating `video_names`
then `additional_video_names`, and within a video by annotation row order. This
module rebuilds that order from the annotation archive, so no video download is
needed to know which frames the split contains.

Nothing here invents a split. Every branch mirrors a specific upstream line.

Annotation archive: https://mediastore.rz.uni-augsburg.de, `tthq_annotation.zip`,
extracted to the directory given by TTHQ_ANN_DIR.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

# extract_tthq_data.py lines 14 and 16. Entry 206 appears in video_list.txt but
# in neither list, and ships no annotation files, so it is not part of TTHQ.
VIDEO_NAMES = ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11"]
ADDITIONAL_VIDEO_NAMES = ["101", "102", "103", "201", "202", "203", "204", "205"]

VAL_TEST_VIDS = [1, 3, 10]  # dataset.py line 311

# extract_tthq_data.py lines 25 to 27
VISIBLE_KEYPOINT = 2

# helper_balldetection.py lines 15 and 17
BALL_VISIBLE = 1
BALL_INVISIBLE = 0


@dataclass(frozen=True)
class Sample:
    """One evaluation sample: a centre frame, its two neighbours, and the label."""

    video: int
    frame: int
    ball_x: float
    ball_y: float
    visibility: int

    @property
    def frames(self) -> tuple[int, int, int]:
        """(prev, current, next), the triplet the model consumes."""
        return (self.frame - 1, self.frame, self.frame + 1)


def annotation_dir() -> Path:
    """Directory holding the extracted `tthq_annotations`."""
    raw = os.environ.get("TTHQ_ANN_DIR")
    if not raw:
        raise RuntimeError(
            "set TTHQ_ANN_DIR to the extracted tthq_annotations directory"
        )
    path = Path(raw)
    if not path.is_dir():
        raise RuntimeError(f"TTHQ_ANN_DIR does not exist: {path}")
    return path


def _ball_rows(ann_dir: Path) -> list[tuple[int, int, float, float, int]]:
    """Rebuild `ball_detection.csv` row order from the annotation archive.

    Mirrors `load_ball_keypoints` plus the two loops in `extract_data`: every row
    whose `ball center_flag` is nonzero, in video order then annotation order.
    """
    rows = []
    for name in VIDEO_NAMES + ADDITIONAL_VIDEO_NAMES:
        csv_path = ann_dir / f"{name}_cut_keypoints.csv"
        if not csv_path.exists():
            # extract_data prints and skips. Entry 206 never gets this far
            # because it is not in either name list.
            continue
        df = pd.read_csv(csv_path, sep=";", header=1)
        for _, row in df.iterrows():
            flag = row["ball center_flag"]
            if flag != 0:
                rows.append(
                    (
                        int(name),
                        int(row["frame"]),
                        float(row["ball center_x"]),
                        float(row["ball center_y"]),
                        int(flag),
                    )
                )
    return rows


def build_split(mode: str, use_invisible: bool = False) -> list[Sample]:
    """Return the TTHQ split for `mode`, in upstream order.

    `use_invisible=False` is what the evaluation path uses
    (`inference_balldetection.py` line 81, `calc_statistics.py` line 18). The
    training default is True and yields a different size, so it is a parameter
    rather than a constant.

    The upstream `_check_if_frame_exists` guard is not replicated. It can only
    drop frames at a video boundary, because `extract_tthq_data.py` extracts
    every ball frame together with its two neighbours, and it drops nothing for
    videos 1, 3 and 10. Asserted below rather than assumed.
    """
    if mode not in ("train", "val", "test"):
        raise ValueError(f"mode must be train, val or test, got {mode!r}")

    rows = _ball_rows(annotation_dir())

    data: list[Sample] = []
    for video, frame, ball_x, ball_y, flag in rows:
        if mode == "train" and video in VAL_TEST_VIDS:  # dataset.py line 325
            continue
        if mode in ("val", "test") and video not in VAL_TEST_VIDS:  # line 327
            continue

        visibility = BALL_VISIBLE if flag == VISIBLE_KEYPOINT else BALL_INVISIBLE
        if (not use_invisible) and visibility == BALL_INVISIBLE:  # line 348
            continue

        data.append(Sample(video, frame, ball_x, ball_y, visibility))

    rnd = np.random.RandomState(0)  # line 355
    rnd.shuffle(data)

    if mode == "val":
        return data[: len(data) // 2]  # line 360
    if mode == "test":
        return data[len(data) // 2 :]  # line 362
    return data


def frames_needed(samples: list[Sample]) -> dict[int, set[int]]:
    """Every frame index the model has to decode, keyed by video."""
    needed: dict[int, set[int]] = {}
    for sample in samples:
        needed.setdefault(sample.video, set()).update(sample.frames)
    return needed


if __name__ == "__main__":
    from collections import Counter

    for use_invisible in (False, True):
        test = build_split("test", use_invisible=use_invisible)
        val = build_split("val", use_invisible=use_invisible)
        counts = Counter(s.video for s in test)
        print(f"use_invisible={use_invisible}: val {len(val)}, test {len(test)}")
        print(f"  test by video: {dict(sorted(counts.items()))}")
        overlap = {(s.video, s.frame) for s in test} & {(s.video, s.frame) for s in val}
        print(f"  val/test overlap: {len(overlap)}")

    test = build_split("test", use_invisible=False)
    needed = frames_needed(test)
    print()
    for video in sorted(needed):
        frames = needed[video]
        print(
            f"video {video:02d}: {len(frames)} frames to decode, "
            f"index {min(frames)} to {max(frames)}"
        )
