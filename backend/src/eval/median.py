"""Median with a distribution free confidence interval.

Spec section 11 asks for three numbers from rally segmentation: recall,
precision, and **median boundary offset in frames**. The first two are
proportions and Wilson is the interval for them. The third is not a proportion,
and putting it in `eval_runs` with `ci_method = 'wilson'` would be a lie in a
column, so it needs its own interval or it needs to stay out of the table.

**The interval used is the exact order statistic one**, which needs no
distribution assumption at all. The median is the point where the sign of an
observation minus it is a fair coin, so the number of observations below any
candidate median is Binomial(n, 0.5). Choose the largest k with
P(X < k) <= alpha/2, and the interval is the k-th smallest to the k-th largest
observation. Exact, not asymptotic, and it is the reason a normal approximation
is absent here for the same reason it is absent from `wilson.py`.

**What it costs.** The endpoints are observed values, so the interval is a
lattice: it can only be as tight as the data is dense, and at small n it is
wide and lands on integers. That is the honest shape of the evidence rather than
a defect of the method.

**Below about n = 6 there is no interval at 95 percent**, because even the most
extreme order statistics leave more than 5 percent in the tails. This returns
None for the interval in that case rather than widening the confidence until
something appears.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence

DEFAULT_CONFIDENCE = 0.95

METHOD = "order_statistic"


@dataclass(frozen=True)
class MedianEstimate:
    """A median that knows how many observations it came from.

    `low` and `high` are None when the sample is too small for an interval at
    this confidence. They are not filled with the min and the max: an interval
    that always exists is one that stops meaning anything at the sizes where it
    matters most.
    """

    n: int
    point: float
    low: Optional[float]
    high: Optional[float]
    confidence: float
    method: str = METHOD

    @property
    def has_interval(self) -> bool:
        return self.low is not None and self.high is not None


def median_of(values: Sequence[float]) -> float:
    """The sample median. Mean of the two central values when n is even."""
    if not values:
        raise ValueError("no values, so there is no median to report")
    ordered = sorted(values)
    n = len(ordered)
    middle = n // 2
    if n % 2 == 1:
        return float(ordered[middle])
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _binomial_tail_below(k: int, n: int) -> float:
    """P(X < k) for X ~ Binomial(n, 0.5), exact."""
    if k <= 0:
        return 0.0
    return sum(math.comb(n, i) for i in range(0, k)) / (2.0 ** n)


def order_statistic_rank(n: int, confidence: float = DEFAULT_CONFIDENCE) -> Optional[int]:
    """The 1-indexed rank k whose k-th smallest and k-th largest bound the median.

    Returns None when no rank leaves at most alpha/2 in each tail, which is what
    happens at small n. The search runs downward from the centre so the answer is
    the tightest interval meeting the confidence rather than the first one found.
    """
    if n <= 0:
        raise ValueError(f"n must be positive, got {n}")
    if not 0.0 < confidence < 1.0:
        raise ValueError(f"confidence must be in (0, 1), got {confidence}")

    alpha_half = (1.0 - confidence) / 2.0
    for k in range((n + 1) // 2, 0, -1):
        if _binomial_tail_below(k, n) <= alpha_half:
            return k
    return None


def median_interval(
    values: Sequence[float],
    confidence: float = DEFAULT_CONFIDENCE,
) -> MedianEstimate:
    """Median of `values` with an exact order statistic interval.

    Raises on an empty sample, the same way `wilson` raises on a zero
    denominator: a median of nothing is not a number with a wide interval, it is
    the absence of a measurement, and a caller has to handle that rather than
    print it.
    """
    if not values:
        raise ValueError("no values, so there is no median to report")

    ordered = sorted(float(v) for v in values)
    n = len(ordered)
    point = median_of(ordered)

    k = order_statistic_rank(n, confidence)
    if k is None:
        return MedianEstimate(n=n, point=point, low=None, high=None,
                              confidence=confidence)

    return MedianEstimate(
        n=n,
        point=point,
        low=ordered[k - 1],
        high=ordered[n - k],
        confidence=confidence,
    )
