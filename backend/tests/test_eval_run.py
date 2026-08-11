"""A PCK row cannot be written without both counts.

The failure this prevents is silent and looks like progress: a model variant
that suppresses low confidence detections shrinks its own PCK denominator and
scores higher while detecting less. Storing only `denominator` makes that
invisible, and the two variants then get compared as though the numbers meant
the same thing.

Measured case in `docs/REPRO-RESULTS.md`: upstream PCK divides by predictions the
model flagged visible. For `segformerpp_b0` that equals the split size, 743 of
743, which is exactly the situation where the distinction is easiest to lose.
"""

import pytest

from src.eval.eval_run import build_eval_run, is_model_gated


def test_pck_row_requires_eligible_n():
    with pytest.raises(ValueError, match="eligible_n is required"):
        build_eval_run(metric="pck_2px", numerator=556, denominator=743)


def test_pck_row_with_both_counts_is_accepted():
    run = build_eval_run(
        metric="pck_2px",
        numerator=556,
        denominator=743,
        eligible_n=743,
        published_ref=0.750,
    )
    assert run.denominator == 743
    assert run.eligible_n == 743
    assert run.point_est == pytest.approx(556 / 743)
    assert run.ci_method == "wilson"
    assert run.published_ref == 0.750


def test_denominator_may_be_smaller_than_eligible_n():
    """The case the column exists for: the model rejected some of the set."""
    run = build_eval_run(
        metric="pck_5px", numerator=400, denominator=500, eligible_n=743
    )
    assert run.denominator == 500
    assert run.eligible_n == 743
    # The rate is over what the model kept, not over the split.
    assert run.point_est == pytest.approx(0.8)


def test_denominator_cannot_exceed_eligible_n():
    with pytest.raises(ValueError, match="exceeds eligible_n"):
        build_eval_run(
            metric="pck_2px", numerator=10, denominator=800, eligible_n=743
        )


def test_non_gated_metric_does_not_require_eligible_n():
    """Rally boundary recall has a denominator fixed by the label set."""
    run = build_eval_run(
        metric="rally_boundary_recall", numerator=94, denominator=100
    )
    assert run.eligible_n is None
    assert run.point_est == pytest.approx(0.94)


@pytest.mark.parametrize(
    "metric, gated",
    [
        ("pck_2px", True),
        ("PCK_20px", True),
        ("pck", True),
        ("rally_boundary_recall", False),
        ("bounce_placement_rate", False),
        ("stroke_side_accuracy", False),
    ],
)
def test_model_gated_classification(metric, gated):
    assert is_model_gated(metric) is gated


def test_zero_denominator_is_still_refused():
    """Inherited from wilson, asserted here so the guard is not lost later."""
    with pytest.raises(ValueError, match="denominator is zero"):
        build_eval_run(
            metric="pck_2px", numerator=0, denominator=0, eligible_n=743
        )


def test_every_row_carries_an_interval_and_its_counts():
    """No number leaves this module without the things that make it a claim."""
    run = build_eval_run(
        metric="pck_10px", numerator=675, denominator=743, eligible_n=743
    )
    row = run.as_row()
    for field in ("numerator", "denominator", "eligible_n", "point_est",
                  "ci_low", "ci_high", "ci_method"):
        assert row[field] is not None, f"{field} missing"
    assert row["ci_low"] < row["point_est"] < row["ci_high"]
