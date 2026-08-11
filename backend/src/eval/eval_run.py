"""Construction of `eval_runs` rows, with the guards the table's checks enforce.

No database exists yet. This is the same contract expressed in Python, so the
rules are testable now and so nothing can assemble a row in memory that the DDL
in `TT-PLATFORM-SPEC.md` section 6 would reject.

The rule this module exists for: a metric whose denominator the model itself
chooses cannot be written without also recording the fixed set size it chose
from. Upstream PCK divides by predictions the model flagged visible. A variant
that suppressed low confidence detections would score higher while detecting
less, and PCK alone would not show it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional

from src.eval.wilson import DEFAULT_CONFIDENCE, wilson

# Metrics where the model decides what lands in the denominator. Matches the
# `metric not like 'pck%'` check constraint on eval_runs.
MODEL_GATED_PREFIXES = ("pck",)


def is_model_gated(metric: str) -> bool:
    """Does this metric let the model choose its own denominator."""
    return metric.lower().startswith(MODEL_GATED_PREFIXES)


@dataclass(frozen=True)
class EvalRun:
    """One row of `eval_runs`. Every field the table requires, none it does not."""

    metric: str
    numerator: int
    denominator: int
    point_est: float
    ci_low: float
    ci_high: float
    ci_method: str
    eligible_n: Optional[int] = None
    stratum: Optional[str] = None
    published_ref: Optional[float] = None
    config: Optional[dict] = None

    def as_row(self) -> dict:
        row = asdict(self)
        row["config"] = self.config or {}
        return row


def build_eval_run(
    metric: str,
    numerator: int,
    denominator: int,
    eligible_n: Optional[int] = None,
    stratum: Optional[str] = None,
    published_ref: Optional[float] = None,
    config: Optional[dict] = None,
    confidence: float = DEFAULT_CONFIDENCE,
) -> EvalRun:
    """Build a row, or raise.

    Raises rather than returning a gated shape, because a gate is about having
    too few observations and these failures are about the row being malformed.
    The `{gated: true, have: n, need: m}` shape belongs at the API boundary,
    where `claim_gates` is consulted.
    """
    if not metric:
        raise ValueError("metric is required")

    if is_model_gated(metric) and eligible_n is None:
        raise ValueError(
            f"{metric!r} lets the model choose its own denominator, so "
            "eligible_n is required. Recording only the denominator makes the "
            "rate incomparable across model variants"
        )

    if eligible_n is not None:
        if eligible_n <= 0:
            raise ValueError(f"eligible_n must be positive, got {eligible_n}")
        if denominator > eligible_n:
            raise ValueError(
                f"denominator {denominator} exceeds eligible_n {eligible_n}, "
                "which would mean the model scored items that were not in the set"
            )

    # wilson raises on a zero or negative denominator and on impossible counts,
    # so those cases do not need repeating here.
    interval = wilson(numerator, denominator, confidence=confidence)

    return EvalRun(
        metric=metric,
        numerator=numerator,
        denominator=denominator,
        point_est=interval.point,
        ci_low=interval.low,
        ci_high=interval.high,
        ci_method=interval.method,
        eligible_n=eligible_n,
        stratum=stratum,
        published_ref=published_ref,
        config=config,
    )
