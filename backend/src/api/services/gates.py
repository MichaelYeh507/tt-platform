"""Which labeling target can move which seeded gate.

Lifted out of `routes/label_sets.py` when Phase 5 needed the same mapping from
the other direction: the labeling surface asks "which gates does this set move",
and the evidence surface asks "which labels would unlock this metric". Two
copies of that correspondence is how they come to disagree, and the thing they
would disagree about is which claims a visitor is allowed to see.

The thresholds themselves are not here. They live in `claim_gates`, seeded in
`0001_init.sql`, and hard rule 3 makes them unadjustable after results are seen.
A copy in application code is an edit waiting to happen.
"""

from __future__ import annotations

GATES_BY_TARGET: dict[str, tuple[str, ...]] = {
    "rally_boundary": ("rally_boundary_recall", "rally_boundary_precision"),
    "bounce": ("bounce_placement_rate",),
    "stroke_side": ("stroke_side_accuracy",),
    "ball_position": ("ball_detection_rate",),
}

TARGET_BY_GATE: dict[str, str] = {
    metric: target
    for target, metrics in GATES_BY_TARGET.items()
    for metric in metrics
}
