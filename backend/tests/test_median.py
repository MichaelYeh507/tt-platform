"""The median offset and its distribution free interval.

Spec section 11 asks for a median boundary offset in frames beside recall and
precision. Wilson is the interval for a proportion and says nothing about a
median, so this is the interval that lets the third number land in `eval_runs`
without `ci_method` claiming something the numbers are not.

The binomial tail values here are hand computed from powers of two, the way
`test_wilson.py` hand computes its intervals. A test that checks the code
against another copy of the code is a test of neither.
"""

from __future__ import annotations

import pytest

from src.eval.median import (
    METHOD,
    median_interval,
    median_of,
    order_statistic_rank,
)


# ---------------------------------------------------------------------------
# The point estimate
# ---------------------------------------------------------------------------


def test_an_odd_sample_takes_the_middle_value():
    assert median_of([3, 1, 2]) == 2


def test_an_even_sample_averages_the_two_central_values():
    assert median_of([1, 2, 3, 4]) == 2.5


def test_an_even_sample_of_integers_can_have_a_half_frame_median():
    """Offsets are whole frames and their median need not be.

    Reported as 13.5 rather than rounded, because rounding a median toward zero
    would shave a systematic offset toward looking smaller than it is.
    """
    assert median_of([13, 14]) == 13.5


def test_negative_offsets_are_ordinary():
    assert median_of([-30, -18, -2]) == -18


def test_an_empty_sample_raises_rather_than_returning_a_placeholder():
    with pytest.raises(ValueError, match="no values"):
        median_of([])
    with pytest.raises(ValueError, match="no values"):
        median_interval([])


# ---------------------------------------------------------------------------
# The rank, against hand computed binomial tails
# ---------------------------------------------------------------------------


def test_five_observations_admit_no_interval_at_ninety_five_percent():
    """P(X < 1) for Binomial(5, 0.5) is 1/32 = 0.03125, above alpha/2 = 0.025.

    Even the most extreme order statistics leave too much in the tails, so there
    is no interval and None is the answer. Widening the confidence until one
    appears would be choosing the confidence from the data.
    """
    assert order_statistic_rank(5, 0.95) is None


def test_six_observations_admit_the_widest_interval_and_no_tighter_one():
    """P(X < 1) for Binomial(6, 0.5) is 1/64 = 0.015625, inside 0.025.

    P(X < 2) is (1 + 6)/64 = 0.109375, well outside it, so k = 1 and the
    interval is the minimum to the maximum.
    """
    assert order_statistic_rank(6, 0.95) == 1


def test_the_rank_tightens_as_the_sample_grows():
    """Hand checked at n = 20. P(X < 6) = (1+20+190+1140+4845+15504)/2^20.

    That is 21700/1048576 = 0.020695, inside 0.025. P(X < 7) adds
    C(20,6) = 38760, giving 60460/1048576 = 0.05766, outside. So k = 6.
    """
    assert order_statistic_rank(20, 0.95) == 6


def test_a_wider_confidence_gives_a_wider_rank_span():
    assert order_statistic_rank(20, 0.99) < order_statistic_rank(20, 0.90)


@pytest.mark.parametrize("n", [0, -3])
def test_a_sample_size_that_is_not_positive_raises(n):
    with pytest.raises(ValueError):
        order_statistic_rank(n)


# ---------------------------------------------------------------------------
# The interval
# ---------------------------------------------------------------------------


def test_the_interval_endpoints_are_observed_values():
    """Order statistics, so the interval is a lattice on the data itself."""
    values = list(range(1, 21))  # 1 .. 20
    estimate = median_interval(values, 0.95)
    assert estimate.n == 20
    assert estimate.point == 10.5
    # k = 6, so the 6th smallest and the 6th largest.
    assert estimate.low == 6
    assert estimate.high == 15
    assert estimate.method == METHOD


def test_the_interval_contains_the_point_estimate():
    values = [-30, -22, -18, -18, -16, -12, -4, 0, 3, 15, 26]
    estimate = median_interval(values)
    assert estimate.low <= estimate.point <= estimate.high


def test_a_small_sample_reports_no_interval_rather_than_the_full_range():
    estimate = median_interval([-22, -18, 3, 12, 15])
    assert estimate.n == 5
    assert estimate.point == 3
    assert estimate.low is None and estimate.high is None
    assert not estimate.has_interval


def test_a_sample_of_one_has_a_median_and_no_interval():
    estimate = median_interval([12])
    assert estimate.point == 12
    assert not estimate.has_interval


def test_identical_observations_give_a_degenerate_interval():
    """Six identical offsets. The interval is a point, and that is honest.

    It says the data contain no information about spread, which is different
    from saying the median is known to that precision.
    """
    estimate = median_interval([15] * 6)
    assert (estimate.point, estimate.low, estimate.high) == (15, 15, 15)


def test_the_estimate_carries_its_own_denominator():
    estimate = median_interval([1, 2, 3, 4, 5, 6, 7])
    assert estimate.n == 7
    assert estimate.confidence == 0.95
