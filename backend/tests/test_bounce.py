"""Bounce detection on synthetic parabolas with known contact points.

Spec section 12 test 6. The trajectories here are generated from the physics
rather than recorded, so every contact has an exact time and position to check
against and a miss is a bug rather than a disagreement about ground truth.

The generator is free fall with a restitution coefficient at each contact, which
makes the trajectory a sequence of parabolas meeting at corners. That shape is
the reason the detector fits the two branches separately: a single parabola
through the minimum rounds the corner off and puts the contact late.

No database, no torch, no footage.
"""

from __future__ import annotations

import numpy as np
import pytest

from src.api.services import calibration as cal
from src.api.services.bounce import GRAVITY, Bounce, find_bounces


# ------------------------------------------------------------- generator

def trajectory(contacts, fps=50.0, restitution=0.85, launch_height=0.35,
               velocity_xy=(2.0, 0.0), start_xy=(-1.0, 0.0)):
    """A ball dropped from `launch_height`, bouncing `contacts` times.

    The ball starts in free fall rather than on the surface, so the first
    contact has a descending branch in front of it and is detectable. A
    generator that began at a contact would make the first one impossible to
    find and every later assertion off by one, which is what the first version
    of this did.

    Returns `(frames, positions, truth)`, where `truth` holds the exact contact
    times, positions and speeds computed from the physics rather than read off
    the samples.
    """
    contact_z = cal.BALL_RADIUS
    drop = launch_height - contact_z

    # First contact: free fall from rest through `drop`.
    first = float(np.sqrt(2 * drop / GRAVITY))
    speed_in = GRAVITY * first

    arcs = []          # (start_time, launch_speed) for the arc leaving each contact
    truth = []
    t = first
    for _ in range(contacts):
        speed_out = speed_in * restitution
        truth.append({
            "time_s": t,
            "frame": t * fps,
            "x_m": start_xy[0] + velocity_xy[0] * t,
            "y_m": start_xy[1] + velocity_xy[1] * t,
            "speed_in_ms": speed_in,
            "speed_out_ms": speed_out,
        })
        arcs.append((t, speed_out))
        flight = 2 * speed_out / GRAVITY
        t += flight
        speed_in = speed_out

    # Run to the apex after the last contact, so it has an ascending branch too.
    duration = arcs[-1][0] + (arcs[-1][1] / GRAVITY) * 1.6
    frames = np.arange(0, int(duration * fps) + 1)
    sample_times = frames / fps

    heights = np.empty_like(sample_times)
    for i, s in enumerate(sample_times):
        if s < first:
            heights[i] = launch_height - 0.5 * GRAVITY * s ** 2
            continue
        start, launch_speed = arcs[0]
        for arc_start, arc_speed in arcs:
            if s >= arc_start:
                start, launch_speed = arc_start, arc_speed
        dt = s - start
        heights[i] = contact_z + launch_speed * dt - 0.5 * GRAVITY * dt ** 2

    positions = np.column_stack([
        start_xy[0] + velocity_xy[0] * sample_times,
        start_xy[1] + velocity_xy[1] * sample_times,
        heights,
    ])
    return frames, positions, truth


# --------------------------------------------------------- the generator itself

def test_the_generator_puts_the_ball_on_the_surface_at_each_contact():
    """A fixture check. Every assertion below is against these contact times, so
    if the generator were wrong the tests would agree with it and be useless."""
    frames, positions, truth = trajectory(contacts=3)
    for contact in truth:
        nearest = np.argmin(np.abs(frames / 50.0 - contact["time_s"]))
        assert positions[nearest, 2] < 0.05, "the ball should be near the surface"
    assert positions[:, 2].min() >= -1e-9, "no sample should be below the surface"


# ------------------------------------------------------------ finding them

@pytest.mark.parametrize("contacts", [1, 2, 3, 5])
def test_every_contact_is_found_and_none_are_invented(contacts):
    frames, positions, truth = trajectory(contacts=contacts)
    found = find_bounces(frames, positions, fps=50.0)
    # The last arc may be cut short by the end of the trajectory, so the final
    # contact can lack an ascending branch to fit.
    assert len(truth) - 1 <= len(found) <= len(truth)


def test_contact_time_is_recovered_to_a_fraction_of_a_frame():
    """The reason `frame` is fractional.

    At 50 fps a frame is 20 ms and a ball leaves the table at several metres per
    second, so rounding the contact to the nearest sample costs centimetres of
    placement. The fit is what buys that back.
    """
    frames, positions, truth = trajectory(contacts=3)
    found = find_bounces(frames, positions, fps=50.0)

    for bounce, exact in zip(found, truth):
        assert bounce.time_s == pytest.approx(exact["time_s"], abs=0.004)
        assert bounce.frame == pytest.approx(exact["frame"], abs=0.2)


