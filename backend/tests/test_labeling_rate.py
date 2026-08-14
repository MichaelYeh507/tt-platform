"""The throughput arithmetic behind Phase 3's third exit condition.

`PROJECT-STATE.md` records that condition as missed and waived, at figures this
module pins. Pure functions over a list of gaps, so no database and no torch.

The reason these are tested at all: the rate decided whether a phase exit
condition held, and the first version of it counted replay marks as rally
boundaries, which inflated the answer by 28 percent and would have turned a miss
into a pass.
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from labeling_rate import (  # noqa: E402
    active_seconds,
    gaps_of,
    natural_break,
    plateaus,
    rate_per_hour,
)

T0 = datetime(2026, 8, 13, 12, 0, tzinfo=timezone.utc)


def at(*seconds: float) -> list[datetime]:
    return [T0 + timedelta(seconds=s) for s in seconds]


class TestGaps:
    def test_gaps_are_the_differences_in_order(self):
        assert gaps_of(at(0, 10, 25, 30)) == [10, 15, 5]

    def test_out_of_order_input_is_sorted_first(self):
        assert gaps_of(at(30, 0, 25, 10)) == [10, 15, 5]

    def test_one_mark_has_no_gaps(self):
        assert gaps_of(at(0)) == []


class TestActiveTime:
    def test_a_gap_over_the_cut_is_dropped_whole_not_truncated(self):
        # 600 s gap against a 120 s cut. Truncating would credit 120 s of time
        # nobody spent labeling, which is the flattering error and the one a
        # reader cannot see in the output.
        assert active_seconds([10.0, 600.0, 20.0], cut_s=120.0) == 30.0

    def test_a_gap_exactly_at_the_cut_is_kept(self):
        assert active_seconds([120.0], cut_s=120.0) == 120.0

    def test_no_cut_keeps_everything(self):
        assert active_seconds([10.0, 600.0], cut_s=float("inf")) == 610.0

    def test_a_cut_below_every_gap_leaves_nothing(self):
        assert active_seconds([10.0, 20.0], cut_s=1.0) == 0.0


class TestRate:
    def test_rate_is_boundaries_over_active_hours(self):
        assert rate_per_hour(150, 3600.0) == pytest.approx(150.0)

    def test_zero_active_time_raises_rather_than_returning_infinity(self):
        # An infinite rate would print as a number and read as a very good one.
        with pytest.raises(ValueError):
            rate_per_hour(10, 0.0)


class TestPlateaus:
    def test_the_answer_is_constant_between_consecutive_gaps(self):
        # Gaps at 90 s and 300 s. Any cut between them drops only the 300.
        gaps = [10.0, 90.0, 300.0, 10.0]
        intervals = plateaus(gaps)
        assert (90.0, 300.0) in intervals
        assert active_seconds(gaps, 100.0) == active_seconds(gaps, 290.0) == 110.0

    def test_the_last_plateau_runs_to_infinity(self):
        assert plateaus([10.0, 90.0])[-1] == (90.0, float("inf"))

    def test_gaps_under_the_floor_do_not_create_plateaus(self):
        assert plateaus([1.0, 2.0, 3.0]) == [(60.0, float("inf"))]


class TestNaturalBreak:
    def test_it_finds_the_largest_ratio_not_the_largest_difference(self):
        # 1000 -> 2000 is the largest difference, 1000 s apart, and only 2.0x.
        # 122 -> 1000 is 878 s apart and 8.2x. The break is about separation of
        # kind rather than of magnitude, so the ratio is what counts, and a
        # difference rule would pick the pair inside the long tail instead.
        lo, hi, ratio = natural_break([61.0, 122.0, 1000.0, 2000.0])
        assert (lo, hi) == (122.0, 1000.0)
        assert ratio == pytest.approx(8.2, abs=0.05)

    def test_fewer_than_two_gaps_above_the_floor_raises(self):
        with pytest.raises(ValueError):
            natural_break([10.0, 20.0, 90.0])


class TestTheFrozenSetsFigures:
    """The post-fix numbers in PROJECT-STATE.md, from the gaps that produced them.

    Not a database test. These are the exact post-fix gaps read out of the frozen
    set 2b57cf47 on 2026-08-14, with the 162 sub-minute gaps collapsed into the
    one total they contribute, which is all the arithmetic depends on. Values are
    as read, not rounded, so a change in the set moves this test rather than
    passing on a coincidence.
    """

    SHORT_TOTAL = 2471.959619   # 162 gaps at or under 60 s
    LONG = [71.239, 86.574, 93.506, 96.825, 135.030, 140.609, 172.448,
            200.104, 231.300, 362.675, 1196.106, 1422.372, 12157.174]
    N_BOUNDARIES = 156

    def active(self, cut_s: float) -> float:
        return self.SHORT_TOTAL + active_seconds(self.LONG, cut_s)

    def test_the_two_plateaus_are_the_ones_recorded(self):
        # The plateau boundary that decides the exit condition is the 362.675 s
        # gap: at any cut below it the answer is 151.8, at any cut above 138.2.
        assert rate_per_hour(self.N_BOUNDARIES, self.active(300.0)) == \
            pytest.approx(151.80, abs=0.01)
        assert rate_per_hour(self.N_BOUNDARIES, self.active(600.0)) == \
            pytest.approx(138.25, abs=0.01)

    def test_the_recorded_cut_points_land_on_those_plateaus(self):
        # 2 min is its own value, 5 min shares a plateau with 4 and 6, and 10
        # shares one with 7 through 19. Two of the three published cut points
        # were never independent readings.
        rate = lambda m: rate_per_hour(self.N_BOUNDARIES, self.active(m * 60))
        assert rate(2) == pytest.approx(199.1, abs=0.1)
        assert rate(4) == rate(5) == rate(6) == pytest.approx(151.8, abs=0.1)
        assert rate(7) == rate(10) == rate(15) == pytest.approx(138.2, abs=0.1)

    def test_the_condition_turns_on_a_single_six_minute_gap(self):
        # One gap separates the pass plateau from the miss plateau, so the exit
        # condition differs by whether that one pause was labeling.
        assert [g for g in self.LONG if 231.300 < g < 1196.106] == [362.675]

    def test_the_natural_break_is_above_the_plateau_that_passes(self):
        # 6.0 min to 19.9 min, 3.3x, the widest separation inside the working
        # range. A cut placed there gives 138.2, which is the miss. The overnight
        # gap is excluded because 23.7 min to 202.6 min is a larger ratio and is
        # obviously not the working boundary.
        lo, hi, ratio = natural_break([g for g in self.LONG if g < 12000.0])
        assert (lo, hi) == (362.675, 1196.106)
        assert ratio == pytest.approx(3.3, abs=0.05)
