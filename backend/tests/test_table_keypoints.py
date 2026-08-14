"""Choosing the camera a range of footage is calibrated through.

The defect this module exists to prevent: `run_2a.py` picked the annotated set
nearest the middle of the range, which on source 01's examined extent selects a
close-up camera and calibrates all 22,149 frames through it. Test priority 3,
homography and coordinate projection, since a wrong camera corrupts every metre
downstream while nothing raises.

The synthetic cases need no data. The three at the end read the real TTHQ
annotations and skip without `TTHQ_ANN_DIR`.
"""

import os
from pathlib import Path

import pytest

from src.api.services.table_keypoints import (
    CAMERA_TOL_PX,
    camera_is_ambiguous,
    group_by_camera,
    keypoints_for_range,
    load_sets,
    median_offset,
    rally_camera,
)


def square(cx: float, cy: float, jitter: float = 0.0) -> list[list[float]]:
    """A 13 point set centred on (cx, cy). `jitter` shifts every point equally."""
    base = [[0, 0], [100, 0], [200, 0], [0, 100], [100, 100], [200, 100],
            [0, 200], [100, 200], [200, 200], [50, 50], [150, 50],
            [50, 150], [150, 150]]
    return [[x + cx + jitter, y + cy + jitter] for x, y in base]


WIDE = square(0, 0)
CLOSEUP_A = square(500, 300)
CLOSEUP_B = square(-400, 250)


class TestMedianOffset:
    def test_identical_sets_are_zero_apart(self):
        assert median_offset(WIDE, WIDE) == 0.0

    def test_a_uniform_shift_is_the_offset(self):
        assert median_offset(WIDE, square(0, 0, jitter=3.0)) == pytest.approx(
            (3.0 ** 2 + 3.0 ** 2) ** 0.5)

    def test_mismatched_lengths_raise(self):
        with pytest.raises(ValueError):
            median_offset(WIDE, WIDE[:5])


class TestGrouping:
    def test_sets_from_one_camera_form_one_group(self):
        sets = [(10, WIDE), (20, square(0, 0, 2.0)), (30, square(0, 0, -3.0))]
        groups = group_by_camera(sets)
        assert len(groups) == 1
        assert [f for f, _ in groups[0]] == [10, 20, 30]

    def test_distant_sets_form_separate_groups(self):
        groups = group_by_camera([(10, WIDE), (20, CLOSEUP_A), (30, CLOSEUP_B)])
        assert len(groups) == 3

    def test_a_set_beyond_the_tolerance_starts_its_own_group(self):
        far = square(0, 0, jitter=CAMERA_TOL_PX)  # offset is tol * sqrt(2)
        assert len(group_by_camera([(10, WIDE), (20, far)])) == 2


class TestRallyCamera:
    def test_the_most_annotated_camera_wins_even_when_it_is_not_first(self):
        sets = [(10, CLOSEUP_A), (20, WIDE), (30, square(0, 0, 1.0)),
                (40, square(0, 0, -1.0))]
        assert [f for f, _ in rally_camera(sets)] == [20, 30, 40]

    def test_a_tie_breaks_toward_the_earlier_first_frame(self):
        sets = [(50, CLOSEUP_A), (10, WIDE), (60, square(500, 300, 1.0)),
                (20, square(0, 0, 1.0))]
        assert rally_camera(sets)[0][0] == 10

    def test_a_tie_is_reported_rather_than_hidden(self):
        sets = [(10, WIDE), (20, square(0, 0, 1.0)),
                (30, CLOSEUP_A), (40, square(500, 300, 1.0))]
        assert camera_is_ambiguous(sets) is True

    def test_a_clear_winner_is_not_ambiguous(self):
        sets = [(10, WIDE), (20, square(0, 0, 1.0)), (30, CLOSEUP_A)]
        assert camera_is_ambiguous(sets) is False

    def test_no_sets_raises_rather_than_returning_nothing(self):
        with pytest.raises(ValueError):
            rally_camera([])


