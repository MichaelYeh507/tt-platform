"""Rally segmentation, on constructed sequences.

Spec section 12 test 5 names the three cases and they are the first three
sections here: no rally, one continuous rally, and adjacent rallies with no gap
between them. The third is the interesting one and it is where the design's
main limitation lives, so it is asserted rather than described.

Two halves, separated on purpose. `spans_from_flags` is the grouping rule and
takes booleans, so every case can be written out by hand and read. `in_play_flags`
is the evidence rule and needs a camera, so it uses the same synthetic pinhole
camera `tests/test_calibration.py` builds, for the same reason: a fixture built
from the model under test cannot catch the model being wrong.

No database and no torch.
"""

from __future__ import annotations

import numpy as np
import pytest

from src.api.services import calibration as cal
from src.api.services import rally
from tests.test_calibration import Camera


def flags(pattern: str) -> tuple[list[int], list[bool]]:
    """`'...###...'` as (frames, flags). One character per frame from frame 0.

    Written this way because every case in this file is a shape, and a shape is
    easier to check by eye in one line than in a list of booleans.
    """
    return list(range(len(pattern))), [c == "#" for c in pattern]


# ------------------------------------------------------------- case 1: none

def test_no_rally_produces_no_spans():
    frames, in_play = flags("." * 200)
    assert rally.spans_from_flags(frames, in_play) == []


def test_evidence_too_sparse_to_open_a_span_produces_none():
    """Six frames of the last ten is the entry rule, so five never opens one.

    A stray plausible detection every other frame is what a crowd shot looks
    like when a spectator's shirt happens to sit on the right ray, and it must
    not accumulate into a rally no matter how long it goes on.
    """
    frames, in_play = flags("#." * 300)
    assert rally.spans_from_flags(frames, in_play) == []


def test_a_single_frame_of_evidence_produces_none():
    frames, in_play = flags("." * 50 + "#" + "." * 50)
    assert rally.spans_from_flags(frames, in_play) == []


# --------------------------------------------------- case 2: one continuous

def test_one_continuous_rally_is_one_span_covering_it():
    frames, in_play = flags("." * 30 + "#" * 120 + "." * 30)
    spans = rally.spans_from_flags(frames, in_play)
    assert len(spans) == 1
    assert (spans[0].start_frame, spans[0].end_frame) == (30, 149)
    assert spans[0].frames_total == 120
    assert spans[0].frames_in_play == 120


def test_a_rally_that_fills_the_whole_sequence_is_closed_at_the_end():
    """A span still open when the frames run out is closed at the last evidence,
    not dropped. The alternative loses the rally a clip ends in the middle of,
    which is a whole class of clip."""
    frames, in_play = flags("#" * 100)
    spans = rally.spans_from_flags(frames, in_play)
    assert len(spans) == 1
    assert (spans[0].start_frame, spans[0].end_frame) == (0, 99)


def test_a_span_ends_at_the_last_evidence_and_not_at_the_gap():
    """The end boundary is the last in play frame. The `exit_gap` frames that
    followed it are what proved the rally was over and are not part of it."""
    frames, in_play = flags("." * 20 + "#" * 100 + "." * 80)
    spans = rally.spans_from_flags(frames, in_play)
    assert spans[0].end_frame == 119


def test_dropouts_inside_a_rally_do_not_split_it():
    """The detector loses the ball for a few frames mid rally, at a contact or
    behind a player. Anything shorter than `exit_gap` stays inside the span."""
    pattern = "." * 20 + "#" * 40 + "." * 10 + "#" * 40 + "." * 40
    frames, in_play = flags(pattern)
    spans = rally.spans_from_flags(frames, in_play)
    assert len(spans) == 1
    assert (spans[0].start_frame, spans[0].end_frame) == (20, 109)
    # The support says the dropout happened, which the boundaries alone do not.
    assert spans[0].frames_total == 90
    assert spans[0].frames_in_play == 80


# ------------------------------------------------ case 3: adjacent, no gap

