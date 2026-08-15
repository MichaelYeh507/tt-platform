"""The evidence surface, and the gate that stands in front of it.

The property under test is not "the route returns rows". It is that **no
response body anywhere on this surface carries a point estimate whose
denominator is below the seeded threshold**, whatever the row in the table says.
That is hard rule 1 expressed as a test over the wire rather than over a
function, because the handoff's recurring defect class is that nothing executes
the thing.

Values used here are shaped like Phase 4's but the numbers are fixture numbers.
Nothing in this file should be read as a measurement.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from tests.conftest import (
    make_frozen_frame_set,
    make_user,
    make_video,
    requires_db,
)

pytestmark = requires_db


@pytest.fixture
def api(schema, conn, verifier):
    from psycopg_pool import ConnectionPool

    from src.api import db as api_db
    from src.api.app import create_app

    pool = ConnectionPool(conninfo=schema, min_size=1, max_size=4, open=True)
    api_db.set_pool(pool)

    app = create_app()
    app.state.token_verifier = verifier
    try:
        with TestClient(app) as client:
            yield client
    finally:
        api_db.set_pool(None)
        pool.close()


@pytest.fixture
def viewer(conn, token_factory):
    user_id = make_user(conn)
    return {
        "id": user_id,
        "auth": {"Authorization": f"Bearer {token_factory(user_id)}"},
    }


@pytest.fixture
def frame_set(conn, viewer):
    """Wide enough that the fixture's denominators are legal.

    `eval_runs_need_a_frozen_frame_set()` refuses a row whose eligible_n exceeds
    the frames in the set, which caught a three frame set here. The guard is
    right and the fixture was wrong: a denominator of 200 has to have come from
    at least 200 frames.
    """
    video_id = make_video(conn, viewer["id"], "10")
    return make_frozen_frame_set(
        conn, video_id, list(range(600)), name=f"fs-{uuid.uuid4().hex[:6]}"
    )


def write_eval_run(conn, frame_set_id, **kwargs):
    """Insert an eval_runs row as the service role, which is how they arrive.

    The harness writes these; nothing holding a browser session can. Doing it
    here as the owning connection mirrors that rather than testing a path the
    product does not have.
    """
    row = {
        "metric": "rally_boundary_recall",
        "stratum": None,
        "numerator": 93,
        "denominator": 200,
        "eligible_n": None,
        "point_est": 0.465,
        "ci_low": 0.397,
        "ci_high": 0.534,
        "ci_method": "wilson",
        "config": '{"unit": "proportion"}',
    }
    row.update(kwargs)
    with conn.cursor() as cur:
        cur.execute(
            """
            insert into eval_runs
              (frame_set_id, metric, stratum, numerator, denominator, eligible_n,
               point_est, ci_low, ci_high, ci_method, config)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            returning id
            """,
            (
                frame_set_id, row["metric"], row["stratum"], row["numerator"],
                row["denominator"], row["eligible_n"], row["point_est"],
                row["ci_low"], row["ci_high"], row["ci_method"], row["config"],
            ),
        )
        return cur.fetchone()[0]


# ---------------------------------------------------------------------------
# The rule itself
# ---------------------------------------------------------------------------


def test_a_stratum_below_its_gate_is_never_returned_measured(api, viewer, conn, frame_set):
    """The case NEXT-SESSION names: per source rows exist and all are under 100.

    A real Wilson interval computed over 80 boundaries is still not sayable, and
    this is the assertion that stops somebody surfacing it by widening a query.
    """
    write_eval_run(
        conn, frame_set, stratum="03", numerator=21, denominator=80,
        point_est=0.263, ci_low=0.175, ci_high=0.373,
    )

    body = api.get("/evidence/claims", headers=viewer["auth"]).json()
    strata = [c for c in body if c.get("stratum") == "03"]

    assert strata, "the stratum row should still appear, gated"
    for claim in strata:
        assert claim["kind"] == "gated"
        assert "point_est" not in claim
        # Its own count, not the corpus wide label total.
        assert claim["have"] == 80
        assert claim["need"] == 100


def test_a_pooled_row_above_its_gate_is_returned_measured(api, viewer, conn, frame_set):
    write_eval_run(conn, frame_set)

    body = api.get("/evidence/claims", headers=viewer["auth"]).json()
    pooled = [
        c for c in body
        if c["metric"] == "rally_boundary_recall" and c.get("stratum") is None
    ]

    assert len(pooled) == 1
    claim = pooled[0]
    assert claim["kind"] == "measured"
    assert claim["denominator"] == 200
    assert claim["numerator"] == 93
    assert claim["ci_method"] == "wilson"
    assert claim["unit"] == "proportion"


def test_no_response_carries_a_rate_without_clearing_its_gate(api, viewer, conn, frame_set):
    """The property, over every row on the surface at once."""
    write_eval_run(conn, frame_set)
    write_eval_run(conn, frame_set, stratum="03", denominator=80, numerator=21)
    write_eval_run(conn, frame_set, stratum="start", denominator=99, numerator=40)

    for path in ("/evidence/claims", "/evidence/headline"):
        for claim in api.get(path, headers=viewer["auth"]).json():
            if claim["kind"] == "measured":
                assert claim["denominator"] >= 100, (
                    f"{path} returned {claim['metric']} "
                    f"stratum={claim.get('stratum')} measured on "
                    f"n={claim['denominator']}, below its seeded gate"
                )
            else:
                assert claim["gated"] is True
                assert "point_est" not in claim


# ---------------------------------------------------------------------------
# The median, which is the row that formats wrong if ci_method is ignored
# ---------------------------------------------------------------------------


def test_the_median_offset_row_keeps_its_method_and_unit(api, viewer, conn, frame_set):
    write_eval_run(
        conn, frame_set,
        metric="rally_boundary_median_offset_frames",
        numerator=None, denominator=193, point_est=12.0,
        ci_low=8, ci_high=15, ci_method="order_statistic",
        config='{"unit": "frames", "censored_at_tolerance": true}',
    )

    body = api.get("/evidence/claims", headers=viewer["auth"]).json()
    offset = [
        c for c in body
        if c["metric"] == "rally_boundary_median_offset_frames"
    ]

    assert len(offset) == 1
    claim = offset[0]
    assert claim["ci_method"] == "order_statistic"
    assert claim["unit"] == "frames"
    # Null on purpose: a median is not a count of successes.
    assert claim["numerator"] is None
    assert claim["config"]["censored_at_tolerance"] is True


def test_a_metric_with_no_seeded_gate_passes_through_measured(
    api, viewer, conn, frame_set
):
    """Pins current behaviour on `rally_boundary_median_offset_frames`.

    That metric has no row in `claim_gates`, so nothing here gates it and its
    strata reach the surface at any n. Against the real database that is 18
    rows, down to n = 14.

    This is deliberate as far as it goes. Hard rule 1 governs **rates**, and a
    median in frames is not one; the pooled row at n = 93 is one of the project's
    three published Phase 4 numbers, so a threshold of 100 would delete a
    headline measurement; and hard rule 3 forbids seeding a gate now that the
    numbers have been seen. Every row still carries its own n, which is what the
    rule actually asks for.

    **It is also an open decision**, recorded rather than settled: whether a
    median over 14 boundaries should reach a card at all is a question for
    whoever owns the exit conditions. If the answer is no, the fix is a seeded
    threshold and not a filter written here.
    """
    write_eval_run(
        conn, frame_set,
        metric="rally_boundary_median_offset_frames",
        stratum="source=01,kind=start",
        numerator=None, denominator=14, point_est=12.0,
        ci_low=8, ci_high=15, ci_method="order_statistic",
        config='{"unit": "frames"}',
    )

    body = api.get("/evidence/claims", headers=viewer["auth"]).json()
    row = next(
        c for c in body
        if c["metric"] == "rally_boundary_median_offset_frames"
    )
    assert row["kind"] == "measured"
    # The denominator travels with it, which is the part hard rule 1 requires.
    assert row["denominator"] == 14


def test_a_row_with_no_interval_does_not_500_and_publishes_no_estimate(
    api, viewer, conn, frame_set
):
    """The defect this branch exists for, and it was a 500 on real data.

    Four rows in the production table have null bounds because no rank bounds a
    median at 95 percent below n = 6. `MeasuredClaimOut.ci_low` is non optional,
    so serialising one raised ValidationError and the route answered 500. Every
    fixture written before this had an interval, so the suite stayed green.
    """
    write_eval_run(
        conn, frame_set,
        metric="rally_boundary_median_offset_frames",
        stratum="source=03,kind=start",
        numerator=None, denominator=1, point_est=-18.0,
        ci_low=None, ci_high=None, ci_method="order_statistic",
        config='{"unit": "frames"}',
    )

    response = api.get("/evidence/claims", headers=viewer["auth"])
    assert response.status_code == 200, response.text

    row = next(
        c for c in response.json()
        if c["metric"] == "rally_boundary_median_offset_frames"
    )
    assert row["kind"] == "no_interval"
    assert row["n"] == 1
    # The estimate is not published. A median of one observation with nothing
    # around it is the trap the null bounds exist to avoid, one step later.
    assert "point_est" not in row
    assert "ci_low" not in row
    assert row["rationale"] == "no order statistic interval exists at n = 1"


def test_a_small_stratum_that_does_have_an_interval_is_kept(
    api, viewer, conn, frame_set
):
    """Decided 2026-08-14: the interval does the work, not a new threshold.

    n = 14 with bounds of -29 and +21 satisfies the rule as written, a
    denominator and an order statistic interval, both rendered. Seeding a
    threshold for the median after the numbers were read is what hard rule 3
    forbids, so the wide interval is the disclosure.
    """
    write_eval_run(
        conn, frame_set,
        metric="rally_boundary_median_offset_frames",
        stratum="source=01,kind=start",
        numerator=None, denominator=14, point_est=12.0,
        ci_low=-29, ci_high=21, ci_method="order_statistic",
        config='{"unit": "frames"}',
    )

    body = api.get("/evidence/claims", headers=viewer["auth"]).json()
    row = next(
        c for c in body
        if c["metric"] == "rally_boundary_median_offset_frames"
    )
    assert row["kind"] == "measured"
    assert row["denominator"] == 14
    assert (row["ci_low"], row["ci_high"]) == (-29.0, 21.0)


def test_the_headline_carries_every_pooled_number_not_only_the_seeded_gates(
    api, viewer, conn, frame_set
):
    """The median is one of Phase 4's three published numbers and has no gate.

    Driving the headline off `claim_gates` alone dropped it, because the five
    seeded gates are all proportions and a median is not a rate. Found by
    reading the real table; no fixture would have shown it.
    """
    write_eval_run(conn, frame_set)
    write_eval_run(
        conn, frame_set,
        metric="rally_boundary_median_offset_frames",
        numerator=None, denominator=93, point_est=12.0,
        ci_low=8, ci_high=15, ci_method="order_statistic",
        config='{"unit": "frames"}',
    )

    body = api.get("/evidence/headline", headers=viewer["auth"]).json()
    metrics = {c["metric"] for c in body}

    assert "rally_boundary_median_offset_frames" in metrics
    # The gates with nothing behind them still appear.
    assert {"bounce_placement_rate", "stroke_side_accuracy",
            "ball_detection_rate"} <= metrics

    median = next(
        c for c in body
        if c["metric"] == "rally_boundary_median_offset_frames"
    )
    assert median["kind"] == "measured"
    assert median["unit"] == "frames"
    assert median["ci_method"] == "order_statistic"


def test_a_row_with_no_unit_in_config_is_not_assumed_to_be_a_proportion(
    api, viewer, conn, frame_set
):
    """Defaulting an absent unit to proportion is the 1200 percent bug."""
    write_eval_run(conn, frame_set, config="{}")

    body = api.get("/evidence/claims", headers=viewer["auth"]).json()
    claim = next(c for c in body if c["metric"] == "rally_boundary_recall")
    assert claim["unit"] == "unknown"


# ---------------------------------------------------------------------------
# Gates with nothing behind them
# ---------------------------------------------------------------------------


def test_every_seeded_gate_appears_on_the_headline_even_with_no_rows(api, viewer):
    """Three of the five have no labels at all and must render, not vanish.

    A surface that omits what it has not measured is indistinguishable from one
    that never intended to measure it.
    """
    body = api.get("/evidence/headline", headers=viewer["auth"]).json()
    metrics = {c["metric"] for c in body}

    assert metrics == {
        "rally_boundary_recall",
        "rally_boundary_precision",
        "bounce_placement_rate",
        "stroke_side_accuracy",
        "ball_detection_rate",
    }
    for claim in body:
        assert claim["kind"] == "gated"
        assert claim["have"] == 0
        # The seeded rationale travels with the gate, so a visitor can see why
        # the threshold is where it is.
        assert claim["rationale"]


def test_the_seeded_thresholds_are_reported_as_seeded(api, viewer):
    """Read from claim_gates, never written in application code."""
    body = api.get("/evidence/headline", headers=viewer["auth"]).json()
    need = {c["metric"]: c["need"] for c in body}

    assert need == {
        "rally_boundary_recall": 100,
        "rally_boundary_precision": 100,
        "bounce_placement_rate": 150,
        "stroke_side_accuracy": 200,
        "ball_detection_rate": 500,
    }


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------


def test_the_surface_requires_a_caller_rather_than_returning_an_empty_page(api):
    """`0002_rls.sql` gives anon no select policy on eval_runs.

    Serving this to anon would return zero rows, not an error, and render as a
    project with no measurements. A 401 says what actually happened.

    This is the assertion that holds the 2026-08-14 decision in place. Phase 5's
    exit condition was restated to a signed in stranger rather than met by
    granting anon select, so a later change that opens this route to anon should
    fail here and be made deliberately.
    """
    for path in ("/evidence/claims", "/evidence/headline"):
        assert api.get(path).status_code == 401


def test_a_browser_session_still_cannot_write_a_number(api, viewer):
    """No write route exists, and the absence is the point."""
    response = api.post("/evidence/claims", headers=viewer["auth"], json={})
    assert response.status_code in (404, 405)