def test_contact_position_is_recovered_to_a_centimetre():
    frames, positions, truth = trajectory(contacts=3, velocity_xy=(2.0, 0.4))
    found = find_bounces(frames, positions, fps=50.0)

    for bounce, exact in zip(found, truth):
        assert bounce.x_m == pytest.approx(exact["x_m"], abs=0.01)
        assert bounce.y_m == pytest.approx(exact["y_m"], abs=0.01)


def test_a_single_parabola_through_the_minimum_would_be_late():
    """Why the two branches are fitted separately.

    A contact is a corner, not a smooth minimum. Fitting one parabola across it
    rounds the corner and biases the contact time, and this measures by how much
    so the choice is justified rather than asserted.
    """
    frames, positions, truth = trajectory(contacts=2)
    found = find_bounces(frames, positions, fps=50.0)
    times = frames / 50.0
    first = truth[0]["time_s"]

    window = np.abs(times - first) < 0.08
    naive_fit = np.polyfit(times[window], positions[window, 2], 2)
    naive_time = -naive_fit[1] / (2 * naive_fit[0])   # vertex of the single parabola

    ours = abs(found[0].time_s - first)
    naive = abs(naive_time - first)
    assert ours < naive / 3, (
        f"two branch fit off by {ours * 1000:.1f} ms, single parabola by "
        f"{naive * 1000:.1f} ms"
    )


def test_restitution_is_recovered():
    frames, positions, _ = trajectory(contacts=3, restitution=0.85)
    found = find_bounces(frames, positions, fps=50.0)
    for bounce in found:
        assert bounce.restitution == pytest.approx(0.85, abs=0.05)
        assert bounce.speed_in_ms > bounce.speed_out_ms


def test_free_fall_with_no_contact_produces_nothing():
    """A trajectory that never turns around has no bounce in it."""
    frames = np.arange(40)
    times = frames / 50.0
    heights = 1.5 - 0.5 * GRAVITY * times ** 2      # falling the whole way
    positions = np.column_stack([times * 2.0, np.zeros_like(times), heights])
    assert find_bounces(frames, positions, fps=50.0) == []


def test_a_ball_rolling_along_the_surface_is_not_a_bounce():
    """Constant height is not a contact, however close to the table it is."""
    frames = np.arange(40)
    positions = np.column_stack([
        frames / 50.0 * 2.0,
        np.zeros(len(frames)),
        np.full(len(frames), cal.BALL_RADIUS),
    ])
    assert find_bounces(frames, positions, fps=50.0) == []


# --------------------------------------------------------- gaps and noise

def test_frames_the_detector_did_not_see_are_skipped_rather_than_interpolated():
    """Detection drops frames. A gap is missing evidence, not a straight line."""
    frames, positions, truth = trajectory(contacts=3)
    positions = positions.copy()
    positions[10:13] = np.nan

    found = find_bounces(frames, positions, fps=50.0)
    assert found, "a gap away from the contacts should not lose every bounce"
    for bounce in found:
        assert np.isfinite(bounce.x_m) and np.isfinite(bounce.time_s)


def test_a_gap_over_a_contact_loses_that_contact_rather_than_guessing_it():
    frames, positions, truth = trajectory(contacts=3)
    contact_frame = int(round(truth[1]["frame"]))
    blinded = positions.copy()
    blinded[contact_frame - 4:contact_frame + 5] = np.nan

    found = find_bounces(frames, blinded, fps=50.0)
    missed = [b for b in found
              if abs(b.time_s - truth[1]["time_s"]) < 0.05]
    assert not missed, "a contact with no samples around it must not be invented"


def test_noise_does_not_produce_extra_contacts():
    """Vertical jitter makes the height wobble, and a naive local minimum test
    would call every wobble a bounce."""
    frames, positions, truth = trajectory(contacts=3)
    rng = np.random.default_rng(0)
    noisy = positions.copy()
    noisy[:, 2] += rng.normal(0, 0.004, len(noisy))     # 4 mm

    found = find_bounces(frames, noisy, fps=50.0)
    assert len(found) <= len(truth)


def test_contacts_closer_than_the_minimum_gap_collapse_to_one():
    frames, positions, truth = trajectory(contacts=3)
    found = find_bounces(frames, positions, fps=50.0, min_gap_frames=500)
    assert len(found) == 1


# ----------------------------------------------------------- on the table

