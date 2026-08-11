"""Wilson interval against hand computed values.

Test priority one in `CLAUDE.md`. It runs before any measurement does, because a
harness bug does not produce an obviously wrong number, it produces a confidently
wrong one.

The expected values below were computed by hand from

    centre = (p + z^2 / 2n) / (1 + z^2 / n)
    spread = (z / (1 + z^2 / n)) * sqrt(p(1 - p)/n + z^2 / 4n^2)

with z = 1.959963984540054, expanded term by term outside this module. The 0/10,
5/10 and 10/10 rows are the standard worked examples and match the values
published in the literature on the Wilson interval, which anchors the formula
itself rather than only this implementation of it.
"""

import math

import pytest

from src.eval.wilson import DEFAULT_CONFIDENCE, Interval, wilson, z_for

# (numerator, denominator, expected_low, expected_high) at 95 percent.
# 0/10 and 5/10 and 15/20 are the standard worked examples.
HAND_COMPUTED_95 = [
    (0, 10, 0.0000000, 0.2775328),
    (5, 10, 0.2365931, 0.7634069),
    (10, 10, 0.7224672, 1.0000000),
    (15, 20, 0.5312991, 0.8881383),
    (1, 1, 0.2065493, 1.0000000),
    (0, 1, 0.0000000, 0.7934507),
]


@pytest.mark.parametrize("k, n, expected_low, expected_high", HAND_COMPUTED_95)
def test_matches_hand_computed_values(k, n, expected_low, expected_high):
    ci = wilson(k, n)
    assert ci.low == pytest.approx(expected_low, abs=5e-7)
    assert ci.high == pytest.approx(expected_high, abs=5e-7)


def test_formula_is_reproduced_termwise():
    """Recompute one interval from the formula, independent of the module."""
    k, n, z = 461, 743, 1.959963984540054
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    spread = (z / denom) * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))

    ci = wilson(k, n)
    assert ci.low == pytest.approx(centre - spread, abs=1e-12)
    assert ci.high == pytest.approx(centre + spread, abs=1e-12)


def test_zero_denominator_raises():
    """A rate with no denominator is not a rate. It must not be returnable."""
    with pytest.raises(ValueError, match="denominator is zero"):
        wilson(0, 0)


@pytest.mark.parametrize("k, n", [(-1, 10), (11, 10), (0, -5)])
def test_impossible_counts_raise(k, n):
    with pytest.raises(ValueError):
        wilson(k, n)


def test_unknown_confidence_raises():
    with pytest.raises(ValueError, match="confidence must be one of"):
        wilson(5, 10, confidence=0.975)


@pytest.mark.parametrize("confidence", [0.90, 0.95, 0.99])
def test_higher_confidence_widens_the_interval(confidence):
    ci = wilson(30, 100, confidence=confidence)
    baseline = wilson(30, 100, confidence=0.90)
    assert ci.half_width >= baseline.half_width - 1e-12
    assert z_for(confidence) >= z_for(0.90)


@pytest.mark.parametrize("k, n", [(0, 7), (1, 7), (3, 7), (7, 7), (1, 1000), (999, 1000)])
def test_interval_is_inside_the_unit_range_and_contains_the_estimate(k, n):
    ci = wilson(k, n)
    assert 0.0 <= ci.low <= ci.point <= ci.high <= 1.0


def test_interval_narrows_as_the_denominator_grows():
    """Same rate, more evidence, tighter claim."""
    widths = [wilson(n // 2, n).half_width for n in (10, 100, 1000, 10000)]
    assert widths == sorted(widths, reverse=True)


def test_wilson_is_not_the_normal_approximation_at_the_extremes():
    """The reason this function exists.

    The normal approximation gives a zero width interval at k = 0. Wilson does
    not, and that difference is the whole point at small n.
    """
    ci = wilson(0, 30)
    assert ci.point == 0.0
    assert ci.high > 0.10


def test_result_carries_its_denominator():
    ci = wilson(37, 50)
    assert isinstance(ci, Interval)
    assert (ci.numerator, ci.denominator) == (37, 50)
    assert ci.method == "wilson"
    assert ci.confidence == DEFAULT_CONFIDENCE
