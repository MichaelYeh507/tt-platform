"""Bounce detection from a 3D ball trajectory.

Spec section 13 orders Phase 2 as detection, calibration, **uplift**, bounce
detection. That order is deliberate and this module depends on it: a bounce is
a fact about height, and height is what a single camera does not measure. In
image space a ball moving away from the camera rises up the frame while
descending in the world, so a local extremum in image y is not a bounce and
looking for one there conflates two motions. Given a 3D trajectory the same
question is almost trivial, which is the argument for doing uplift first.

What a bounce is, physically. Between contacts the ball is in free fall, so its
height is quadratic in time and its horizontal motion is linear. At a contact
the vertical velocity reverses and loses some fraction of its magnitude, which
makes the trajectory a **corner** rather than a smooth minimum. That distinction
sets the method: fitting one parabola through the minimum would round the corner
off and put the contact in the wrong place, so the two branches are fitted
separately and the contact is where they meet.

Drag and spin are ignored. Over the 50 to 100 ms either side of a contact that
this fits, a table tennis ball's trajectory departs from a parabola by far less
than the detector's own resolution, and modelling either would mean fitting
parameters this project has no ground truth for. The cost is stated rather than
absorbed: on a heavily cut or looped ball the fitted branches are slightly
wrong, and `residual_m` is what exposes it.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np

from src.api.services.calibration import BALL_RADIUS, is_on_table

# Standard gravity. The ball is in free fall between contacts, so this is the
# curvature the fits should recover, and how far they miss it is a check on the
# trajectory rather than a parameter to tune.
GRAVITY = 9.80665

# A rally's contacts are hundreds of milliseconds apart. Anything closer is one
# contact detected twice through noise in the vertical velocity, not a second
# bounce. Five frames at 50 fps is 100 ms, comfortably below a real gap and
# comfortably above the jitter.
MIN_GAP_FRAMES = 5

# How far apart the samples bracketing a contact may be before the contact is
# declined for want of evidence.
#
# Free fall on both sides determines a contact even when the contact's own
# frames are missing, and the detector will happily recover one from a gap. That
# is a real property and not a trick: two clean parabolas intersect in one
# place. The hazard is that it does not stop being confident when the gap is
# wide enough to have hidden a **whole arc**, and then it reports a contact that
# never happened, sitting between two branches belonging to different bounces.
# `residual_m` cannot catch that, because each branch on its own is clean.
#
# An arc needs about six frames at 50 fps before either of its contacts is
# resolvable, so a bracket wider than that could conceal one. Declining there
# trades recall for precision on purpose, for the same reason off table bounces
# are excluded rather than clamped: a fabricated observation is worse than a
# missing one, because it enters the numerator and the denominator both.
MAX_BRACKET_GAP_FRAMES = 6

# Samples fitted on each side of a contact. Four is the fewest that
# overdetermines a three parameter parabola, so the residual means something.
BRANCH_SAMPLES = 4


@dataclass(frozen=True)
class Bounce:
    """One contact with the table.

    `frame` is fractional: the contact almost never coincides with a sample, and
    rounding it to the nearest frame would throw away most of the timing
    precision the fit provides.
    """

    frame: float
    time_s: float
    x_m: float
    y_m: float
    on_table: bool
    speed_in_ms: float       # downward vertical speed entering the contact
    speed_out_ms: float      # upward vertical speed leaving it
    restitution: float       # speed_out / speed_in
    residual_m: float        # worst departure of the fitted branches from the samples

    def as_row(self) -> dict:
        return asdict(self)


def _fit_height(times, heights):
    """Least squares parabola through (t, z). Returns coefficients of a t^2+b t+c."""
    return np.polyfit(times, heights, 2)


def _crossing_after(coefficients, height, t_from, descending: bool):
    """When the fitted parabola passes through `height`.

    Two roots exist; the descending branch wants the later one and the ascending
    branch the earlier one, because those are the ones adjacent to the contact.
    Returns None when the branch never reaches the contact height, which happens
    on a trajectory that did not actually touch.
    """
    a, b, c = coefficients
    if abs(a) < 1e-12:
        return None
    discriminant = b * b - 4 * a * (c - height)
    if discriminant < 0:
        return None
    root = np.sqrt(discriminant)
    roots = sorted([(-b - root) / (2 * a), (-b + root) / (2 * a)])
    # Gravity is negative curvature, so the later root is the descending pass.
    return roots[1] if descending else roots[0]


def find_bounces(frames, positions_xyz, fps: float = 50.0,
                 contact_height_m: float = BALL_RADIUS,
                 min_gap_frames: int = MIN_GAP_FRAMES,
                 branch_samples: int = BRANCH_SAMPLES,
                 max_bracket_gap_frames: int = MAX_BRACKET_GAP_FRAMES) -> list[Bounce]:
    """Find contacts with the table in a 3D trajectory.

    Args:
        frames: length N frame indices, ascending. Gaps are allowed.
        positions_xyz: (N, 3) metres in the surface frame, so z is height above
            the playing surface and z = BALL_RADIUS is a ball resting on it.
            Rows may be NaN where the ball was not detected.
        fps: frames per second, to convert frame indices to seconds.
        contact_height_m: height of the ball centre at contact.
        min_gap_frames: contacts closer than this are one contact, not two.
        branch_samples: samples fitted either side of the contact.
        max_bracket_gap_frames: decline a contact whose bracketing samples are
            further apart than this, because a wide gap can hide a whole arc
            and the fit would report a bounce that never happened.

    Returns:
        Bounces in frame order. Each carries `on_table`, so a contact off the
        table is reported and flagged rather than dropped: a ball hitting the
        floor or the net cord is an event, and silently discarding it would make
        the count of contacts disagree with the count of bounces for a reason
        nothing recorded.
    """
    frames = np.asarray(frames, dtype=np.float64)
    positions = np.asarray(positions_xyz, dtype=np.float64)
    if positions.ndim != 2 or positions.shape[1] != 3:
        raise ValueError(f"positions must be (N, 3), got {positions.shape}")
    if len(frames) != len(positions):
        raise ValueError(f"{len(frames)} frames against {len(positions)} positions")
    if np.any(np.diff(frames) <= 0):
        raise ValueError("frames must be strictly ascending")

    usable = np.isfinite(positions).all(axis=1)
    if usable.sum() < 2 * branch_samples:
        return []

    times = frames / fps
    heights = positions[:, 2]

    found: list[Bounce] = []
    for index in _candidates(heights, usable):
        bounce = _refine(index, frames, times, positions, usable,
                         contact_height_m, branch_samples,
                         max_bracket_gap_frames)
        if bounce is None:
            continue
        if found and bounce.frame - found[-1].frame < min_gap_frames:
            # Keep whichever fit the samples better rather than whichever came
            # first, since the duplicate is usually the worse of the two.
            if bounce.residual_m < found[-1].residual_m:
                found[-1] = bounce
            continue
        found.append(bounce)
    return found


def _candidates(heights, usable):
    """Indices where the ball stopped descending and began ascending.

    Reads the sign of the vertical step rather than comparing a sample to its
    neighbours, because a flat pair at the bottom of a bounce is common and a
    strict local minimum test misses it.
    """
    indices = np.flatnonzero(usable)
    for position in range(1, len(indices) - 1):
        previous, current, following = indices[position - 1:position + 2]
        descending = heights[current] - heights[previous]
        ascending = heights[following] - heights[current]
        if descending <= 0 and ascending > 0:
            yield current


def _refine(index, frames, times, positions, usable, contact_height,
            branch_samples, max_bracket_gap_frames):
    """Locate the contact by intersecting the two free fall branches."""
    indices = np.flatnonzero(usable)
    at = int(np.flatnonzero(indices == index)[0])
    # The candidate sample is the one nearest the corner and is the one sample
    # that cannot be attributed to a branch: the contact falls between samples,
    # so the lowest one lies on whichever side the timing happened to put it.
    # Including it in the descending fit corrupts that fit whenever the contact
    # came first, which is about half the time and was found to lose two of five
    # contacts on a synthetic trajectory. Both branches therefore exclude it.
    before = indices[max(0, at - branch_samples):at]
    after = indices[at + 1:at + 1 + branch_samples]
    if len(before) < 3 or len(after) < 3:
        return None
    if frames[after[0]] - frames[before[-1]] > max_bracket_gap_frames:
        return None

    down = _fit_height(times[before], positions[before, 2])
    up = _fit_height(times[after], positions[after, 2])

    contact_down = _crossing_after(down, contact_height, times[index], descending=True)
    contact_up = _crossing_after(up, contact_height, times[index], descending=False)
    if contact_down is None or contact_up is None:
        return None

    # The two branches should agree on when the ball was at contact height. They
    # will not exactly, and the midpoint is the estimate.
    contact_time = (contact_down + contact_up) / 2.0

    speed_in = -(2 * down[0] * contact_down + down[1])   # downward, positive
    speed_out = 2 * up[0] * contact_up + up[1]           # upward, positive
    if speed_in <= 0 or speed_out <= 0:
        return None

    # Horizontal motion is linear between contacts, so a straight line through
    # the samples either side gives the position at the contact time.
    span = np.concatenate([before, after])
    x_m = float(np.polyval(np.polyfit(times[span], positions[span, 0], 1), contact_time))
    y_m = float(np.polyval(np.polyfit(times[span], positions[span, 1], 1), contact_time))

    residual = max(
        float(np.abs(np.polyval(down, times[before]) - positions[before, 2]).max()),
        float(np.abs(np.polyval(up, times[after]) - positions[after, 2]).max()),
    )

    return Bounce(
        frame=float(contact_time * _fps_from(frames, times)),
        time_s=float(contact_time),
        x_m=x_m,
        y_m=y_m,
        on_table=bool(is_on_table([[x_m, y_m]])[0]),
        speed_in_ms=float(speed_in),
        speed_out_ms=float(speed_out),
        restitution=float(speed_out / speed_in),
        residual_m=residual,
    )


def _fps_from(frames, times) -> float:
    """Recover the frame rate from the two arrays, so `frame` and `time_s` agree
    however the caller scaled them."""
    return float((frames[-1] - frames[0]) / (times[-1] - times[0]))
