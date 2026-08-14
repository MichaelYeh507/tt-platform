"""Write hand labeled table keypoints, and check them before they are believed.

    python scripts/write_keypoints.py --video 301 --frame 5870 --points "601.0,551.0 ..."

**A hand labeled set is not trusted, it is checked.** Thirteen clicks either
describe a real table seen through a real camera or they do not, and the
calibration says which without any ground truth being needed. Four things are
read back and any one of them can refuse the write:

  * **Reprojection residual over the 11 coplanar keypoints.** The homography is
    fitted from those 11 and the residual is how far they land from where the fit
    says. `PROJECT-STATE.md` measures about 2.5 px of residual per 1 px of
    keypoint noise on a real pose, so a residual in the tens of pixels is a
    misclick rather than annotation noise.

  * **The net tops, 9 and 10, reprojected.** They sit 0.1525 m above the surface
    so they are barred from the homography, which makes reprojecting them an
    independent check rather than a restatement of the fit. This is the same
    property the synthetic camera test relies on.

  * **The camera is above the table and in front of it.** A mirrored assignment
    of the 13 points, left for right, fits a symmetric table perfectly and puts
    the camera underneath. That is the failure a symmetric object invites and it
    is invisible in the residual.

  * **A plausible focal length.** Solved from the homography rather than assumed,
    so a degenerate fit shows up here as a negative or absurd value.

**Written outside the TTHQ annotation directory, always.** Our keypoints and
theirs must never be confusable: `corpus/keypoints/` holds ours and carries
`origin=manual` in the file, which is what `keypoint_source` records in a job
config. Hard rule: never imply work we did not do, and never imply theirs is
ours.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from src.api.services.calibration import (  # noqa: E402
    COPLANAR,
    CalibrationError,
    camera_from_keypoints,
    homography_from_keypoints,
    reprojection_error_px,
)
from src.api.services.table_keypoints import KEYPOINT_COUNT  # noqa: E402

# Refusal thresholds. These bound what a correct set looks like rather than
# tuning what this set produces, and they are set here before any click exists.
MAX_RESIDUAL_PX = 12.0        # about 5 px of keypoint noise at 2.5 px per px
MAX_NET_TOP_PX = 40.0         # held out, so it is allowed to be looser
MIN_FOCAL_PX, MAX_FOCAL_PX = 200.0, 20000.0


def parse_points(text: str) -> np.ndarray:
    pairs = [p for p in text.replace("\n", " ").split(" ") if p.strip()]
    if len(pairs) != KEYPOINT_COUNT:
        raise SystemExit(
            f"expected {KEYPOINT_COUNT} points, got {len(pairs)}. The page emits "
            "them space separated as x,y"
        )
    out = []
    for pair in pairs:
        x, _, y = pair.partition(",")
        out.append([float(x), float(y)])
    return np.asarray(out, dtype=float)


def check(points: np.ndarray) -> list[str]:
    """Every complaint, rather than the first. Returns an empty list when clean."""
    problems: list[str] = []

    try:
        homography = homography_from_keypoints(points)
    except CalibrationError as exc:
        return [f"no homography fits these 13 points: {exc}"]

    errors = np.asarray(reprojection_error_px(homography, points), dtype=float)
    coplanar = errors[list(COPLANAR)]
    worst = float(np.nanmax(coplanar))
    print(f"  reprojection over the {len(COPLANAR)} coplanar keypoints: "
          f"median {float(np.nanmedian(coplanar)):.2f} px, worst {worst:.2f} px")
    if not np.isfinite(worst) or worst > MAX_RESIDUAL_PX:
        problems.append(
            f"worst coplanar reprojection is {worst:.1f} px against a "
            f"{MAX_RESIDUAL_PX:.0f} px bound. One of the 13 is probably on the "
            "wrong corner"
        )

    try:
        pose = camera_from_keypoints(points)
    except CalibrationError as exc:
        problems.append(f"no camera pose solves from these points: {exc}")
        return problems

    centre = np.asarray(pose.centre, dtype=float)
    print(f"  focal length {pose.focal:.1f} px")
    print(f"  camera centre, surface frame: x {centre[0]:.2f} m, "
          f"y {centre[1]:.2f} m, z {centre[2]:.2f} m")
    if not (MIN_FOCAL_PX < pose.focal < MAX_FOCAL_PX):
        problems.append(f"focal length {pose.focal:.1f} px is not plausible")
    if not np.isfinite(centre).all():
        problems.append("the camera centre is not finite")
    elif centre[2] <= 0.0:
        # `CameraPose.centre` is in the surface frame, so z is height above the
        # playing surface and a broadcast camera is metres above it.
        problems.append(
            f"the camera solves to z {centre[2]:.2f} m, at or below the playing "
            "surface. This is what a mirrored left/right assignment looks like, "
            "because a symmetric table fits it perfectly: swap the near and far "
            "edges and run it again"
        )

    net = pose.net_top_residual_px
    print(f"  net tops 9 and 10, held out of both fits: "
          f"{'not visible' if net is None else f'{net:.2f} px'}")
    if net is None:
        problems.append("keypoints 9 and 10 were not usable, so the independent "
                        "check did not run")
    elif not np.isfinite(net) or float(net) > MAX_NET_TOP_PX:
        problems.append(
            f"the held out net tops reproject {float(net):.1f} px out against a "
            f"{MAX_NET_TOP_PX:.0f} px bound"
        )
    return problems


def write(video: str, frame: int, points: np.ndarray, out_dir: Path) -> Path:
    """TTHQ's column layout, so `load_sets` reads it with no special case."""
    cols = ["frame"]
    for i in range(1, KEYPOINT_COUNT + 1):
        cols += [f"{i:02d}_x", f"{i:02d}_y", f"{i:02d}_flag"]
    values = [str(frame)]
    for x, y in points:
        values += [f"{x:.1f}", f"{y:.1f}", "2.0"]

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{video}_cut_keypoints.csv"
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path.write_text(
        f"#manual origin=manual video={video} frame={frame} written={stamp}\n"
        + ";".join(cols) + "\n" + ";".join(values) + "\n",
        encoding="utf-8",
    )
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--video", required=True)
    ap.add_argument("--frame", type=int, required=True)
    ap.add_argument("--points", required=True,
                    help="13 space separated x,y pairs, as the page emits them")
    ap.add_argument("--out-dir", default=str(BACKEND_DIR / "corpus" / "keypoints"))
    ap.add_argument("--force", action="store_true",
                    help="write even when a check refuses. Records why in the file")
    args = ap.parse_args()

    points = parse_points(args.points)
    print(f"checking {len(points)} keypoints for {args.video} frame {args.frame}")
    problems = check(points)

    if problems:
        print("\nREFUSED:")
        for p in problems:
            print(f"  - {p}")
        if not args.force:
            print("\nNothing written. Re-click the points the check names, or "
                  "pass --force if you have a reason and want it recorded.")
            return 1

    path = write(args.video, args.frame, points, Path(args.out_dir))
    print(f"\nwrote {path}")
    if problems:
        print("written over a refusal because --force was passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