def test_two_rallies_separated_by_more_than_the_exit_gap_are_two_spans():
    pattern = "#" * 60 + "." * (rally.EXIT_GAP_FRAMES + 1) + "#" * 60
    frames, in_play = flags(pattern)
    spans = rally.spans_from_flags(frames, in_play)
    assert len(spans) == 2
    assert (spans[0].start_frame, spans[0].end_frame) == (0, 59)
    assert spans[1].start_frame == 60 + rally.EXIT_GAP_FRAMES + 1


def test_two_rallies_with_no_dead_frames_between_them_merge_into_one():
    """**The design's main limitation, asserted rather than described.**

    Two rallies that abut carry continuous evidence, so nothing in a per frame
    rule can separate them and this returns one span across both. That is the
    honest output: the alternative is to invent a boundary from a signal that is
    not there.

    It is not the common case. Between two real rallies come the point being
    scored, the ball being retrieved and the next serve being prepared, which is
    the 89.3 percent of broadcast footage that is not a rally, and the measured
    median gap between rally starts is 730 frames against a median rally of 105.
    A true zero gap needs the annotation itself to abut, and in the corpus it
    never does.

    What the merge costs when it happens is exactly two boundaries: the first
    rally's end and the second's start. Both are missed, and the merged span
    contributes one false start and one false end nowhere near them, so Phase 4
    counts it four times over. That is the right accounting and it is why this
    is asserted here rather than left as a note.
    """
    frames, in_play = flags("#" * 120)
    spans = rally.spans_from_flags(frames, in_play)
    assert len(spans) == 1
    assert (spans[0].start_frame, spans[0].end_frame) == (0, 119)


def test_the_gap_that_splits_is_exactly_exit_gap_frames():
    """The boundary of the rule, both sides of it, so the comparison cannot
    drift by one without a test saying so. `exit_gap` frames carrying no
    evidence end a rally; one fewer does not."""
    for gap, expected in ((rally.EXIT_GAP_FRAMES - 1, 1),
                          (rally.EXIT_GAP_FRAMES, 2)):
        pattern = "#" * 60 + "." * gap + "#" * 60
        frames, in_play = flags(pattern)
        spans = rally.spans_from_flags(frames, in_play, min_span=10)
        assert len(spans) == expected, f"gap {gap}"


# ------------------------------------------------------------ the entry rule

def test_a_span_starts_at_the_first_evidence_in_the_window_that_opened_it():
    """Not at the frame the entry rule fired on. The rule needs six frames of
    the last ten before it is willing to open a rally, and by then the rally has
    been going for those frames; starting the span where the rule fired would
    put every boundary systematically late by the length of the window."""
    frames, in_play = flags("." * 40 + "#" * 60 + "." * 40)
    spans = rally.spans_from_flags(frames, in_play)
    assert spans[0].start_frame == 40


def test_evidence_that_is_dense_but_not_contiguous_still_opens_a_span():
    pattern = "." * 20 + ("##." * 40) + "." * 40
    frames, in_play = flags(pattern)
    spans = rally.spans_from_flags(frames, in_play)
    assert len(spans) == 1
    assert spans[0].start_frame == 20


def test_the_entry_window_is_a_window_and_not_a_total():
    """Six frames spread over 40 do not open a rally even though six is the
    count the rule names. The window is what makes it a rate."""
    frames, in_play = flags(("#" + "." * 6) * 8 + "." * 40)
    assert rally.spans_from_flags(frames, in_play) == []


# ------------------------------------------------------------ short spans

def test_a_span_shorter_than_the_floor_is_dropped():
    frames, in_play = flags("." * 20 + "#" * 8 + "." * 60)
    assert rally.spans_from_flags(frames, in_play, enter_min=6) == []


def test_the_floor_keeps_the_shortest_rally_the_holdout_videos_annotate():
    """34 frames is the shortest annotated span in videos 01, 03 and 10, and 29
    is the shortest outside them that a serve fits in. The floor sits below both.

    It does not sit below every annotated span. One span in video 101 is 6
    frames, which this would discard, and the module says so rather than the
    floor being lowered to admit 0.12 seconds of footage as a rally."""
    assert rally.MIN_SPAN_FRAMES < 29
    frames, in_play = flags("." * 20 + "#" * 34 + "." * 60)
    spans = rally.spans_from_flags(frames, in_play)
    assert len(spans) == 1 and spans[0].frames_total == 34


