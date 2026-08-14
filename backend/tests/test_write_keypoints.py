"""The gate a hand labeled keypoint set has to pass before it enters the corpus.

Source 301 has no TTHQ annotation of any kind, so its 13 table keypoints are
clicked by hand. Thirteen clicks are trusted by nothing here: the check refits
the calibration and reads four things back, and this module pins that each one
refuses what it is there to refuse.

**The case that matters is the mirror.** A table is symmetric, so swapping the
near and far edges fits a homography exactly as well: measured on TTHQ's own
source 03 annotation, the mirrored set reprojects to the same 1.49 px median as
the correct one. Residual cannot see it. What sees it is the camera solving
below the playing surface, and keypoints 9 and 10, which are held out of both
fits and go from 3.17 px to 78.15 px.

Synthetic throughout, so no annotation archive and no database.
"""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import src.api.services.calibration as cal  # noqa: E402
from tests.test_calibration import Camera  # noqa: E402
from write_keypoints import MAX_NET_TOP_PX, check, parse_points, write  # noqa: E402

MIRROR_PAIRS = ((0, 1), (2, 3), (4, 5), (6, 7), (9, 10))


@pytest.fixture
def good():
    """The 13 keypoints as a broadcast camera really sees them."""
    return Camera().project(cal.KEYPOINTS_3D)


def mirrored(points):
    """Near and far edges swapped, the mistake a labeler actually makes."""
    out = np.asarray(points, dtype=float).copy()
    for a, b in MIRROR_PAIRS:
        out[[a, b]] = out[[b, a]]
    return out


class TestParsing:
    def test_the_pages_output_format_round_trips(self):
        text = " ".join(f"{i}.5,{i}.25" for i in range(13))
        points = parse_points(text)
        assert points.shape == (13, 2)
        assert points[3].tolist() == [3.5, 3.25]

    def test_a_newline_separated_paste_is_accepted(self):
        assert parse_points("\n".join(f"{i},{i}" for i in range(13))).shape == (13, 2)

    @pytest.mark.parametrize("n", [12, 14, 0])
    def test_the_wrong_number_of_points_is_refused(self, n):
        with pytest.raises(SystemExit):
            parse_points(" ".join("1,1" for _ in range(n)))


class TestCheck:
    def test_a_correct_set_passes(self, good):
        assert check(good) == []

    def test_a_mirrored_set_is_refused(self, good):
        problems = check(mirrored(good))
        assert problems, "a mirrored table must not pass"
        assert any("below the playing surface" in p for p in problems)

    def test_the_mirror_is_invisible_to_the_residual(self, good):
        # The reason the pose and net top checks exist at all. If this ever
        # fails, the mirror became detectable by residual and the reasoning in
        # the module docstring needs revisiting rather than the assertion.
        h_good = cal.homography_from_keypoints(good)
        h_bad = cal.homography_from_keypoints(mirrored(good))
        worst_good = np.nanmax(
            np.asarray(cal.reprojection_error_px(h_good, good))[list(cal.COPLANAR)])
        worst_bad = np.nanmax(
            np.asarray(cal.reprojection_error_px(h_bad, mirrored(good)))[list(cal.COPLANAR)])
        assert worst_bad == pytest.approx(worst_good, abs=1e-6)

    def test_the_net_tops_are_what_catch_the_mirror(self, good):
        pose = cal.camera_from_keypoints(mirrored(good))
        assert pose.net_top_residual_px > MAX_NET_TOP_PX

    def test_a_single_misplaced_corner_is_refused(self, good):
        bad = np.asarray(good, dtype=float).copy()
        bad[4] += [90.0, 60.0]          # far left clicked well off the corner
        problems = check(bad)
        assert any("reprojection" in p for p in problems)

    def test_collinear_nonsense_is_refused_without_raising(self):
        # Every point on one line: no homography exists. The check must report
        # it, not propagate CalibrationError out of a script.
        line = np.column_stack([np.linspace(0, 1200, 13), np.full(13, 500.0)])
        assert check(line)


class TestWrite:
    def test_the_file_reads_back_through_load_sets(self, good, tmp_path):
        from src.api.services.table_keypoints import load_sets

        path = write("301", 5870, np.asarray(good), tmp_path)
        sets = load_sets(path)
        assert len(sets) == 1
        frame, points = sets[0]
        assert frame == 5870
        assert np.allclose(np.asarray(points), np.asarray(good), atol=0.05)

    def test_the_file_records_that_it_is_ours(self, good, tmp_path):
        # Our keypoints and TTHQ's must never be confusable.
        text = write("301", 5870, np.asarray(good), tmp_path).read_text()
        assert "origin=manual" in text.splitlines()[0]

    def test_it_is_not_written_into_the_annotation_directory(self, good, tmp_path):
        path = write("301", 5870, np.asarray(good), tmp_path)
        assert "tthq_annotations" not in str(path)
