"""Choosing which annotated table keypoints calibrate a range of footage.

**The problem this solves.** A broadcast cuts between cameras and TTHQ annotates
roughly one frame per shot, so a video's keypoint sets are not repeated
measurements of one thing: they are measurements of several different cameras.
Every metre this pipeline produces comes from a pose fitted to one of those sets,
so picking the wrong one measures the ball through a camera that was not filming
it.

`run_2a.py` picked the set nearest the middle of the requested range. That is
right for a head clip, which is one shot, and wrong at Phase 2b's scale: source
01's examined extent is 22,149 frames spanning 10 distinct cameras, and its
midpoint is nearest two close-up sets, so the whole extent would have been
calibrated through a close-up.

**What is measured, on 2026-08-14, and what follows from it.**

Clustering each video's fully annotated sets by median keypoint offset:

| source | sets | distinct cameras | rally camera |
|---|---|---|---|
| 01 | 18 | 10 | 6 sets, at frames 823 to 26,573 |
| 03 | 9 | 1 | all 9 |
| 10 | 7 | 4 | 4 sets, at frames 89 to 2,416 |

**The rally camera is the one annotated most often**, and that is not an
assumption. On 01, three of the six sets in the largest group fall inside labeled
rally spans and no set from any other group does, while four of the one-off
groups fall inside labeled *replay* spans. On 03 two of the nine fall inside
rallies. On 10 no keypoint frame lands inside a rally, so it was checked against
the footage instead: frame 89 is the wide camera the rallies are shot on and
frames 9,160 and 10,505 are oblique angles.

**The search is over the whole video, not the requested range.** Source 10's
rally camera is annotated only at frames 89 to 2,416, entirely outside its
examined extent of 6,301 to 15,000. Restricting to the range would find only the
two oblique sets and calibrate every rally through one of them.

**Within the chosen camera, the set nearest the range is used rather than an
average.** 03 and 10's rally cameras are static, their sets agreeing to 1.0 to
2.8 px pairwise, so for them the choice is immaterial. 01's does not: its six
sets spread 5.0 to 21.5 px pairwise with a median of 15.5, so it drifts or zooms
across the source. At the sensitivity recorded in `PROJECT-STATE.md`, about 26 mm
of placement error per pixel of keypoint noise, 15.5 px is roughly 0.4 m and
averaging would be wrong everywhere rather than right once.

**On the tolerance.** `CAMERA_TOL_PX` is 20. It is not a tuned value and the
answer does not turn on it: within a camera the sets agree to 1 to 21 px, between
cameras they differ by 245 to 402 px, and anything in that two order of magnitude
gap gives the same grouping. The grouping is greedy and single pass, so two
members of one group can exceed the tolerance from each other while each is
within it of the group's first member. That is why the gap rather than the value
is what makes it safe.
"""

from __future__ import annotations

import csv
import statistics
from pathlib import Path

KEYPOINT_COUNT = 13
CAMERA_TOL_PX = 20.0

Points = list[list[float]]
AnnotatedSet = tuple[int, Points]


def load_sets(path: Path) -> list[AnnotatedSet]:
    """Every frame of a TTHQ keypoint csv carrying all 13 keypoints.

    A partially annotated frame is skipped rather than filled in. A homography
    needs the coplanar keypoints and a pose holds two of them out as a check, so
    a set missing one is not a smaller set, it is a different fit.
    """
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    if len(lines) < 2:
        return []
    out: list[AnnotatedSet] = []
    for row in csv.DictReader(lines[1:], delimiter=";"):
        try:
            flags = [float(row[f"{i:02d}_flag"])
                     for i in range(1, KEYPOINT_COUNT + 1)]
        except (KeyError, TypeError, ValueError):
            continue
        if any(flag == 0 for flag in flags):
            continue
        out.append((
            int(row["frame"]),
            [[float(row[f"{i:02d}_x"]), float(row[f"{i:02d}_y"])]
             for i in range(1, KEYPOINT_COUNT + 1)],
        ))
    return out