def test_a_floor_below_two_frames_is_refused():
    """`rallies` has `check (end_frame > start_frame)`, so a one frame span
    cannot be written at all and producing one would fail at the database."""
    frames, in_play = flags("#" * 50)
    with pytest.raises(ValueError, match="end_frame > start_frame"):
        rally.spans_from_flags(frames, in_play, min_span=1)


# ------------------------------------------------------------ frame holes

def test_missing_frames_are_absence_of_evidence_and_close_a_span():
    """A frame the detector wrote no row for is not a frame the ball was seen
    in. The gap is counted in frame indices, so a hole ends a rally exactly as a
    run of negative frames would."""
    first = list(range(0, 60))
    second = list(range(60 + rally.EXIT_GAP_FRAMES + 1, 60 + rally.EXIT_GAP_FRAMES + 61))
    frames = first + second
    spans = rally.spans_from_flags(frames, [True] * len(frames))
    assert len(spans) == 2
    assert spans[0].end_frame == 59
    assert spans[1].start_frame == 60 + rally.EXIT_GAP_FRAMES + 1


def test_a_span_held_up_by_a_minority_of_its_frames_is_dropped():
    """Evidence on two frames in five is not a rally the detector partly missed,
    it is scatter the entry rule accumulated and the exit gap never broke up.
    Measured on the head of video 10, the spans this removes carried 0.29 and
    0.41 of their frames against 0.83 to 0.91 for the ones it keeps."""
    frames, in_play = flags(("##..." * 24))
    assert rally.spans_from_flags(frames, in_play, enter_min=2, enter_window=5) == []


def test_a_span_held_up_by_most_of_its_frames_survives():
    frames, in_play = flags("###." * 30)
    spans = rally.spans_from_flags(frames, in_play, enter_min=3, enter_window=4)
    assert len(spans) == 1
    assert spans[0].frames_in_play / spans[0].frames_total > rally.MIN_SUPPORT


def test_spans_never_overlap_when_the_exit_gap_is_shorter_than_the_entry_window():
    """A span opens at the first evidence in the window that opened it, and that
    window looks back `enter_window` frames. With an exit gap shorter than that
    window, the look back reaches into the span that just closed, and the next
    span would start before the previous one ended: two rallies overlapping in
    time, which is not a thing, and two `rallies` rows a caller cannot order.

    Not the default configuration, which has a 25 frame gap against a 10 frame
    window. It is a configuration a caller can ask for, so it is closed here."""
    pattern = "#" * 30 + "." * 4 + "#" * 30
    frames, in_play = flags(pattern)
    spans = rally.spans_from_flags(frames, in_play, exit_gap=4, min_span=10,
                                   enter_window=10, enter_min=6)
    assert len(spans) == 2
    assert spans[0].end_frame < spans[1].start_frame


def test_frames_must_be_strictly_increasing():
    with pytest.raises(ValueError, match="strictly increasing"):
        rally.spans_from_flags([0, 2, 1], [True, True, True])


def test_flags_must_match_frames():
    with pytest.raises(ValueError, match="2 flags"):
        rally.spans_from_flags([0, 1, 2], [True, True])


def test_an_empty_sequence_produces_no_spans():
    assert rally.spans_from_flags([], []) == []


# ----------------------------------------------------------- the row it writes

def test_the_row_is_a_rallies_row_and_says_the_model_made_it():
    frames, in_play = flags("#" * 60)
    span = rally.spans_from_flags(frames, in_play)[0]
    row = span.as_row("video-uuid", "job-uuid")
    assert row == {
        "video_id": "video-uuid",
        "job_id": "job-uuid",
        "start_frame": 0,
        "end_frame": 59,
        "shot_count": None,
        "source": "model",
    }
    assert row["end_frame"] > row["start_frame"]


