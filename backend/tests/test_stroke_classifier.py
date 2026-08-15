"""Stroke side on synthetic keypoint sequences.

Spec section 12 test 10 asks for exactly this, "on synthetic keypoint sequences,
including the facing-away left/right swap case", and it is the reason the
classifier could be built before a pose model was chosen: the geometry is
specified independently of whatever produces the joints.

**The swap is the test that matters.** A sign error in the facing check does not
raise. It returns a confident, well formed, exactly inverted answer for every
stroke played at one end of the table, and both halves of the corpus look
internally consistent. So the same physical stroke is built twice here, once
facing the camera and once facing away, and asserted to classify the same.

No number in this file is a measurement. The thresholds are unmeasured by
construction, and these fixtures are built well clear of them so they test the
geometry rather than the knobs.
"""

from __future__ import annotations

import pytest

from src.api.services.stroke import (
    DEFAULT_MIDLINE_FRACTION,
    classify,
    facing_camera,
    playing_hand_from_reach,
)
from src.engines.pose import (
    LEFT_HIP,
    LEFT_SHOULDER,
    LEFT_WRIST,
    N_KEYPOINTS,
    RIGHT_HIP,
    RIGHT_SHOULDER,
    RIGHT_WRIST,
    Keypoint,
    Pose,
)


def make_pose(overrides: dict[int, tuple[float, float]], score: float = 0.9) -> Pose:
    """A pose with every joint present, overridden where a test cares.

    Joints default to the origin with a real score rather than being absent, so
    a test that forgets one gets a wrong answer rather than an `unknown` that
    silently passes for the wrong reason.
    """
    # Hips default below the shoulders so a torso exists. Without them the
    # facing test has no scale and every pose reads as unreadable, which would
    # make the swap tests pass for the wrong reason.
    points = [Keypoint(0.0, 0.0, score) for _ in range(N_KEYPOINTS)]
    points[LEFT_HIP] = Keypoint(520.0, 480.0, score)
    points[RIGHT_HIP] = Keypoint(480.0, 480.0, score)
    for index, (x, y) in overrides.items():
        points[index] = Keypoint(x, y, score)
    return Pose(frame_idx=0, keypoints=tuple(points), score=0.95)


def facing_camera_pose(**kw) -> Pose:
    """Facing the camera: the image is mirrored, so left shoulder sits right."""
    return make_pose({
        LEFT_SHOULDER: (560.0, 300.0),
        RIGHT_SHOULDER: (440.0, 300.0),
        LEFT_WRIST: (600.0, 380.0),
        RIGHT_WRIST: (400.0, 380.0),
        **kw,
    })


def facing_away_pose(**kw) -> Pose:
    """Facing away: not mirrored, so left shoulder sits left."""
    return make_pose({
        LEFT_SHOULDER: (440.0, 300.0),
        RIGHT_SHOULDER: (560.0, 300.0),
        LEFT_WRIST: (400.0, 380.0),
        RIGHT_WRIST: (600.0, 380.0),
        **kw,
    })


# --------------------------------------------------------------------------
# Facing
# --------------------------------------------------------------------------


def test_facing_is_read_from_shoulder_order():
    assert facing_camera(facing_camera_pose()) is True
    assert facing_camera(facing_away_pose()) is False


def test_an_edge_on_player_has_no_readable_facing():
    """The sign of a near zero difference is noise, and it flips the answer."""
    edge_on = make_pose({
        LEFT_SHOULDER: (501.0, 300.0),
        RIGHT_SHOULDER: (499.0, 300.0),
        LEFT_WRIST: (520.0, 380.0),
        RIGHT_WRIST: (480.0, 380.0),
    })
    assert facing_camera(edge_on) is None


def test_an_edge_on_player_is_unknown_rather_than_guessed():
    edge_on = make_pose({
        LEFT_SHOULDER: (501.0, 300.0),
        RIGHT_SHOULDER: (499.0, 300.0),
        LEFT_WRIST: (520.0, 380.0),
        RIGHT_WRIST: (480.0, 380.0),
    })
    call = classify(edge_on, ball_x=800.0, ball_y=380.0, handedness="right")
    assert call.side == "unknown"
    assert "edge on" in call.reason


# --------------------------------------------------------------------------
# The swap
# --------------------------------------------------------------------------


def test_the_same_stroke_classifies_the_same_facing_either_way():
    """The case the spec names, and the reason this file exists.

    A right hander meeting the ball on their own right side is playing a
    forehand at both ends of the table. Facing the camera that ball is at low
    image x; facing away it is at high image x. A classifier that ignored facing
    would call one of them a backhand and look entirely consistent doing it.
    """
    toward = classify(
        facing_camera_pose(), ball_x=300.0, ball_y=380.0, handedness="right",
    )
    away = classify(
        facing_away_pose(), ball_x=700.0, ball_y=380.0, handedness="right",
    )

    assert toward.side == "forehand", toward.reason
    assert away.side == "forehand", away.reason
    assert toward.facing_camera is True
    assert away.facing_camera is False


