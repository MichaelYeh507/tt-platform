"""Forehand or backhand, from a pose and where the ball was.

**The geometry.** A stroke is a forehand when the ball is met on the same side of
the body as the playing hand, and a backhand when the hand crosses the body to
reach it. So the classification needs three things: which side of the torso the
ball was on, which hand holds the racket, and **which way the player is facing**,
because the first is measured in image pixels and the answer depends on the
player's own left and right.

**The facing-away swap, which is the case spec section 12 test 10 names.** In
image space a player facing the camera appears mirrored: their right shoulder
sits at a *lower* x than their left. A player facing away does not. So

    facing the camera   <=>   left_shoulder.x > right_shoulder.x

and every lateral offset flips sign between the two. Getting this wrong does not
produce an error; it produces a confident, plausible, exactly inverted answer on
every stroke played at one end of the table, which is why it has its own test.

**Thresholds here are not measured, and that is stated rather than hidden.** No
pose model has been chosen, so there is no real keypoint data to characterise.
Two mitigations: every threshold is a named parameter with its reasoning, and
every one is **dimensionless**, expressed as a fraction of the player's own
shoulder width, so it does not encode a camera distance or a resolution. When a
pose engine exists these have to be calibrated against labeled strokes before any
number derived from them is quoted. `stroke_side_accuracy` is gated at 200 for
exactly that reason and currently has zero.

**Ambiguity is logged, never forced.** Spec section 11 asks for a two class
decision "with genuine boundary ambiguity, so log ambiguous rather than forcing a
call". A ball met square in front of the body is not weakly a forehand; it is a
case the geometry does not separate, and `unknown` says so.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

from src.engines.pose import (
    LEFT_HIP,
    LEFT_SHOULDER,
    LEFT_WRIST,
    RIGHT_HIP,
    RIGHT_SHOULDER,
    RIGHT_WRIST,
    Pose,
    visible,
)

StrokeSide = Literal["forehand", "backhand", "unknown"]
Handedness = Literal["right", "left"]

# How far off the body midline the ball must be before the side is called, as a
# fraction of shoulder width. Reasoning, not measurement: a ball inside a
# quarter of a shoulder width of the midline is in front of the sternum, where
# a player can play either wing and where two labelers would disagree. It is the
# knob most likely to move once there is data.
DEFAULT_MIDLINE_FRACTION = 0.25

# How much wider one shoulder must sit than the other before facing is called.
# At exactly edge on the two shoulders project to the same x and the sign of the
# difference is noise, which would flip the answer. Also a fraction of shoulder
# width, and also unmeasured.
DEFAULT_FACING_FRACTION = 0.10

# Minimum keypoint confidence to use a joint at all.
DEFAULT_MIN_SCORE = 0.3


@dataclass(frozen=True)
class StrokeCall:
    """A classification, and enough to argue with it.

    `reason` exists because this classifier will be wrong sometimes and a
    labeler comparing it against their own call needs to see which step
    disagreed, not just the verdict.
    """

    side: StrokeSide
    # 0 at the midline, rising with the ball's distance from it. Not a
    # probability and deliberately not named one: nothing has calibrated it
    # against outcomes, so it orders strokes by how clear the geometry was and
    # means nothing on an absolute scale.
    margin: float
    reason: str
    facing_camera: Optional[bool] = None
    playing_hand: Optional[Handedness] = None


def _shoulder_width(pose: Pose, min_score: float) -> Optional[float]:
    left = visible(pose, LEFT_SHOULDER, min_score)
    right = visible(pose, RIGHT_SHOULDER, min_score)
    if left is None or right is None:
        return None
    width = abs(left.x - right.x)
    return width if width > 0 else None


def _torso_height(pose: Pose, min_score: float) -> Optional[float]:
    """Shoulder line to hip line, in pixels.

    The scale that survives a player turning. Shoulder width goes to zero as
    they turn edge on, which is exactly when a scale is needed, so it cannot be
    the reference for the facing test.
    """
    shoulders = [
        visible(pose, LEFT_SHOULDER, min_score),
        visible(pose, RIGHT_SHOULDER, min_score),
    ]
    hips = [
        visible(pose, LEFT_HIP, min_score),
        visible(pose, RIGHT_HIP, min_score),
    ]
    seen_shoulders = [k for k in shoulders if k is not None]
    seen_hips = [k for k in hips if k is not None]
    if not seen_shoulders or not seen_hips:
        return None

    shoulder_y = sum(k.y for k in seen_shoulders) / len(seen_shoulders)
    hip_y = sum(k.y for k in seen_hips) / len(seen_hips)
    height = abs(hip_y - shoulder_y)
    return height if height > 0 else None


def facing_camera(
    pose: Pose,
    min_score: float = DEFAULT_MIN_SCORE,
    facing_fraction: float = DEFAULT_FACING_FRACTION,
) -> Optional[bool]:
    """True when the player faces the camera, None when it cannot be told.

    None near edge on is the whole point. The sign of the shoulder difference is
    what flips left and right, so a coin flip here is a coin flip on the answer,
    and returning None sends the stroke to `unknown` instead.
    """
    left = visible(pose, LEFT_SHOULDER, min_score)
    right = visible(pose, RIGHT_SHOULDER, min_score)
    if left is None or right is None:
        return None

    separation = left.x - right.x

    # Normalised against torso HEIGHT, not against the shoulder separation.
    #
    # An earlier version divided the separation by itself, which is vacuous:
    # `abs(s) < f * abs(s)` is false for every f below 1, so the edge on guard
    # could never fire and a player square to the camera's line of sight was
    # given a confident facing from two pixels of noise. Caught by the edge on
    # test, which is the one case it had to handle.
    #
    # Torso height is the right scale because it is the one torso dimension that
    # does not collapse as the player turns. Shoulder width goes to zero at
    # exactly the angle being detected.
    scale = _torso_height(pose, min_score)
    if scale is None or scale <= 0:
        return None

    if abs(separation) < facing_fraction * scale:
        return None
    return separation > 0


def playing_hand_from_reach(
    pose: Pose, ball_x: float, ball_y: float,
    min_score: float = DEFAULT_MIN_SCORE,
) -> Optional[Handedness]:
    """Which hand met the ball, from whichever wrist is nearer it.

    Sound on both wings rather than only on forehands: on a backhand the racket
    hand crosses the body toward the ball, so it is still the nearer wrist. It
    fails when the hands are together, which is what the None is for.

    This is a fallback. A `players` row that records handedness is better, since
    it is one fact per player rather than a guess per stroke.
    """
    left = visible(pose, LEFT_WRIST, min_score)
    right = visible(pose, RIGHT_WRIST, min_score)
    if left is None and right is None:
        return None
    if left is None:
        return "right"
    if right is None:
        return "left"

    def d2(k) -> float:
        return (k.x - ball_x) ** 2 + (k.y - ball_y) ** 2

    left_d, right_d = d2(left), d2(right)
    width = _shoulder_width(pose, min_score)
    if width is not None:
        # Hands within a third of a shoulder width of each other, measured
        # through their distance to the ball, are not separable this way.
        if abs(left_d ** 0.5 - right_d ** 0.5) < width / 3.0:
            return None
    return "left" if left_d < right_d else "right"


def classify(
    pose: Pose,
    ball_x: float,
    ball_y: float,
    handedness: Optional[Handedness] = None,
    min_score: float = DEFAULT_MIN_SCORE,
    midline_fraction: float = DEFAULT_MIDLINE_FRACTION,
    facing_fraction: float = DEFAULT_FACING_FRACTION,
) -> StrokeCall:
    """Forehand, backhand, or unknown, for one contact.

    `handedness` overrides the per stroke reach heuristic when it is known.
    """
    width = _shoulder_width(pose, min_score)
    if width is None:
        return StrokeCall("unknown", 0.0, "shoulders not visible")

    left = visible(pose, LEFT_SHOULDER, min_score)
    right = visible(pose, RIGHT_SHOULDER, min_score)
    # `_shoulder_width` already proved both are visible.
    assert left is not None and right is not None

    faces_camera = facing_camera(pose, min_score, facing_fraction)
    if faces_camera is None:
        return StrokeCall(
            "unknown", 0.0,
            "player is edge on, so left and right cannot be told apart",
        )

    hand = handedness or playing_hand_from_reach(pose, ball_x, ball_y, min_score)
    if hand is None:
        return StrokeCall(
            "unknown", 0.0, "cannot tell which hand met the ball",
            facing_camera=faces_camera,
        )

    midline_x = (left.x + right.x) / 2.0
    lateral = ball_x - midline_x
    margin = abs(lateral) / width

    if margin < midline_fraction:
        return StrokeCall(
            "unknown", margin,
            "ball met in front of the body, where the wings are not separable",
            facing_camera=faces_camera, playing_hand=hand,
        )

    # The swap. Facing the camera the image is mirrored, so the player's right
    # is at lower x; facing away it is at higher x.
    on_player_right = lateral < 0 if faces_camera else lateral > 0

    if hand == "right":
        side: StrokeSide = "forehand" if on_player_right else "backhand"
    else:
        side = "backhand" if on_player_right else "forehand"

    return StrokeCall(
        side, margin,
        f"ball {margin:.2f} shoulder widths to the player's "
        f"{'right' if on_player_right else 'left'}, "
        f"{'facing camera' if faces_camera else 'facing away'}, {hand} handed",
        facing_camera=faces_camera, playing_hand=hand,
    )