# ------------------------------------------------------------------ motion

@pytest.fixture
def pose():
    camera = Camera()
    return cal.camera_from_keypoints(camera.project(cal.KEYPOINTS_3D))


def test_the_scale_at_the_table_comes_from_the_calibration(pose):
    """A pixel is about a centimetre at this pose, which is the figure
    `docs/PROJECT-STATE.md` records from the keypoint noise measurement. This is
    a fixture check as much as a code check: a scale off by an order of
    magnitude would make both speed vetoes meaningless while every other test
    here still passed."""
    scale = rally.metres_per_pixel_at_table(pose)
    assert 0.002 < scale < 0.05


def test_a_stationary_detection_has_no_speed(pose):
    frames = list(range(40))
    points = np.tile(np.array([960.0, 600.0]), (40, 1))
    step, path, net = rally.track_speeds_ms(frames, points, 0.01)
    assert np.nanmax(step) == pytest.approx(0.0)
    assert np.nanmax(path) == pytest.approx(0.0)
    assert np.nanmax(net) == pytest.approx(0.0)


def test_a_known_speed_is_recovered(pose):
    """10 px per frame at 1 cm per pixel and 50 fps is 5 m/s, and a track moving
    in a straight line at a constant speed gives the same answer three ways."""
    frames = list(range(40))
    points = np.stack([960.0 + 10.0 * np.arange(40), np.full(40, 600.0)], axis=1)
    step, path, net = rally.track_speeds_ms(frames, points, 0.01, fps=50.0)
    assert step[-1] == pytest.approx(5.0)
    assert path[-1] == pytest.approx(5.0)
    assert net[-1] == pytest.approx(5.0)


def test_the_first_frame_of_a_run_has_no_speed_rather_than_zero(pose):
    """Silence is not evidence. A frame with nothing to difference against
    comes back NaN, and `in_play_flags` reads that as failing the motion veto
    rather than passing it."""
    step, path, net = rally.track_speeds_ms([0, 1], np.array([[0.0, 0.0],
                                                             [10.0, 0.0]]), 0.01)
    assert np.isnan(step[0]) and np.isnan(path[0]) and np.isnan(net[0])
    assert np.isfinite(step[1]) and np.isfinite(path[1]) and np.isfinite(net[1])


def test_thrashing_shows_up_in_the_path_and_not_in_the_net_displacement():
    """The distinction the two window speeds exist for. A detection alternating
    between two points travels a long way and arrives nowhere, which is what the
    argmax does on a crowd shot and what a ball never does."""
    frames = list(range(11))
    points = np.array([[500.0 + 300.0 * (i % 2), 500.0] for i in frames])
    # An odd window so both ends of it land on the same one of the two points.
    # With an even one the detection is caught mid swing and the net
    # displacement is a real 300 px, which is the fixture's problem and not the
    # code's.
    step, path, net = rally.track_speeds_ms(frames, points, 0.01, fps=50.0, window=9)
    assert path[-1] == pytest.approx(300.0 * 0.01 * 50.0)
    assert net[-1] == pytest.approx(0.0)


def test_one_large_jump_shows_up_in_the_step_speed():
    """The step speed is between neighbours, so a single teleport is one frame's
    problem and not the whole window's. The window speeds see it diluted, which
    is why the step veto exists separately from them."""
    frames = list(range(10))
    points = np.tile(np.array([500.0, 500.0]), (10, 1))
    points[5:] = np.array([1500.0, 500.0])
    step, path, net = rally.track_speeds_ms(frames, points, 0.01, fps=50.0)
    assert step[5] == pytest.approx(1000.0 * 0.01 * 50.0)
    assert step[6] == pytest.approx(0.0)
    assert path[9] == pytest.approx(1000.0 / 9 * 0.01 * 50.0)


def test_the_speeds_scale_with_frames_actually_elapsed_across_a_hole():
    """A hole in the sequence is time passing, not a jump. Dividing by the frame
    distance rather than by one keeps a detection either side of a gap from
    looking like it teleported."""
    step, _, _ = rally.track_speeds_ms([0, 10], np.array([[0.0, 0.0], [100.0, 0.0]]),
                                       0.01, fps=50.0)
    assert step[1] == pytest.approx(10.0 * 0.01 * 50.0)