class TestKeypointsForRange:
    def test_the_camera_is_chosen_before_the_nearest_frame(self):
        # This is the 01 defect in miniature. The close-up at 1000 is nearest the
        # middle of 900..1100, and the rally camera is the one annotated three
        # times. Nearest-first would return the close-up.
        sets = [(10, WIDE), (500, square(0, 0, 1.0)), (2000, square(0, 0, -1.0)),
                (1000, CLOSEUP_A)]
        _points, frame = keypoints_for_range(sets, 900, 1100)
        assert frame == 500

    def test_within_the_camera_the_nearest_set_is_used(self):
        sets = [(10, WIDE), (500, square(0, 0, 1.0)), (2000, square(0, 0, -1.0))]
        assert keypoints_for_range(sets, 1900, 2100)[1] == 2000
        assert keypoints_for_range(sets, 0, 100)[1] == 10

    def test_a_camera_annotated_only_outside_the_range_is_still_used(self):
        # Source 10's shape: the rally camera is annotated at 89 to 2,416 and the
        # examined extent is 6,301 to 15,000. Restricting to the range would find
        # only the oblique one-offs.
        sets = [(89, WIDE), (844, square(0, 0, 1.0)), (2416, square(0, 0, -1.0)),
                (9160, CLOSEUP_A), (10505, CLOSEUP_B)]
        points, frame = keypoints_for_range(sets, 6301, 15000)
        assert frame == 2416
        assert median_offset(points, WIDE) < CAMERA_TOL_PX

    def test_an_open_ended_range_anchors_on_the_start(self):
        sets = [(10, WIDE), (2000, square(0, 0, 1.0))]
        assert keypoints_for_range(sets, 1990, None)[1] == 2000


ANN = os.environ.get("TTHQ_ANN_DIR")
real = pytest.mark.skipif(not ANN, reason="TTHQ_ANN_DIR not set")


@real
class TestAgainstTheRealAnnotations:
    """Pins the camera structure measured on 2026-08-14.

    These are the videos Phase 2b runs on. A change here means the annotation
    archive changed, and every metre downstream would move with it.
    """

    def sets(self, video):
        return load_sets(Path(ANN) / f"{video}_cut_keypoints.csv")

    @pytest.mark.parametrize("video,n_sets,n_cameras,rally_frames", [
        ("01", 18, 10, [823, 7420, 8396, 9395, 21813, 26573]),
        ("03", 9, 1, [142, 274, 505, 514, 689, 897, 5032, 5168, 5923]),
        ("10", 7, 4, [89, 844, 1696, 2416]),
    ])
    def test_the_camera_structure_is_what_was_measured(
            self, video, n_sets, n_cameras, rally_frames):
        sets = self.sets(video)
        assert len(sets) == n_sets
        assert len(group_by_camera(sets)) == n_cameras
        assert [f for f, _ in rally_camera(sets)] == rally_frames

    def test_none_of_the_three_is_ambiguous(self):
        for video in ("01", "03", "10"):
            assert camera_is_ambiguous(self.sets(video)) is False

    def test_source_01s_extent_no_longer_selects_a_closeup(self):
        # The middle of 7,851..30,000 is 18,925. The nearest set overall is
        # 16,402 or 20,944, both close-ups, which is what the old rule returned.
        sets = self.sets("01")
        _points, frame = keypoints_for_range(sets, 7851, 30000)
        assert frame in (21813, 26573)
        nearest_overall = min(sets, key=lambda r: abs(r[0] - 18925.5))[0]
        assert nearest_overall not in [f for f, _ in rally_camera(sets)]

    def test_the_phase_2a_run_is_unchanged(self):
        # 2a's recorded result is video 10, frames 0 to 300, calibrated through
        # frame 89. The new rule must not silently restate a closed phase.
        assert keypoints_for_range(self.sets("10"), 0, 300)[1] == 89
