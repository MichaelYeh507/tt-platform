"""Wilson score interval for a binomial proportion.

Every rate this project publishes carries this interval and the denominator it
was computed from. The normal approximation is not used anywhere: it is wrong at
the extremes, and the extremes are exactly where a small label set lands.

No continuity correction. The plain Wilson score interval is what the spec's
`eval_runs.ci_method = 'wilson'` refers to, and it is what the hand computed
values in the test suite were taken from.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# Two sided normal quantiles. Kept as literals so the interval does not silently
# change if scipy is absent or a scipy version rounds differently.
Z_BY_CONFIDENCE = {
    0.90: 1.6448536269514722,
    0.95: 1.959963984540054,
    0.99: 2.5758293035489004,
}

DEFAULT_CONFIDENCE = 0.95


@dataclass(frozen=True)
class Interval:
    """A rate that knows what it was computed from.

    `numerator` and `denominator` travel with the estimate on purpose. A caller
    that only wants `point` has to reach past the two numbers that make it
    meaningful.
    """

    numerator: int
    denominator: int
    point: float
    low: float
    high: float
    confidence: float
    method: str = "wilson"

    @property
    def half_width(self) -> float:
        """Half the interval width, in proportion units."""
        return (self.high - self.low) / 2.0


def z_for(confidence: float) -> float:
    """Normal quantile for a two sided interval at `confidence`."""
    try:
        return Z_BY_CONFIDENCE[confidence]
    except KeyError:
        raise ValueError(
            f"confidence must be one of {sorted(Z_BY_CONFIDENCE)}, got {confidence!r}"
        ) from None


def wilson(
    numerator: int,
    denominator: int,
    confidence: float = DEFAULT_CONFIDENCE,
) -> Interval:
    """Wilson score interval for `numerator` successes out of `denominator`.

    Raises on `denominator == 0` rather than returning a placeholder. A rate with
    no denominator is not a rate, and a caller with nothing to divide by must
    handle that as a gate, not as a number.
    """
    if denominator == 0:
        raise ValueError("denominator is zero, so there is no rate to report")
    if denominator < 0:
        raise ValueError(f"denominator must be positive, got {denominator}")
    if numerator < 0:
        raise ValueError(f"numerator must not be negative, got {numerator}")
    if numerator > denominator:
        raise ValueError(
            f"numerator {numerator} exceeds denominator {denominator}"
        )

    z = z_for(confidence)
    n = float(denominator)
    p = numerator / n

    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (p + z2 / (2.0 * n)) / denom
    spread = (z / denom) * math.sqrt(p * (1.0 - p) / n + z2 / (4.0 * n * n))

    low = max(0.0, centre - spread)
    high = min(1.0, centre + spread)

    # At p = 0 the interval starts analytically at exactly 0, and at p = 1 it
    # ends at exactly 1, because centre and spread are equal there. In floating
    # point they differ by about 1e-17, which leaves `low` above `point`. Snap
    # the two exact endpoints rather than leaving an interval that does not
    # contain its own estimate.
    if numerator == 0:
        low = 0.0
    if numerator == denominator:
        high = 1.0

    return Interval(
        numerator=numerator,
        denominator=denominator,
        point=p,
        low=low,
        high=high,
        confidence=confidence,
    )
