"""Measure the borrowed uplift model, on trajectories whose 3D is known exactly.

This is not the Phase 4 harness. There is no database, no `eval_runs` row and no
job. It answers the questions that decide whether the released uplift model is
the right thing to build Phase 2a on, and it answers them with denominators.

**Why the measurement is synthetic, and what that costs.** The established
pattern in this project is to reproduce a published number before depending on a
borrowed model, which is what `repro_balldetection.py` does against the TTHQ
test split. That is **not available here**. Upstream evaluates uplift on TT3D
and TTST, neither of which ships with the hub repository: `paths.py` leaves
`data_path` as the string `<your_data_directory>` and both dataset classes read
from it. So their published 3D error cannot be recomputed on this machine, and
no figure from their paper is repeated in this project's documents as though it
had been.

What is available is stronger in one way and weaker in another. Stronger,
because a synthetic trajectory has exact 3D ground truth and TTHQ does not
annotate the ball in space at all, so this measures the quantity that actually
matters rather than a proxy. Weaker, because a trajectory generated from clean
free fall and projected through an exact pinhole camera is not broadcast
footage, and the gap between the two is not measured here and should not be
assumed small.

The six questions, in the order they are answered:

  1. Which coordinate frame does the model emit. Settled by scoring the same
     prediction against the same trajectory expressed both ways.
  2. How accurate is it, and where along the trajectory. This is the finding
     that drives the design of `services/uplift.py`.
  3. Is the residual error self consistent, that is, does the predicted 3D still
     reproject onto the pixels it was given.
  4. How does it compare with fitting the physics directly, with and without
     detection noise. This is the borrow or build decision.
  5. Does bounce detection, run on an uplifted trajectory, recover a contact
     that was put there on purpose. Feeding it a reconstruction for the first
     time on 2026-08-12 is what found the defect in how it located a contact.
  6. Does placing windows on the contacts help. Measured, and it does not.

Usage:
    python scripts/repro_uplift.py
    python scripts/repro_uplift.py --json out.json --noise-draws 50
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR.parent))

from src.api.services import calibration as cal  # noqa: E402
from src.api.services.bounce import find_bounces  # noqa: E402
from src.api.services.uplift import MAX_WINDOW, uplift_span  # noqa: E402
from src.eval.synthetic import (  # noqa: E402
    TABLE_HEIGHT,
    broadcast_camera,
    fit_gravity_parabola,
    in_training_distribution,
    rally_arc,
    to_floor_frame,
)
from src.eval.wilson import wilson  # noqa: E402

FPS = 50.0

# Poses to measure over. The first four are inside the distribution the
# checkpoint was trained on and the last is deliberately outside it, so that a
# number measured outside is visible as such rather than pooled in silently.
POSES = [
    ("side, 10 m, 58 deg", dict(distance=10.0, theta_deg=58.0, phi_deg=95.0, focal=1600.0)),
    ("oblique, 12 m, 50 deg", dict(distance=12.0, theta_deg=50.0, phi_deg=140.0, focal=1700.0)),
    ("behind near end, 11 m, 40 deg", dict(distance=11.0, theta_deg=40.0, phi_deg=178.0, focal=1500.0)),
    ("high side, 14 m, 65 deg", dict(distance=14.0, theta_deg=65.0, phi_deg=60.0, focal=2400.0)),
    ("low and close, 6 m, 25 deg", dict(distance=6.0, theta_deg=25.0, phi_deg=110.0, focal=1200.0)),
]

# Trajectories to measure over. Varying the launch moves the contact around the
# table and changes how much of the arc is above the surface.
#
# `n_frames` is per fixture and is not decoration. A window that ends before the
# ball has bounced has no contact in it to find, and the first version of this
# script gave the two contact fixture 30 frames when its first contact is at
# frame 29, then reported the resulting misses as though they were the
# detector's. They were the fixture's. Each window here runs past its last
# contact far enough for an ascending branch to exist.
FIXTURES = [
    ("one contact, mid table", 30,
     dict(contacts=1, launch_z=0.30, launch_vz=1.35,
          start_xy=(-1.30, 0.25), velocity_xy=(5.2, -0.45))),
    ("one contact, flat drive", 30,
     dict(contacts=1, launch_z=0.22, launch_vz=0.55,
          start_xy=(-1.34, -0.10), velocity_xy=(7.0, 0.20))),
    # 65 frames also puts this fixture past MAX_WINDOW, so it is the one that
    # exercises tiling and stitching rather than a single window.
    ("two contacts, loop", 65,
     dict(contacts=2, launch_z=0.45, launch_vz=1.05,
          start_xy=(-1.35, 0.05), velocity_xy=(3.6, -0.15))),
]


def rule(title):
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)


def summarise(errors_cm):
    errors_cm = np.asarray(errors_cm, dtype=np.float64)
    return {
        "n": int(len(errors_cm)),
        "mean_cm": float(errors_cm.mean()),
        "p50_cm": float(np.median(errors_cm)),
        "p95_cm": float(np.percentile(errors_cm, 95)),
        "max_cm": float(errors_cm.max()),
    }


def build(pose_kwargs, fixture_kwargs, n_frames):
    camera = broadcast_camera(**pose_kwargs)
    frames, surface, contacts = rally_arc(n_frames=n_frames, fps=FPS, **fixture_kwargs)
    floor = to_floor_frame(surface)
    ball_px = camera.project(floor)
    table_px = camera.project(cal.KEYPOINTS_3D)
    return camera, frames, surface, contacts, ball_px, table_px


def question_one(engine, report):
    rule("1. WHICH FRAME DOES THE MODEL EMIT")
    print("The same prediction, scored against the same trajectory written both")
    print("ways. They differ by TABLE_HEIGHT = 0.76 m and nothing raises if the")
    print("conversion is skipped, so this is settled by measurement.\n")

    camera, frames, surface, _, ball_px, table_px = build(
        POSES[0][1], FIXTURES[0][2], FIXTURES[0][1])
    # Deliberately the raw model output, before to_surface_frame, so the two
    # scorings differ only in which truth they are compared against.
    raw, _ = engine.predict_window(ball_px, table_px, frames / FPS)
    floor_prediction = raw.copy()
    floor_prediction[:, 2] += TABLE_HEIGHT   # undo the engine's conversion

    against_floor = np.linalg.norm(floor_prediction - to_floor_frame(surface), axis=1) * 100
    against_surface = np.linalg.norm(floor_prediction - surface, axis=1) * 100

    print(f"  scored against floor frame truth   : {against_floor.mean():7.1f} cm mean, n={len(against_floor)}")
    print(f"  scored against surface frame truth : {against_surface.mean():7.1f} cm mean, n={len(against_surface)}")
    print(f"\n  difference in the z column: "
          f"{np.mean(floor_prediction[:, 2] - surface[:, 2]):.3f} m against "
          f"TABLE_HEIGHT = {TABLE_HEIGHT}")
    print("\n  The model emits the FLOOR frame. engines/uplifter.to_surface_frame")
    print("  subtracts TABLE_HEIGHT and every number below is in the surface frame.")

    report["frame"] = {
        "against_floor_cm": summarise(against_floor),
        "against_surface_cm": summarise(against_surface),
        "table_height_m": TABLE_HEIGHT,
    }


def question_two(engine, report):
    rule("2. ACCURACY, AND WHERE ALONG THE TRAJECTORY IT LIVES")
    print("Pooled over poses and fixtures. `from contact` is the distance in")
    print("frames to the nearest true contact, which is known exactly.\n")

    buckets = {0: [], 1: [], 2: [], 3: []}
    edges = [(0, 2), (3, 6), (7, 12), (13, 10_000)]
    labels = ["0 to 2", "3 to 6", "7 to 12", "13 or more"]
    per_pose = {}

    for pose_name, pose_kwargs in POSES:
        pose_errors = []
        for _, n_frames, fixture_kwargs in FIXTURES:
            camera, frames, surface, contacts, ball_px, table_px = build(
                pose_kwargs, fixture_kwargs, n_frames
            )
            if not camera.sees(ball_px).all():
                continue
            # Through the service, not the engine, because the loop fixture is
            # longer than one window and windowing is part of what is measured.
            trajectory = uplift_span(engine, frames, ball_px, table_px, fps=FPS)
            predicted = trajectory.positions_m
            error = np.linalg.norm(predicted - surface, axis=1) * 100
            pose_errors.extend(error.tolist())

            contact_frames = np.array(contacts) * FPS
            distance = np.abs(frames[:, None] - contact_frames[None, :]).min(axis=1)
            for bucket, (low, high) in enumerate(edges):
                inside = (distance >= low) & (distance <= high)
                buckets[bucket].extend(error[inside].tolist())

        if pose_errors:
            inside = in_training_distribution(**pose_kwargs)
            per_pose[pose_name] = summarise(pose_errors)
            per_pose[pose_name]["in_training_distribution"] = inside

    print(f"  {'frames from contact':>20} {'n':>5} {'mean cm':>9} {'p50':>7} {'p95':>7} {'max':>7}")
    print("  " + "-" * 60)
    by_distance = {}
    for bucket, label in enumerate(labels):
        if not buckets[bucket]:
            continue
        stats = summarise(buckets[bucket])
        by_distance[label] = stats
        print(f"  {label:>20} {stats['n']:5d} {stats['mean_cm']:9.1f} "
              f"{stats['p50_cm']:7.1f} {stats['p95_cm']:7.1f} {stats['max_cm']:7.1f}")

    print(f"\n  {'pose':>31} {'n':>5} {'mean cm':>9} {'p50':>7} {'in dist':>8}")
    print("  " + "-" * 64)
    for name, stats in per_pose.items():
        print(f"  {name:>31} {stats['n']:5d} {stats['mean_cm']:9.1f} "
              f"{stats['p50_cm']:7.1f} {str(stats['in_training_distribution']):>8}")

    report["accuracy_by_distance_from_contact"] = by_distance
    report["accuracy_by_pose"] = per_pose


def question_three(engine, report):
    rule("3. IS THE ERROR SELF CONSISTENT")
    print("If the predicted 3D reprojects onto the pixels it was given, the model")
    print("is consistent with its input and the residual is depth the single")
    print("camera never carried. If it does not reproject, it is simply wrong.")
    print("The two call for different responses, so they are not pooled.\n")

    print(f"  {'pose':>31} {'n':>5} {'reproj px':>10} {'p95 px':>8} {'3D cm':>8}")
    print("  " + "-" * 64)
    rows = {}
    for pose_name, pose_kwargs in POSES:
        camera, frames, surface, _, ball_px, table_px = build(
            pose_kwargs, FIXTURES[0][2], FIXTURES[0][1])
        predicted = uplift_span(engine, frames, ball_px, table_px, fps=FPS).positions_m
        reprojected = camera.project(to_floor_frame(predicted))
        residual = np.linalg.norm(reprojected - ball_px, axis=1)
        error = np.linalg.norm(predicted - surface, axis=1) * 100
        rows[pose_name] = {
            "reprojection_px": summarise(residual),
            "error_cm": summarise(error),
        }
        print(f"  {pose_name:>31} {len(residual):5d} {residual.mean():10.2f} "
              f"{np.percentile(residual, 95):8.2f} {error.mean():8.1f}")

    print("\n  Read this against the 2 px tolerance ball detection is evaluated at.")
    report["reprojection"] = rows


def question_four(engine, report, draws):
    rule("4. THE BORROWED MODEL AGAINST FITTING THE PHYSICS DIRECTLY")
    print("A gravity constrained 3D parabola has six unknowns and every sample")
    print("gives two equations, so three samples determine an arc. It is fitted")
    print("here on the ascending branch after the contact, where one parabola is")
    print("the whole truth, which is the case most favourable to it.\n")

    camera, frames, surface, contacts, ball_px, table_px = build(
        POSES[0][1], FIXTURES[0][2], FIXTURES[0][1])
    times = frames / FPS
    after = times > contacts[0] + 0.02

    clean_fit = fit_gravity_parabola(camera, ball_px[after], times[after])
    clean_fit_error = np.linalg.norm(clean_fit - to_floor_frame(surface)[after], axis=1) * 100
    clean_model, _ = engine.predict_window(ball_px, table_px, times)
    clean_model_error = np.linalg.norm(clean_model - surface, axis=1) * 100

    print(f"  exact pixels, no detection noise, n={after.sum()} on the branch")
    print(f"    physics fit  : {clean_fit_error.mean():10.4f} cm mean, "
          f"{clean_fit_error.max():.4f} cm max")
    print(f"    uplift model : {clean_model_error.mean():10.4f} cm mean over the "
          f"whole window, n={len(clean_model_error)}")
    print("\n  The fit is exact on exact pixels, which is a tautology: the fixture is")
    print("  a gravity parabola and so is the model being fitted. What it does prove")
    print("  is that the camera, the frame conversion and the fixture agree, before")
    print("  any learned model is involved.\n")

    rng = np.random.default_rng(0)
    print(f"  with detection noise, {draws} draws per level")
    print(f"  {'noise px':>9} {'fit mean cm':>13} {'fit p50':>10} {'model mean cm':>15} {'model p50':>11}")
    print("  " + "-" * 62)
    noise_rows = {}
    for sigma in (0.0, 0.5, 1.0, 2.0):
        fit_means, model_means = [], []
        for _ in range(draws):
            noisy = ball_px + rng.normal(0.0, sigma, ball_px.shape) if sigma else ball_px
            fitted = fit_gravity_parabola(camera, noisy[after], times[after])
            fit_means.append(
                np.linalg.norm(fitted - to_floor_frame(surface)[after], axis=1).mean() * 100
            )
            predicted, _ = engine.predict_window(noisy, table_px, times)
            model_means.append(np.linalg.norm(predicted - surface, axis=1).mean() * 100)
            if sigma == 0.0:
                break
        noise_rows[f"{sigma} px"] = {
            "draws": len(fit_means),
            "fit_mean_cm": float(np.mean(fit_means)),
            "fit_p50_cm": float(np.median(fit_means)),
            "model_mean_cm": float(np.mean(model_means)),
            "model_p50_cm": float(np.median(model_means)),
        }
        row = noise_rows[f"{sigma} px"]
        print(f"  {sigma:9.1f} {row['fit_mean_cm']:13.1f} {row['fit_p50_cm']:10.1f} "
              f"{row['model_mean_cm']:15.1f} {row['model_p50_cm']:11.1f}")

    print("\n  The fit collapses under noise the model absorbs. That is not an")
    print("  implementation defect: with one camera the depth is carried entirely by")
    print("  the departure from a straight line that gravity produces, which over a")
    print("  short arc is a fraction of a pixel, so the system is ill conditioned and")
    print("  a couple of pixels moves the answer by metres. The learned model has a")
    print("  prior over real table tennis trajectories and the fit has none.")
    report["physics_fit"] = noise_rows


def question_five(engine, report):
    rule("5. BOUNCE DETECTION ON A RECONSTRUCTED TRAJECTORY")
    print("bounce.py has only ever seen synthetic 3D. Here it is fed the model's")
    print("reconstruction of a trajectory whose contacts are known exactly.")
    print()
    print("Every contact is scored three ways, because a bare recovery rate would")
    print("not say which of three different things went wrong:")
    print("  truth   did bounce.py find this contact in the exact trajectory")
    print("  cand    did the reconstruction still have a descend-then-ascend turn")
    print("  z_min   the reconstruction's lowest height near the contact, against")
    print("          the BALL_RADIUS the fit has to reach before it will report\n")

    from src.api.services.bounce import _candidates  # the diagnosis needs it

    print(f"  {'pose / fixture':>40} {'truth':>6} {'cand':>5} {'z_min m':>8} "
          f"{'found':>6} {'dframe':>7} {'dpos cm':>8}")
    print("  " + "-" * 88)
    rows = []
    recovered = 0
    total = 0
    candidate_but_refused = 0
    for pose_name, pose_kwargs in POSES[:4]:
        for fixture_name, n_frames, fixture_kwargs in FIXTURES:
            camera, frames, surface, contacts, ball_px, table_px = build(
                pose_kwargs, fixture_kwargs, n_frames
            )
            if not camera.sees(ball_px).all():
                continue
            trajectory = uplift_span(engine, frames, ball_px, table_px, fps=FPS)
            found = find_bounces(trajectory.frames, trajectory.positions_m, fps=FPS)
            on_truth = find_bounces(frames, surface, fps=FPS)

            usable = np.isfinite(trajectory.positions_m).all(axis=1)
            candidate_indices = list(_candidates(trajectory.positions_m[:, 2], usable))

            total += len(contacts)
            offsets, placements = [], []
            z_minima, had_candidate, in_truth = [], [], []
            for contact in contacts:
                contact_frame = contact * FPS
                window = np.abs(frames - contact_frame) <= 4
                z_minima.append(float(trajectory.positions_m[window, 2].min()))
                candidate = any(abs(i - contact_frame) <= 3 for i in candidate_indices)
                had_candidate.append(candidate)
                in_truth.append(
                    any(abs(b.frame - contact_frame) <= 3 for b in on_truth)
                )

                this_one = None
                if found:
                    nearest = min(found, key=lambda b: abs(b.time_s - contact))
                    if abs(nearest.time_s - contact) * FPS <= 3.0:
                        this_one = nearest
                if this_one is not None:
                    recovered += 1
                    offsets.append(this_one.frame - contact_frame)
                    truth_index = min(int(round(contact_frame)), len(surface) - 1)
                    truth_xy = surface[truth_index, :2]
                    placements.append(
                        np.linalg.norm([this_one.x_m - truth_xy[0],
                                        this_one.y_m - truth_xy[1]]) * 100
                    )
                elif candidate:
                    # The turn survived the reconstruction and the refinement
                    # still declined it. That is the mechanism worth counting.
                    candidate_but_refused += 1

            label = f"{pose_name} / {fixture_name}"
            print(f"  {label:>40} {sum(in_truth):6d} {sum(had_candidate):5d} "
                  f"{min(z_minima):8.4f} {len(found):6d} "
                  f"{np.mean(offsets) if offsets else float('nan'):7.2f} "
                  f"{np.mean(placements) if placements else float('nan'):8.1f}")
            rows.append({
                "pose": pose_name,
                "fixture": fixture_name,
                "true_contacts": len(contacts),
                "found_on_truth": sum(in_truth),
                "candidates": sum(had_candidate),
                "z_min_m": z_minima,
                "found": len(found),
                "frame_offsets": offsets,
                "placement_cm": placements,
            })

    interval = wilson(recovered, total)
    print(f"\n  contacts recovered within 3 frames: {recovered} of {total}")
    print(f"  Wilson 95 percent interval: {interval.low:.3f} to {interval.high:.3f}")
    print(f"  contacts that kept a candidate turn but were refused anyway: "
          f"{candidate_but_refused}")
    print()
    print("  Read the z_min column against BALL_RADIUS = "
          f"{cal.BALL_RADIUS}, and note it is the lowest SAMPLE rather than the")
    print("  contact: the branches meet at the corner below it, about 17 mm lower.")
    print()
    print("  This section reported 10 of 16 before 2026-08-12, and all 6 misses were")
    print("  one mechanism. `bounce._refine` located a contact by asking when each")
    print("  fitted branch crossed an ABSOLUTE height of BALL_RADIUS, which a")
    print("  distorted fit over reconstructed heights never reaches. The branches")
    print("  are now intersected with each other instead, which does not depend on")
    print("  either of them reaching a particular height, and a separate guard")
    print("  `CONTACT_TOLERANCE_M` asks whether the contact happened near the table.")
    print("  The old code never asked that: handed an arc turning around half a")
    print("  metre up it reported a contact with a restitution of 0.943.")
    print()
    print("  Placement, where a contact was recovered, is the number Phase 2a wants")
    print("  and it is good: read the dpos column against 91 cm placement thirds.")
    print()
    print("  This is a number about synthetic trajectories and an exact camera. It")
    print("  is not a Phase 4 claim, there is no eval_runs row behind it, and it")
    print("  must not be quoted as bounce detection's accuracy on footage.")

    report["bounce_recovery"] = {
        "recovered": recovered,
        "denominator": total,
        "wilson": {"point": interval.point, "low": interval.low,
                   "high": interval.high, "confidence": interval.confidence},
        "rows": rows,
    }


# A span long enough that window placement has somewhere to go.
#
# The first version of this section used a 60 frame span against a 49 frame
# window, which leaves the tiler two positions and the anchored placement the
# same two, so both passes chose the same windows and the section reported that
# recentring does nothing. It was measuring the span, not the placement. 200
# frames is four seconds, which is longer than the median rally, and gives the
# anchored pass real freedom.
LONG_SPAN = (200, dict(contacts=6, launch_z=0.55, launch_vz=1.60,
                       start_xy=(-1.30, 0.30), velocity_xy=(0.72, -0.09),
                       restitution=0.86))


def question_six(engine, report):
    rule("6. DOES PLACING WINDOWS ON THE CONTACTS HELP")
    print("The second pass is the same model on the same pixels, with each window")
    print("centred on a contact the first pass found. The expectation was that it")
    print("would help, since accuracy is best near a contact. It does not, and")
    print("section 2 says why: what moves the accurate region is the contact, not")
    print("the window, so re-centring changes the one variable shown not to matter.")
    print(f"Span is {LONG_SPAN[0]} frames against a {MAX_WINDOW} frame window, so")
    print("the placement has somewhere to go.\n")

    print(f"  {'pose':>31} {'windows':>8} {'pass 1 near':>12} {'pass 2 near':>12} "
          f"{'pass 1 all':>11} {'pass 2 all':>11}")
    print("  " + "-" * 90)
    rows = {}
    for pose_name, pose_kwargs in POSES[:4]:
        camera, frames, surface, contacts, ball_px, table_px = build(
            pose_kwargs, LONG_SPAN[1], LONG_SPAN[0]
        )
        if not camera.sees(ball_px).all():
            print(f"  {pose_name:>31}   trajectory leaves the frame, skipped")
            continue
        # Two passes, run here rather than in the service, because the service
        # no longer ships a two pass helper: this section is what measured it
        # and what removed it.
        first = uplift_span(engine, frames, ball_px, table_px, fps=FPS)
        found = find_bounces(first.frames, first.positions_m, fps=FPS)
        if not found:
            print(f"  {pose_name:>31}   no contact found on the first pass")
            continue
        anchors = [int(np.abs(frames - b.frame).argmin()) for b in found]
        second = uplift_span(engine, frames, ball_px, table_px, fps=FPS,
                             anchors=anchors)

        contact_frames = np.array(contacts) * FPS
        distance = np.abs(frames[:, None] - contact_frames[None, :]).min(axis=1)
        near = distance <= 4

        first_error = np.linalg.norm(first.positions_m - surface, axis=1) * 100
        second_error = np.linalg.norm(second.positions_m - surface, axis=1) * 100
        rows[pose_name] = {
            "near_contact": {"pass1": summarise(first_error[near]),
                             "pass2": summarise(second_error[near])},
            "all": {"pass1": summarise(first_error), "pass2": summarise(second_error)},
        }
        print(f"  {pose_name:>31} {len(second.windows):8d} "
              f"{first_error[near].mean():12.1f} "
              f"{second_error[near].mean():12.1f} {first_error.mean():11.1f} "
              f"{second_error.mean():11.1f}")

    report["two_pass"] = rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="write the full report here")
    parser.add_argument("--noise-draws", type=int, default=20)
    parser.add_argument("--checkpoint", default="ours",
                        choices=("ours", "kienzleetal", "mixed"))
    args = parser.parse_args()

    from src.engines.uplifter import UpliftEngine

    engine = UpliftEngine(checkpoint=args.checkpoint)
    report = {"engine": engine.describe()}

    question_one(engine, report)
    question_two(engine, report)
    question_three(engine, report)
    question_four(engine, report, args.noise_draws)
    question_five(engine, report)
    question_six(engine, report)

    if args.json:
        args.json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main()
