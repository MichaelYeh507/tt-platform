"""Distributions, and the two rules they must not break.

**Off table bounces are excluded, not clamped.** Spec section 12 test 4. A
clamped bounce is a fabricated observation sitting in an edge cell, and it biases
exactly the placement splits the heatmap exists to show. The test that matters
here puts a bounce well outside the surface and asserts that no cell gained a
count, rather than asserting only that a total went down.

**Nothing carries a shape without its n.** Migration 0003 states it: a
percentile without the count it was taken over is a number without a
denominator.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from tests.conftest import make_user, make_video, requires_db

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
def owner(conn, token_factory):
    user_id = make_user(conn)
    return {
        "id": user_id,
        "auth": {"Authorization": f"Bearer {token_factory(user_id)}"},
    }


@pytest.fixture
def match(conn, owner):
    with conn.cursor() as cur:
        cur.execute(
            "insert into matches (title, created_by) values (%s, %s) returning id",
            (f"TTHQ {uuid.uuid4().hex[:4]}", owner["id"]),
        )
        match_id = cur.fetchone()[0]
    video_id = make_video(conn, owner["id"], f"s{uuid.uuid4().hex[:5]}")
    with conn.cursor() as cur:
        cur.execute(
            "update videos set match_id = %s, fps = 50 where id = %s",
            (match_id, video_id),
        )
    return {"id": str(match_id), "video": str(video_id)}


def add_rally(conn, video_id, start, end):
    with conn.cursor() as cur:
        cur.execute(
            "insert into rallies (video_id, start_frame, end_frame) "
            "values (%s, %s, %s) returning id",
            (video_id, start, end),
        )
        return cur.fetchone()[0]


def add_bounce(conn, rally_id, x_m, y_m, frame=100):
    with conn.cursor() as cur:
        cur.execute(
            "insert into bounces (rally_id, frame_idx, x_m, y_m) "
            "values (%s, %s, %s, %s)",
            (rally_id, frame, x_m, y_m),
        )


# --------------------------------------------------------------------------
# The exclusion rule
# --------------------------------------------------------------------------


def test_an_off_table_bounce_is_excluded_and_lands_in_no_cell(
    api, owner, conn, match
):
    """The table is 2.74 by 1.525 m, centred, so x = 8.0 is far outside.

    Asserting on the cells rather than only on a count is the point: a clamped
    bounce would still reduce nothing and would quietly appear in an edge cell.
    """
    rally = add_rally(conn, match["video"], 100, 300)
    add_bounce(conn, rally, 0.0, 0.0)   # dead centre, on the table
    add_bounce(conn, rally, 8.0, 0.0)   # far beyond the far edge

    body = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()
    heat = body["bounce_placement"]

    assert heat["n"] == 1
    assert heat["n_excluded_off_table"] == 1
    assert sum(c["count"] for c in heat["cells"]) == 1, (
        "an excluded bounce must not appear in any cell"
    )
    # And specifically not in the edge cell it would clamp into.
    edge = next(
        c for c in heat["cells"]
        if c["ix"] == heat["grid_x"] - 1 and c["iy"] == heat["grid_y"] // 2
    )
    assert edge["count"] == 0


def test_a_bounce_just_outside_the_edge_is_still_excluded(
    api, owner, conn, match
):
    """Half the length is 1.37 m. 1.40 is outside it and there is no margin."""
    rally = add_rally(conn, match["video"], 100, 300)
    add_bounce(conn, rally, 1.40, 0.0)

    heat = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()["bounce_placement"]

    assert heat["n"] == 0
    assert heat["n_excluded_off_table"] == 1


def test_a_bounce_on_the_edge_is_kept(api, owner, conn, match):
    """`is_on_table` is inclusive at the boundary, so 1.37 exactly is on."""
    rally = add_rally(conn, match["video"], 100, 300)
    add_bounce(conn, rally, 1.37, 0.0)

    heat = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()["bounce_placement"]

    assert heat["n"] == 1
    assert heat["n_excluded_off_table"] == 0


def test_the_near_and_far_halves_land_on_opposite_sides_of_the_net(
    api, owner, conn, match
):
    """x < 0 is near, matching how `handlers.py` assigns `bounces.side`."""
    rally = add_rally(conn, match["video"], 100, 300)
    add_bounce(conn, rally, -1.0, 0.0)
    add_bounce(conn, rally, 1.0, 0.0)

    heat = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()["bounce_placement"]

    filled = [c for c in heat["cells"] if c["count"] > 0]
    assert len(filled) == 2
    near, far = sorted(filled, key=lambda c: c["ix"])
    assert near["ix"] < heat["grid_x"] / 2
    assert far["ix"] >= heat["grid_x"] / 2


# --------------------------------------------------------------------------
# Distributions carry their n
# --------------------------------------------------------------------------


def test_rally_lengths_are_binned_in_seconds_not_frames(api, owner, conn, match):
    """fps differs across sources, so a frame span is not a duration.

    200 frames at 50 fps is 4.0 s and belongs in the 4 to 5 s bin.
    """
    add_rally(conn, match["video"], 1_000, 1_200)

    dist = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()["rally_length"]

    assert dist["n"] == 1
    assert dist["unit"] == "seconds"
    assert dist["p50"] == pytest.approx(4.0)
    filled = [b for b in dist["bins"] if b["count"] > 0]
    assert len(filled) == 1
    assert filled[0]["lo"] == pytest.approx(4.0)


def test_binning_loses_no_rally(api, owner, conn, match):
    """The bins must account for every rally, including boundary exact ones.

    This is the invariant that catches the bug the test above found: edges that
    stopped at the maximum left the longest rally with no half open bin to land
    in, and an earlier special case papered over it by moving the value down one
    bin instead. Summing the bins is what makes that visible.
    """
    # 4.00 s exactly on a boundary, 0.02 s in the first bin, 5.30 s mid bin.
    add_rally(conn, match["video"], 0, 200)
    add_rally(conn, match["video"], 1_000, 1_001)
    add_rally(conn, match["video"], 2_000, 2_265)

    dist = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()["rally_length"]

    assert sum(b["count"] for b in dist["bins"]) == dist["n"] == 3


def test_an_empty_distribution_reports_n_zero_rather_than_omitting_itself(
    api, owner, conn, match
):
    """A match with no rallies has a shape of nothing, not an absent field."""
    body = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()

    assert body["rally_length"]["n"] == 0
    assert body["rally_length"]["p50"] is None
    assert body["rally_length"]["bins"] == []


def test_every_distribution_on_the_payload_carries_an_n(api, owner, conn, match):
    add_rally(conn, match["video"], 100, 300)

    body = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()

    for key in ("rally_length", "bounce_placement", "stroke_split"):
        assert "n" in body[key], f"{key} shipped without its denominator"


# --------------------------------------------------------------------------
# The qualifying claims
# --------------------------------------------------------------------------


def test_the_unmeasured_gates_travel_with_the_shapes_they_qualify(
    api, owner, conn, match
):
    """Spec section 12: the heatmap "inherits bounce accuracy; disclosed".

    Bounce placement and stroke side have no labels, so both come back gated. A
    surface that omitted them would show the shapes as though they were
    qualified.
    """
    body = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()
    by_metric = {c["metric"]: c for c in body["claims"]}

    assert by_metric["bounce_placement_rate"]["kind"] == "gated"
    assert by_metric["bounce_placement_rate"]["need"] == 150
    assert by_metric["stroke_side_accuracy"]["kind"] == "gated"
    assert by_metric["stroke_side_accuracy"]["need"] == 200


def test_no_claim_on_the_analytics_payload_escapes_its_gate(
    api, owner, conn, match
):
    body = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()

    for claim in body["claims"]:
        if claim["kind"] == "measured":
            assert claim["denominator"] >= 100
        else:
            assert "point_est" not in claim


# --------------------------------------------------------------------------
# In flight speed, the one shape here that nothing validates
# --------------------------------------------------------------------------


def add_trajectory(conn, rally_id, points):
    import json

    with conn.cursor() as cur:
        cur.execute(
            "insert into trajectories (rally_id, points) values (%s, %s)",
            (rally_id, json.dumps(points)),
        )


def test_speed_is_one_median_per_trajectory_not_one_per_frame_pair(
    api, owner, conn, match
):
    """The median is the noise suppression step and the reason this ships.

    Raw inter-frame speeds here are 1, 2 and 100 m/s. The 100 is the shape of the
    real failure: over the production trajectories, 8.8 percent of raw samples
    exceed 40 m/s and the worst is 302.94. One value per trajectory, the median,
    means the spike does not reach the chart.
    """
    rally = add_rally(conn, match["video"], 100, 300)
    add_trajectory(conn, rally, [
        {"t": 0.0, "x": 0.0, "y": 0.0, "z": 0.0},
        {"t": 1.0, "x": 1.0, "y": 0.0, "z": 0.0},    # 1 m/s
        {"t": 2.0, "x": 3.0, "y": 0.0, "z": 0.0},    # 2 m/s
        {"t": 3.0, "x": 103.0, "y": 0.0, "z": 0.0},  # 100 m/s
    ])

    dist = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()["in_flight_speed"]

    assert dist["n"] == 1, "one value per trajectory, not per frame pair"
    assert dist["maximum"] == pytest.approx(2.0), (
        "the 100 m/s spike must not survive the median"
    )


def test_the_speed_shape_declares_itself_unvalidated(api, owner, conn, match):
    """The disclosure travels in the payload, not in the frontend's memory.

    Hard rule 2 forbids a metric with no ground truth. This one ships by an
    explicit decision recorded on 2026-08-14, and `unvalidated` is what keeps
    that decision attached to the data instead of relying on a caption somebody
    can delete.
    """
    body = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()

    assert "in_flight_speed" in body["unvalidated"]
    # And it is the only one. Everything else is either measured or gated.
    assert body["unvalidated"] == ["in_flight_speed"]


def test_no_claim_pretends_to_qualify_the_speed_shape(api, owner, conn, match):
    """There must be no gate for it, or the card would look one session away.

    A gated card says labels would fix it and counts how many. Nothing about
    labeling this corpus produces a speed reference, so a seeded gate here would
    be a promise with no path behind it.
    """
    body = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()

    metrics = {c["metric"] for c in body["claims"]}
    assert not any("speed" in m for m in metrics)


def test_a_malformed_point_removes_its_pairs_and_contributes_no_zero(
    api, owner, conn, match
):
    """A missing coordinate is not an observation of zero speed.

    Pairing is consecutive, so one bad point removes the two pairs that touch it
    rather than being bridged over. The surviving pair here is p0 to p1 at
    3 m/s, and the assertion that matters is that the median is that and not
    something pulled toward zero by the pairs that could not be computed.
    """
    rally = add_rally(conn, match["video"], 100, 300)
    add_trajectory(conn, rally, [
        {"t": 0.0, "x": 0.0, "y": 0.0, "z": 0.0},
        {"t": 1.0, "x": 3.0, "y": 0.0, "z": 0.0},   # 3 m/s, the only good pair
        {"t": 2.0, "y": 0.0, "z": 0.0},             # no x, kills both its pairs
        {"t": 3.0, "x": 9.0, "y": 0.0, "z": 0.0},
    ])

    dist = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()["in_flight_speed"]

    assert dist["n"] == 1
    assert dist["p50"] == pytest.approx(3.0)


def test_a_trajectory_with_no_usable_pair_is_excluded_from_the_denominator(
    api, owner, conn, match
):
    """It must not appear as a rally whose speed happened to be zero.

    n is the count of trajectories that produced a value, so a trajectory that
    produced none is absent from it. Counting it would inflate the denominator
    with rallies the statistic says nothing about.
    """
    rally = add_rally(conn, match["video"], 100, 300)
    add_trajectory(conn, rally, [
        {"t": 0.0, "x": 0.0, "y": 0.0, "z": 0.0},
        {"t": 1.0, "y": 0.0, "z": 0.0},
    ])

    dist = api.get(
        f"/matches/{match['id']}/analytics", headers=owner["auth"]
    ).json()["in_flight_speed"]

    assert dist["n"] == 0
    assert dist["bins"] == []


# --------------------------------------------------------------------------
# Trajectories, and the rule that nothing is clipped
# --------------------------------------------------------------------------


def test_sub_floor_points_are_returned_not_clipped(api, owner, conn, match):
    """The measurement is only visible if the impossible points survive.

    Measured 2026-08-14 over the production corpus: 22.6 percent of
    reconstructed points sit below z = 0 and 215 of 242 paths contain at least
    one. A viewer that dropped them would draw clean arcs and would look like a
    working 3D feature.
    """
    rally = add_rally(conn, match["video"], 100, 300)
    add_trajectory(conn, rally, [
        {"t": 0.0, "x": 0.0, "y": 0.0, "z": 1.0},
        {"t": 0.1, "x": 0.1, "y": 0.0, "z": -0.5},   # under the floor
        {"t": 0.2, "x": 0.2, "y": 0.0, "z": 0.9},
    ])

    body = api.get(
        f"/matches/{match['id']}/trajectories", headers=owner["auth"]
    ).json()

    path = body["trajectories"][0]
    assert path["n_points"] == 3, "no point may be dropped"
    assert any(p["z"] < 0 for p in path["points"]), (
        "the sub floor point must reach the client"
    )
    assert path["n_below_floor"] == 1
    assert body["n_below_floor"] == 1


def test_a_trajectory_carries_its_rallys_bounce_frames_in_order(
    api, owner, conn, match
):
    """The viewer breaks the drawn line at real contacts, so each path travels
    with its rally's bounce frames. Frames only, in order, and an empty list
    for a rally with no bounce: the field must never invent a contact."""
    with_bounces = add_rally(conn, match["video"], 100, 300)
    add_trajectory(conn, with_bounces, [
        {"t": 0.0, "x": 0.0, "y": 0.0, "z": 1.0},
        {"t": 0.1, "x": 0.1, "y": 0.0, "z": 0.9},
    ])
    add_bounce(conn, with_bounces, 0.5, 0.2, frame=220)
    add_bounce(conn, with_bounces, -0.4, 0.1, frame=140)

    without = add_rally(conn, match["video"], 1000, 1200)
    add_trajectory(conn, without, [
        {"t": 0.0, "x": 0.0, "y": 0.0, "z": 1.0},
        {"t": 0.1, "x": 0.1, "y": 0.0, "z": 0.9},
    ])

    body = api.get(
        f"/matches/{match['id']}/trajectories", headers=owner["auth"]
    ).json()

    by_rally = {t["rally_id"]: t for t in body["trajectories"]}
    assert by_rally[str(with_bounces)]["bounce_frames"] == [140, 220]
    assert by_rally[str(without)]["bounce_frames"] == []


def test_a_trajectory_carries_its_bounce_placements(api, owner, conn, match):
    """Each contact travels with its measured table coordinates, in the same
    signed table centred frame the points use, so the illustrative fit can
    pin an arc to where the bounce detector put the contact. A contact with
    no placement travels with nulls rather than being dropped, because
    dropping it would make `bounces` disagree with `bounce_frames` for a
    reason nothing recorded."""
    rally = add_rally(conn, match["video"], 100, 300)
    add_trajectory(conn, rally, [
        {"t": 0.0, "x": 0.0, "y": 0.0, "z": 1.0},
        {"t": 0.1, "x": 0.1, "y": 0.0, "z": 0.9},
    ])
    add_bounce(conn, rally, -0.4, 0.1, frame=140)
    add_bounce(conn, rally, None, None, frame=220)

    body = api.get(
        f"/matches/{match['id']}/trajectories", headers=owner["auth"]
    ).json()

    path = next(t for t in body["trajectories"] if t["rally_id"] == str(rally))
    assert path["bounces"] == [
        {"frame": 140, "x": -0.4, "y": 0.1},
        {"frame": 220, "x": None, "y": None},
    ]
    assert path["bounce_frames"] == [140, 220], (
        "the two fields must describe the same contacts"
    )


def test_the_sub_floor_rate_is_over_the_match_not_the_returned_slice(
    api, owner, conn, match
):
    """Otherwise `limit` would change the rate a reader is shown.

    Three paths exist, one is returned, and the totals still describe all three.
    """
    for i in range(3):
        rally = add_rally(conn, match["video"], 1_000 * (i + 1), 1_000 * (i + 1) + 100)
        add_trajectory(conn, rally, [
            {"t": 0.0, "x": 0.0, "y": 0.0, "z": -1.0},
            {"t": 0.1, "x": 0.1, "y": 0.0, "z": 1.0},
        ])

    body = api.get(
        f"/matches/{match['id']}/trajectories?limit=1", headers=owner["auth"]
    ).json()

    assert len(body["trajectories"]) == 1, "the list is truncated"
    assert body["n_points"] == 6, "but the totals are over the match"
    assert body["n_below_floor"] == 3
    assert body["n_trajectories_with_sub_floor"] == 3


def test_a_path_is_never_truncated_only_the_list_is(api, owner, conn, match):
    """A partial arc would misrepresent the shape being judged."""
    rally = add_rally(conn, match["video"], 100, 900)
    points = [
        {"t": i / 50, "x": i / 100, "y": 0.0, "z": 1.0} for i in range(120)
    ]
    add_trajectory(conn, rally, points)

    body = api.get(
        f"/matches/{match['id']}/trajectories?limit=1", headers=owner["auth"]
    ).json()

    assert len(body["trajectories"][0]["points"]) == 120


def test_the_table_geometry_travels_with_the_paths(api, owner, conn, match):
    """"Below the floor" is only legible if the floor's height is known."""
    body = api.get(
        f"/matches/{match['id']}/trajectories", headers=owner["auth"]
    ).json()

    assert body["table_length_m"] == pytest.approx(2.74)
    assert body["table_width_m"] == pytest.approx(1.525)
    assert body["table_height_m"] == pytest.approx(0.76)


def test_trajectories_require_a_caller_and_a_real_match(api, owner, match):
    assert api.get(f"/matches/{match['id']}/trajectories").status_code == 401
    missing = "00000000-0000-0000-0000-000000000000"
    assert (
        api.get(
            f"/matches/{missing}/trajectories", headers=owner["auth"]
        ).status_code
        == 404
    )


def test_analytics_requires_a_caller_and_a_real_match(api, owner, match):
    assert api.get(f"/matches/{match['id']}/analytics").status_code == 401
    missing = "00000000-0000-0000-0000-000000000000"
    assert (
        api.get(f"/matches/{missing}/analytics", headers=owner["auth"]).status_code
        == 404
    )
