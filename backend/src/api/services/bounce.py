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

Until 2026-08-12 that description was the intent and not the code, which instead
asked when each branch crossed a fixed absolute height and averaged the two
answers. The two agree while heights are trustworthy and part company when they
are not, which is what uplift's reconstructions turned out to be: 6 of 16 real
contacts were refused because a distorted branch fit turned around above 0.02 m
and so never crossed it. The branches are now intersected with each other, and
`CONTACT_TOLERANCE_M` carries the separate question of whether the contact
happened near the table, which nothing here previously asked at all.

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

# How far from the playing surface the two branches may meet and still be
# called a contact.
#
# **New on 2026-08-12, and it is the first guard of its kind here rather than a
# replacement for one.** Until then a contact was located by asking when each
# fitted branch crossed `contact_height_m` exactly. That was described as also
# refusing a trajectory that never touched, and measurement shows it did not:
# handed an arc turning around 0.5 m above the table, the old code reported a
# contact, at a plausible time, with a restitution of 0.943. It could hardly do
# otherwise, since a descending branch extrapolated forward keeps falling and
# reaches any height below it, and an ascending branch extrapolated backwards
# came from below. **There was no check that a contact happened near the table.**
#
# What the old crossing did do was fail when a branch fit was distorted enough
# to turn around above `contact_height_m`, which is what uplift's reconstructed
# heights produce and is how 6 of 16 real contacts came to be refused. That is a
# failure driven by fitted curvature, not by a constant offset: on a clean
# parabola the old code tolerated an offset of 5 cm without noticing.
#
# So the change is two separate things. The contact is now where the branches
# meet, which is what this module always claimed and does not depend on either
# branch reaching an absolute height. And whether it happened near the table is
# now asked explicitly, here, which is a check the module did not previously
# have.
#
# **One ball diameter, and it is a physical bound rather than a fitted one.** A
# contact means the ball touched, so its centre was one radius up; twice that
# allows for the ball being mislocated by its own size and no more. Chosen on
# that reasoning rather than by trying values against a recovery rate that was
# already known.
#
# **The cost, which is real and is the opposite of the old behaviour.** This
# introduces a ceiling the old code did not have: a trajectory whose heights are
# biased more than this above the surface loses its contacts entirely, where the
# old code would have found them. Measured against uplift on 2026-08-12, the
# branches met between 0.0022 and 0.0442 m across 16 contacts, so the tightest
# case cleared this bound by 15.8 mm. That margin is finite, it is a property of
# the reconstruction rather than of this module, and `Bounce.contact_height_m`
# is reported so a caller can watch it rather than discover it as a silent loss
# of recall.
CONTACT_TOLERANCE_M = 2 * BALL_RADIUS

# Below this, the two fitted branches have effectively the same curvature and
# their difference is a straight line. That is the physically correct case
# rather than a degenerate one, since both branches are free fall, so it is
# handled rather than refused.
_CURVATURE_EPSILON = 1e-9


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
    contact_height_m: float  # height the two branches met at, above the surface

    # `contact_height_m` costs nothing, because intersecting the branches
    # produces it whether or not anyone asks. It is reported because it is the
    # quantity whose drift hid a defect in this module for a whole phase: on
    # exact input it sits at BALL_RADIUS and says nothing, and on a
    # reconstruction it is the direct read on how far the heights are off. A
    # caller comparing it against BALL_RADIUS across a rally is measuring the
    # trajectory's vertical bias without needing ground truth.

    def as_row(self) -> dict:
        return asdict(self)


def _fit_height(times, heights):
    """Least squares parabola through (t, z). Returns coefficients of a t^2+b t+c."""
    return np.polyfit(times, heights, 2)


def _branch_intersection(down, up):
    """Times where the two fitted branches cross each other.

    The contact is where the descending free fall meets the ascending one, which
    is what this module's description of a contact as a corner already means.
    Returns every real solution; the caller picks the one adjacent to the
    candidate sample.

    **Solved in the numerically stable form on purpose.** Both branches have the
    curvature of gravity, so the quadratic coefficients nearly cancel and the
    leading coefficient of the difference is small. That is the physical case
    rather than an edge case, and the textbook `(-b +- sqrt(d)) / 2a` loses most
    of its significant figures in exactly that regime.
    """
    a = down[0] - up[0]
    b = down[1] - up[1]
    c = down[2] - up[2]

    if abs(a) < _CURVATURE_EPSILON:
        # Equal curvature: the difference is a line and there is one crossing.
        if abs(b) < _CURVATURE_EPSILON:
            return []
        return [-c / b]

    discriminant = b * b - 4 * a * c
    if discriminant < 0:
        return []
    root = np.sqrt(discriminant)
    # One root from the well conditioned branch, the other from the product of
    # the roots, so neither is computed by subtracting near equal numbers.
    helper = -(b + np.copysign(root, b)) / 2.0
    solutions = [helper / a]
    if helper != 0.0:
        solutions.append(c / helper)
    return solutions


def find_bounces(frames, positions_xyz, fps: float = 50.0,
                 contact_height_m: float = BALL_RADIUS,
                 min_gap_frames: int = MIN_GAP_FRAMES,
                 branch_samples: int = BRANCH_SAMPLES,
                 max_bracket_gap_frames: int = MAX_BRACKET_GAP_FRAMES,
                 contact_tolerance_m: float = CONTACT_TOLERANCE_M) -> list[Bounce]:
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
        contact_tolerance_m: how far from `contact_height_m` the two branches
            may meet and still be called a contact. See
            `CONTACT_TOLERANCE_M`, which is where the reasoning is.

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
                         max_bracket_gap_frames, contact_tolerance_m)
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
            branch_samples, max_bracket_gap_frames, contact_tolerance):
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

    # The contact is where the two branches meet. Of the solutions, the one
    # adjacent to the candidate sample is the contact; the other belongs to
    # wherever the two parabolas happen to cross again, which is far away and
    # means nothing.
    solutions = [t for t in _branch_intersection(down, up) if np.isfinite(t)]
    if not solutions:
        return None
    contact_time = min(solutions, key=lambda t: abs(t - times[index]))

    # A crossing outside the samples that produced the two fits is
    # extrapolation, not a corner between them.
    if not times[before[0]] <= contact_time <= times[after[-1]]:
        return None

    # Both branches pass through this height by construction, so it is a
    # property of the trajectory rather than an assumption, and it is what says
    # whether the ball was near the table when it turned around.
    contact_height_m = float(np.polyval(down, contact_time))
    if abs(contact_height_m - contact_height) > contact_tolerance:
        return None

    speed_in = -(2 * down[0] * contact_time + down[1])   # downward, positive
    speed_out = 2 * up[0] * contact_time + up[1]         # upward, positive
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
        contact_height_m=contact_height_m,
    )


def _fps_from(frames, times) -> float:
    """Recover the frame rate from the two arrays, so `frame` and `time_s` agree
    however the caller scaled them."""
    return float((frames[-1] - frames[0]) / (times[-1] - times[0]))