def median_offset(a: Points, b: Points) -> float:
    """Median pixel distance between two keypoint sets, point by point."""
    if len(a) != len(b):
        raise ValueError("keypoint sets of different lengths cannot be compared")
    return statistics.median(
        [((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5 for p, q in zip(a, b)]
    )


def group_by_camera(sets: list[AnnotatedSet],
                    tol_px: float = CAMERA_TOL_PX) -> list[list[AnnotatedSet]]:
    """Partition annotated sets into cameras, in first-seen order.

    Greedy and single pass against each group's first member. See the module
    docstring on why the tolerance is safe rather than tuned.
    """
    groups: list[list[AnnotatedSet]] = []
    for frame, points in sets:
        for group in groups:
            if median_offset(points, group[0][1]) <= tol_px:
                group.append((frame, points))
                break
        else:
            groups.append([(frame, points)])
    return groups


def rally_camera(sets: list[AnnotatedSet],
                 tol_px: float = CAMERA_TOL_PX) -> list[AnnotatedSet]:
    """The camera annotated most often, which is the one the rallies are on.

    Ties break toward the group whose first annotated frame is earliest, so the
    choice is deterministic rather than dependent on file order. A tie means the
    evidence does not distinguish two cameras and the caller should be told, but
    raising would block a run over a condition that has not occurred on this
    corpus; `camera_is_ambiguous` exists so a caller can ask.
    """
    if not sets:
        raise ValueError("no fully annotated keypoint sets")
    groups = group_by_camera(sets, tol_px)
    return max(groups, key=lambda g: (len(g), -g[0][0]))


def camera_is_ambiguous(sets: list[AnnotatedSet],
                        tol_px: float = CAMERA_TOL_PX) -> bool:
    """True when two cameras are annotated equally often and the pick is arbitrary."""
    if not sets:
        return False
    counts = sorted((len(g) for g in group_by_camera(sets, tol_px)), reverse=True)
    return len(counts) > 1 and counts[0] == counts[1]


def resolve_for_video(video: str, ann_dir: Path | None,
                      manual_dir: Path | None) -> tuple[list[AnnotatedSet], str]:
    """A video's keypoint sets and where they came from.

    **TTHQ first, ours second, and never merged.** A source annotated by TTHQ
    uses their sets; one they never annotated, which is 301 and its range cut,
    uses ours. Mixing the two in one fit would put our clicking error into a
    number reported against their annotation, and the `origin` string returned
    here is what a job config records so the two can always be told apart.

    Returns `(sets, origin)` where origin names the file and the provenance.
    """
    if ann_dir is not None:
        path = Path(ann_dir) / f"{video}_cut_keypoints.csv"
        if path.exists():
            sets = load_sets(path)
            if sets:
                return sets, f"tthq {path.name}"
    if manual_dir is not None:
        path = Path(manual_dir) / f"{video}_cut_keypoints.csv"
        if path.exists():
            sets = load_sets(path)
            if sets:
                return sets, f"manual {path.name}"
    raise FileNotFoundError(
        f"no table keypoints for {video!r} in the TTHQ archive or in "
        f"{manual_dir}. Hand label them with scripts/keypoint_clicker.py"
    )


def keypoints_for_range(sets: list[AnnotatedSet], start: int,
                        end: int | None = None,
                        tol_px: float = CAMERA_TOL_PX) -> tuple[Points, int]:
    """The keypoints to calibrate `start`..`end` with, and the frame they came from.

    The rally camera first, then its set nearest the middle of the range. The
    order matters and is the whole point: nearest-then-camera picks a close-up
    that happens to be adjacent, camera-then-nearest picks the right camera's
    closest measurement of itself.
    """
    group = rally_camera(sets, tol_px)
    middle = start if end is None else (start + end) / 2
    frame, points = min(group, key=lambda row: (abs(row[0] - middle), row[0]))
    return points, frame