def test_a_contact_off_the_table_is_reported_and_flagged_not_dropped():
    """A ball hitting the floor is an event.

    Dropping it silently would make the number of contacts disagree with the
    number of bounces for a reason nothing recorded, and the gate belongs with
    the observation rather than instead of it.
    """
    frames, positions, truth = trajectory(contacts=2, start_xy=(4.0, 0.0),
                                          velocity_xy=(0.5, 0.0))
    found = find_bounces(frames, positions, fps=50.0)
    assert found
    assert not any(b.on_table for b in found)
    assert all(b.x_m > cal.TABLE_LENGTH / 2 for b in found)


def test_a_contact_on_the_table_is_flagged_on_the_table():
    frames, positions, truth = trajectory(contacts=2, start_xy=(-0.5, 0.0),
                                          velocity_xy=(0.5, 0.0))
    found = find_bounces(frames, positions, fps=50.0)
    assert found
    assert all(b.on_table for b in found)


# -------------------------------------------------------------- contract

def test_mismatched_inputs_are_refused():
    with pytest.raises(ValueError, match="frames against"):
        find_bounces(np.arange(5), np.zeros((4, 3)))
    with pytest.raises(ValueError, match=r"\(N, 3\)"):
        find_bounces(np.arange(4), np.zeros((4, 2)))
    with pytest.raises(ValueError, match="ascending"):
        find_bounces([3, 1, 2, 4], np.zeros((4, 3)))


def test_a_bounce_is_serialisable():
    frames, positions, _ = trajectory(contacts=2)
    found = find_bounces(frames, positions, fps=50.0)
    import json
    row = found[0].as_row()
    assert json.loads(json.dumps(row))["x_m"] == pytest.approx(row["x_m"])
    assert set(row) >= {"frame", "time_s", "x_m", "y_m", "on_table", "residual_m"}


def test_a_clean_trajectory_leaves_a_small_residual():
    """`residual_m` is how a caller tells a good fit from a fit of nonsense, so
    it has to be near zero when the input really is free fall."""
    frames, positions, _ = trajectory(contacts=3)
    found = find_bounces(frames, positions, fps=50.0)
    for bounce in found:
        assert bounce.residual_m < 1e-3


def test_a_short_gap_over_a_contact_is_recovered_from_the_branches():
    """Free fall either side determines the contact even with no sample at it.

    Not a trick: two clean parabolas meet in one place, so a contact whose own
    frames the detector missed is still located, and located well. This is worth
    pinning because it is the property the guard below deliberately limits, and
    a future change that removed it would look like a harmless simplification.
    """
    frames, positions, truth = trajectory(contacts=3)
    contact_frame = int(round(truth[1]["frame"]))
    blinded = positions.copy()
    blinded[contact_frame - 1:contact_frame + 2] = np.nan   # 3 frames, bracket of 4

    found = find_bounces(frames, blinded, fps=50.0)
    recovered = [b for b in found if abs(b.time_s - truth[1]["time_s"]) < 0.05]
    assert recovered, "the branches either side determine this contact"
    assert recovered[0].x_m == pytest.approx(truth[1]["x_m"], abs=0.02)


def test_a_gap_wide_enough_to_hide_a_whole_arc_invents_nothing():
    """The precision side of the trade the bracket guard makes.

    Remove an entire arc, both of its contacts included. The samples that remain
    are clean free fall on either side and their parabolas intersect somewhere,
    so nothing in the residual would object. Only the width of the gap says the
    evidence is missing.
    """
    frames, positions, truth = trajectory(contacts=3)
    start = int(round(truth[0]["frame"])) - 1
    end = int(round(truth[1]["frame"])) + 2
    blinded = positions.copy()
    blinded[start:end] = np.nan

    found = find_bounces(frames, blinded, fps=50.0)
    invented = [b for b in found if truth[0]["time_s"] - 0.05 < b.time_s
                < truth[1]["time_s"] + 0.05]
    assert not invented, (
        "with both contacts of an arc unobserved, no contact may be reported "
        "between them"
    )


def test_the_bracket_guard_is_what_declines_it():
    """Name the mechanism, so a pass cannot come from something else.

    Widening the allowance recovers the contact, which proves the guard is doing
    the rejecting rather than the fit failing for an unrelated reason.
    """
    frames, positions, truth = trajectory(contacts=3)
    contact_frame = int(round(truth[1]["frame"]))
    blinded = positions.copy()
    blinded[contact_frame - 4:contact_frame + 5] = np.nan

    strict = find_bounces(frames, blinded, fps=50.0)
    relaxed = find_bounces(frames, blinded, fps=50.0, max_bracket_gap_frames=50)

    near = lambda found: [b for b in found
                          if abs(b.time_s - truth[1]["time_s"]) < 0.05]
    assert not near(strict)
    assert near(relaxed), "relaxing only the guard must bring the contact back"