def test_the_mirrored_stroke_is_a_backhand_at_both_ends():
    toward = classify(
        facing_camera_pose(), ball_x=700.0, ball_y=380.0, handedness="right",
    )
    away = classify(
        facing_away_pose(), ball_x=300.0, ball_y=380.0, handedness="right",
    )
    assert toward.side == "backhand", toward.reason
    assert away.side == "backhand", away.reason


def test_ignoring_facing_would_invert_one_end():
    """Names the defect rather than only preventing it.

    The same image side ball is a forehand at one end and a backhand at the
    other. Anything that classified on image x alone would have to give these
    two the same answer, so this asserts they differ.
    """
    toward = classify(
        facing_camera_pose(), ball_x=300.0, ball_y=380.0, handedness="right",
    )
    away = classify(
        facing_away_pose(), ball_x=300.0, ball_y=380.0, handedness="right",
    )
    assert toward.side == "forehand"
    assert away.side == "backhand"
    assert toward.side != away.side


# --------------------------------------------------------------------------
# Handedness
# --------------------------------------------------------------------------


def test_a_left_hander_mirrors_a_right_hander_on_the_same_ball():
    right = classify(
        facing_camera_pose(), ball_x=300.0, ball_y=380.0, handedness="right",
    )
    left = classify(
        facing_camera_pose(), ball_x=300.0, ball_y=380.0, handedness="left",
    )
    assert right.side == "forehand"
    assert left.side == "backhand"


def test_the_playing_hand_is_inferred_from_the_nearer_wrist():
    """Sound on a backhand too, where the racket hand crosses the body."""
    pose = facing_camera_pose()
    # Ball out at low image x, which is where the right wrist is.
    assert playing_hand_from_reach(pose, 300.0, 380.0) == "right"
    assert playing_hand_from_reach(pose, 700.0, 380.0) == "left"


def test_hands_too_close_together_give_no_playing_hand():
    pose = make_pose({
        LEFT_SHOULDER: (560.0, 300.0),
        RIGHT_SHOULDER: (440.0, 300.0),
        LEFT_WRIST: (505.0, 380.0),
        RIGHT_WRIST: (495.0, 380.0),
    })
    assert playing_hand_from_reach(pose, 500.0, 500.0) is None

    call = classify(pose, ball_x=900.0, ball_y=380.0)
    assert call.side == "unknown"
    assert "which hand" in call.reason


# --------------------------------------------------------------------------
# Ambiguity, logged rather than forced
# --------------------------------------------------------------------------


def test_a_ball_met_in_front_of_the_body_is_unknown_not_a_weak_forehand():
    """Spec section 11: log ambiguous rather than forcing a two class call."""
    pose = facing_camera_pose()
    # Shoulders span 120 px, so the midline band is 0.25 * 120 = 30 px either
    # way. 510 sits 10 px off the midline at 500, well inside it.
    call = classify(pose, ball_x=510.0, ball_y=380.0, handedness="right")
    assert call.side == "unknown"
    assert call.margin < DEFAULT_MIDLINE_FRACTION


def test_the_margin_grows_with_distance_from_the_midline():
    pose = facing_camera_pose()
    near = classify(pose, ball_x=440.0, ball_y=380.0, handedness="right")
    far = classify(pose, ball_x=200.0, ball_y=380.0, handedness="right")
    assert far.margin > near.margin
    # And it is expressed in shoulder widths, so it is scale free: 500 - 200 is
    # 300 px against a 120 px shoulder span.
    assert far.margin == pytest.approx(2.5)


def test_the_margin_is_unchanged_by_camera_distance():
    """Scale free, because it is normalised by the player's own shoulders.

    A pixel threshold would classify differently on a close up and a wide shot
    of the identical stroke.
    """
    wide = make_pose({
        LEFT_SHOULDER: (530.0, 300.0),
        RIGHT_SHOULDER: (470.0, 300.0),
        LEFT_WRIST: (545.0, 340.0),
        RIGHT_WRIST: (455.0, 340.0),
    })
    close = facing_camera_pose()

    wide_call = classify(wide, ball_x=350.0, ball_y=340.0, handedness="right")
    close_call = classify(close, ball_x=200.0, ball_y=380.0, handedness="right")

    assert wide_call.side == close_call.side == "forehand"
    assert wide_call.margin == pytest.approx(close_call.margin)


# --------------------------------------------------------------------------
# Missing input
# --------------------------------------------------------------------------


def test_invisible_shoulders_give_unknown():
    pose = make_pose({
        LEFT_SHOULDER: (560.0, 300.0),
        RIGHT_SHOULDER: (440.0, 300.0),
    }, score=0.05)
    call = classify(pose, ball_x=200.0, ball_y=380.0, handedness="right")
    assert call.side == "unknown"
    assert "shoulders" in call.reason


def test_a_pose_must_carry_every_coco_joint():
    """A short keypoint list is a different convention, not a partial pose."""
    with pytest.raises(ValueError, match="COCO order"):
        Pose(frame_idx=0, keypoints=(Keypoint(0, 0, 1),), score=0.9)