# ------------------------------------------------------------- the vetoes

def _ball_pixels(camera, table_xy, height_m, n):
    """`n` frames of a ball travelling across the table at a constant height."""
    x = np.linspace(table_xy[0][0], table_xy[1][0], n)
    y = np.linspace(table_xy[0][1], table_xy[1][1], n)
    z = np.full(n, height_m + cal.TABLE_HEIGHT)
    return camera.project(np.stack([x, y, z], axis=1))


def test_a_ball_crossing_the_table_is_in_play(pose):
    """The positive control. A ball at 8 m/s crossing the table has to survive
    all three vetoes, or nothing downstream can ever fire."""
    camera = Camera()
    n = 40
    # 2.4 m in 40 frames at 50 fps is 3 m/s.
    points = _ball_pixels(camera, [(-1.2, 0.0), (1.2, 0.0)], 0.3, n)
    scale = rally.metres_per_pixel_at_table(pose)
    in_play = rally.in_play_flags(list(range(n)), points, pose, scale)
    assert in_play[rally.MOTION_WINDOW_FRAMES:].all()


def test_a_stationary_detection_on_the_table_is_not_in_play(pose):
    """A ball resting on the table between points, or a logo painted on it. It
    passes the geometry veto and must fail the motion one, and this is the case
    that decides a rally start: before the serve the ball is real, detected and
    exactly here."""
    camera = Camera()
    points = np.tile(camera.project([[0.0, 0.0, cal.TABLE_HEIGHT]]), (40, 1))
    scale = rally.metres_per_pixel_at_table(pose)
    assert not rally.in_play_flags(list(range(40)), points, pose, scale).any()


def test_a_detection_whose_ray_misses_the_table_is_not_in_play(pose):
    """The lighting rig. Moving, plausible speed, wrong part of the world."""
    n = 40
    points = np.stack([np.linspace(20.0, 200.0, n), np.full(n, 5.0)], axis=1)
    scale = rally.metres_per_pixel_at_table(pose)
    assert not rally.in_play_flags(list(range(n)), points, pose, scale).any()


def test_a_jump_faster_than_a_ball_can_travel_is_not_in_play(pose):
    """Two objects, not one ball. The argmax hopping between two spectators on
    either side of the frame passes the geometry veto on both."""
    camera = Camera()
    n = 40
    left = camera.project([[-1.2, -0.6, cal.TABLE_HEIGHT + 0.2]])[0]
    right = camera.project([[1.2, 0.6, cal.TABLE_HEIGHT + 0.2]])[0]
    points = np.array([left if i % 2 else right for i in range(n)])
    scale = rally.metres_per_pixel_at_table(pose)
    in_play = rally.in_play_flags(list(range(n)), points, pose, scale)
    assert not in_play[rally.MOTION_WINDOW_FRAMES:].any()


def test_the_vetoes_are_a_conjunction_and_any_one_refuses(pose):
    """Written as a conjunction on purpose: no veto may be outvoted by the other
    two. A weighted combination of the three would be a score with no ground
    truth behind it, which is what hard rule 2 forbids."""
    camera = Camera()
    n = 40
    scale = rally.metres_per_pixel_at_table(pose)
    good = _ball_pixels(camera, [(-1.2, 0.0), (1.2, 0.0)], 0.3, n)
    tail = slice(rally.MOTION_WINDOW_FRAMES, None)

    assert rally.in_play_flags(list(range(n)), good, pose, scale)[tail].all()
    # Same track, but too slow to be in play.
    slow = _ball_pixels(camera, [(-0.02, 0.0), (0.02, 0.0)], 0.3, n)
    assert not rally.in_play_flags(list(range(n)), slow, pose, scale)[tail].any()
    # Same track, but off the world.
    off = good + np.array([0.0, -600.0])
    assert not rally.in_play_flags(list(range(n)), off, pose, scale)[tail].any()
