"""The per frame ball positions that draw the overlay on the footage.

Written alongside the route rather than after it, because it produces numbers a
surface renders.

**The case this file exists for is the overlapping detect jobs.** `detections`
is keyed by `job_id`, and in the real database video 01 carries four succeeded
detect jobs each covering frames 1 to 299, plus one covering 7,852 to 29,999,
and video 10 carries three small ones and one large. A plain join returns four
positions for one instant. The four differ only in the seventh decimal, being
re-runs of the same model over the same pixels, so an overlay built on the naive
query renders smoothly and is wrong about what it is drawing. Nothing in the
suite would have caught it, because nothing would have executed the query
against a video with two jobs. `test_one_point_per_frame_across_overlapping_jobs`
is that execution.

The second thing guarded here is that a gap stays a gap. There is no
interpolation in the service and a test asserts the absence, so adding one later
means deleting an assertion that says why not.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from src.api.services.ball_track import MAX_SPAN_FRAMES, ball_track, clamp_span
from tests.conftest import as_user, make_user, make_video, requires_db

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


def make_detect_job(conn, video_id, started_at):
    with conn.cursor() as cur:
        cur.execute(
            "insert into jobs (video_id, kind, status, started_at) "
            "values (%s, 'detect', 'succeeded', %s) returning id",
            (video_id, started_at),
        )
        return cur.fetchone()[0]


def add_detections(conn, job_id, rows):
    """`rows` is an iterable of (frame_idx, x_px, y_px)."""
    with conn.cursor() as cur:
        cur.executemany(
            "insert into detections (job_id, frame_idx, x_px, y_px) "
            "values (%s, %s, %s, %s)",
            [(job_id, f, x, y) for f, x, y in rows],
        )


def make_rally(conn, video_id, start_frame, end_frame):
    with conn.cursor() as cur:
        cur.execute(
            "insert into rallies (video_id, start_frame, end_frame) "
            "values (%s, %s, %s) returning id",
            (video_id, start_frame, end_frame),
        )
        return cur.fetchone()[0]


def add_bounce(conn, rally_id, frame_idx, x_m=0.5, y_m=1.2, side="near"):
    with conn.cursor() as cur:
        cur.execute(
            "insert into bounces (rally_id, frame_idx, x_m, y_m, side) "
            "values (%s, %s, %s, %s, %s)",
            (rally_id, frame_idx, x_m, y_m, side),
        )


def track_as(conn, user_id, video_id, from_frame, to_frame):
    """Run the service under `user_id`'s identity, the way the API does.

    **This must go through `as_user`, which opens a transaction.** The first
    version of this helper called `switch_role` on the `conn` fixture, and that
    fixture is `autocommit=True`, so the `set local role` it issues lasts for one
    implicit single statement transaction and is gone by the next query. The
    reads then ran as `postgres`, which owns the tables and is exempt from their
    policies, and two RLS tests here passed while asserting nothing. That is the
    same shape as the vacuous pass PROJECT-STATE records as a defect, and the
    fix is the fixture rather than the assertion.
    """
    with as_user(conn, user_id) as cur:
        return ball_track(cur, video_id, from_frame, to_frame)


# --------------------------------------------------------------------------
# The window arithmetic, which needs no database.
# --------------------------------------------------------------------------


def test_clamp_span_orders_a_reversed_pair():
    assert clamp_span(900, 100) == (100, 900)


def test_clamp_span_floors_a_negative_start():
    assert clamp_span(-50, 100) == (0, 100)


def test_clamp_span_allows_exactly_the_maximum():
    lo, hi = clamp_span(0, MAX_SPAN_FRAMES - 1)
    assert hi - lo + 1 == MAX_SPAN_FRAMES


def test_clamp_span_refuses_one_frame_past_the_maximum():
    with pytest.raises(ValueError, match="exceeds"):
        clamp_span(0, MAX_SPAN_FRAMES)


def test_clamp_span_refuses_rather_than_truncating():
    """Truncating silently renders as the ball vanishing halfway through."""
    with pytest.raises(ValueError):
        clamp_span(0, 30_000)


# --------------------------------------------------------------------------
# Against real Postgres, under the caller's RLS.
# --------------------------------------------------------------------------


def test_returns_the_points_in_the_window(conn, owner):
    video = make_video(conn, owner["id"], "01")
    job = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, job, [(10, 100.0, 200.0), (11, 110.0, 210.0)])

    track = track_as(conn, owner["id"], str(video), 0, 100)

    assert [p.frame_idx for p in track.points] == [10, 11]
    assert track.points[0].x_px == pytest.approx(100.0)
    assert track.n_frames_with_a_point == 2
    assert track.n_frames_requested == 101


def test_excludes_points_outside_the_window(conn, owner):
    video = make_video(conn, owner["id"], "01")
    job = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, job, [(5, 1.0, 1.0), (50, 2.0, 2.0), (500, 3.0, 3.0)])

    track = track_as(conn, owner["id"], str(video), 10, 100)

    assert [p.frame_idx for p in track.points] == [50]


def test_one_point_per_frame_across_overlapping_jobs(conn, owner):
    """The defect this module was written to avoid.

    Two succeeded detect jobs cover the same frames, which is the real shape of
    videos 01 and 10. Without `distinct on` this returns two positions per frame
    and the overlay draws whichever arrives last.
    """
    video = make_video(conn, owner["id"], "01")
    old = make_detect_job(conn, video, "2026-08-11T10:00:00Z")
    new = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, old, [(1, 10.0, 10.0), (2, 20.0, 20.0)])
    add_detections(conn, new, [(1, 11.0, 11.0), (2, 21.0, 21.0)])

    track = track_as(conn, owner["id"], str(video), 0, 10)

    assert [p.frame_idx for p in track.points] == [1, 2]
    # The newer job wins, and the count says the window straddled two runs.
    assert [p.x_px for p in track.points] == [11.0, 21.0]
    assert track.n_jobs == 1


def test_a_window_spanning_two_jobs_reports_both(conn, owner):
    """`n_jobs` is provenance, and it counts what was actually drawn from."""
    video = make_video(conn, owner["id"], "01")
    first = make_detect_job(conn, video, "2026-08-11T10:00:00Z")
    second = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, first, [(1, 10.0, 10.0)])
    add_detections(conn, second, [(500, 20.0, 20.0)])

    track = track_as(conn, owner["id"], str(video), 0, 1000)

    assert track.n_jobs == 2


def test_job_selection_is_deterministic_when_started_at_ties(conn, owner):
    """Two jobs at the same instant still resolve the same way every call.

    `started_at desc` alone leaves the choice to the planner. The `id desc` tie
    break is what makes a reload draw the same ball.
    """
    video = make_video(conn, owner["id"], "01")
    same = "2026-08-14T10:00:00Z"
    a = make_detect_job(conn, video, same)
    b = make_detect_job(conn, video, same)
    add_detections(conn, a, [(1, 10.0, 10.0)])
    add_detections(conn, b, [(1, 20.0, 20.0)])
    expected = 20.0 if str(b) > str(a) else 10.0

    seen = {
        track_as(conn, owner["id"], str(video), 0, 10).points[0].x_px
        for _ in range(5)
    }

    assert seen == {expected}


def test_a_job_with_no_started_at_loses_to_one_that_has_it(conn, owner):
    video = make_video(conn, owner["id"], "01")
    unknown = make_detect_job(conn, video, None)
    real = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, unknown, [(1, 99.0, 99.0)])
    add_detections(conn, real, [(1, 11.0, 11.0)])

    track = track_as(conn, owner["id"], str(video), 0, 10)

    assert track.points[0].x_px == pytest.approx(11.0)


def test_only_detect_jobs_contribute(conn, owner):
    """A rally or bounce job has no business writing detections, but the query
    filters on kind rather than trusting that."""
    video = make_video(conn, owner["id"], "01")
    detect = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    with conn.cursor() as cur:
        cur.execute(
            "insert into jobs (video_id, kind, status, started_at) "
            "values (%s, 'rally', 'succeeded', '2026-08-15T10:00:00Z') returning id",
            (video,),
        )
        other = cur.fetchone()[0]
    add_detections(conn, detect, [(1, 10.0, 10.0)])
    add_detections(conn, other, [(1, 77.0, 77.0)])

    track = track_as(conn, owner["id"], str(video), 0, 10)

    assert track.points[0].x_px == pytest.approx(10.0)


def test_a_frame_with_no_detection_is_absent_and_stays_absent(conn, owner):
    """Hard requirement, and the reason this route exists in this shape.

    Frames 1 and 3 have positions, frame 2 does not. Nothing may appear at
    frame 2. If a future change interpolates, this fails.
    """
    video = make_video(conn, owner["id"], "01")
    job = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, job, [(1, 10.0, 10.0), (3, 30.0, 30.0)])

    track = track_as(conn, owner["id"], str(video), 0, 10)

    assert [p.frame_idx for p in track.points] == [1, 3]
    assert all(p.frame_idx != 2 for p in track.points)
    assert track.n_frames_with_a_point == 2


def test_a_null_coordinate_is_not_a_point(conn, owner):
    video = make_video(conn, owner["id"], "01")
    job = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    with conn.cursor() as cur:
        cur.execute(
            "insert into detections (job_id, frame_idx, x_px, y_px) "
            "values (%s, 1, null, null)",
            (job,),
        )
    add_detections(conn, job, [(2, 20.0, 20.0)])

    track = track_as(conn, owner["id"], str(video), 0, 10)

    assert [p.frame_idx for p in track.points] == [2]


def test_bounces_take_the_pixel_of_the_detection_on_their_frame(conn, owner):
    video = make_video(conn, owner["id"], "01")
    job = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, job, [(40, 640.0, 480.0)])
    rally = make_rally(conn, video, 10, 100)
    add_bounce(conn, rally, 40)

    track = track_as(conn, owner["id"], str(video), 0, 200)

    assert len(track.bounces) == 1
    assert track.bounces[0].x_px == pytest.approx(640.0)
    assert track.bounces[0].y_px == pytest.approx(480.0)
    assert track.bounces[0].is_placeable
    assert track.n_bounces_without_a_pixel == 0


def test_a_bounce_on_a_frame_with_no_detection_has_no_pixel(conn, owner):
    """It still travels. A bounce that cannot be placed is not a bounce that
    did not happen, and the readout has to be able to say which."""
    video = make_video(conn, owner["id"], "01")
    job = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, job, [(39, 100.0, 100.0)])
    rally = make_rally(conn, video, 10, 100)
    add_bounce(conn, rally, 40)

    track = track_as(conn, owner["id"], str(video), 0, 200)

    assert len(track.bounces) == 1
    assert track.bounces[0].x_px is None
    assert track.bounces[0].y_px is None
    assert not track.bounces[0].is_placeable
    assert track.n_bounces_without_a_pixel == 1
    # The table coordinates are still there; only the image position is unknown.
    assert track.bounces[0].x_m == pytest.approx(0.5)


def test_carries_the_video_geometry_the_overlay_needs(conn, owner):
    video = make_video(conn, owner["id"], "01")
    with conn.cursor() as cur:
        cur.execute(
            "update videos set width = 1920, height = 1080 where id = %s", (video,)
        )

    track = track_as(conn, owner["id"], str(video), 0, 10)

    assert (track.width, track.height) == (1920, 1080)
    assert track.fps == pytest.approx(50.0)
    assert track.source_ref == "01"


def test_returns_none_for_a_video_the_caller_cannot_see(conn, owner, token_factory):
    stranger = make_user(conn)
    video = make_video(conn, owner["id"], "01")

    assert track_as(conn, stranger, str(video), 0, 10) is None


def test_another_users_detections_do_not_leak(conn, owner):
    """RLS decides, and the API does not check ownership itself.

    **The stranger asks for the owner's video**, which is the only version of
    this test that can fail. An earlier draft pointed the stranger at their own
    video, where the `where j.video_id = %s` filter alone returns nothing, so it
    would have passed with row level security switched off entirely.
    """
    stranger = make_user(conn)
    owner_video = make_video(conn, owner["id"], "01")
    owner_job = make_detect_job(conn, owner_video, "2026-08-14T10:00:00Z")
    add_detections(conn, owner_job, [(1, 10.0, 10.0)])

    # The owner sees it, so the fixture is real and the next assertion is about
    # the policy rather than about an empty table.
    assert track_as(conn, owner["id"], str(owner_video), 0, 10).points != []

    assert track_as(conn, stranger, str(owner_video), 0, 10) is None


# --------------------------------------------------------------------------
# Through the HTTP surface, which is how the product reaches it.
# --------------------------------------------------------------------------


def test_route_returns_the_window(api, conn, owner):
    video = make_video(conn, owner["id"], "01")
    job = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, job, [(10, 100.0, 200.0)])

    response = api.get(
        f"/videos/{video}/ball-track",
        params={"from_frame": 0, "to_frame": 100},
        headers=owner["auth"],
    )

    assert response.status_code == 200
    body = response.json()
    assert body["points"] == [{"frame_idx": 10, "x_px": 100.0, "y_px": 200.0}]
    assert body["n_frames_with_a_point"] == 1
    assert body["source_ref"] == "01"


def test_route_refuses_a_window_wider_than_the_maximum(api, conn, owner):
    video = make_video(conn, owner["id"], "01")

    response = api.get(
        f"/videos/{video}/ball-track",
        params={"from_frame": 0, "to_frame": MAX_SPAN_FRAMES + 1},
        headers=owner["auth"],
    )

    assert response.status_code == 422


def test_route_404s_for_an_unknown_video(api, owner):
    response = api.get(
        f"/videos/{uuid.uuid4()}/ball-track",
        params={"to_frame": 10},
        headers=owner["auth"],
    )

    assert response.status_code == 404


def test_route_requires_a_token(api, conn, owner):
    video = make_video(conn, owner["id"], "01")

    response = api.get(f"/videos/{video}/ball-track", params={"to_frame": 10})

    assert response.status_code == 401


def test_route_returns_no_rate(api, conn, owner):
    """Hard rule 1 at the payload level.

    The counts are here and the division is not. `n_frames_with_a_point` over
    `n_frames_requested` would read as `ball_detection_rate`, which asks a
    different question, needs 500 labels and has none.
    """
    video = make_video(conn, owner["id"], "01")
    job = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, job, [(1, 1.0, 1.0)])

    body = api.get(
        f"/videos/{video}/ball-track",
        params={"from_frame": 0, "to_frame": 10},
        headers=owner["auth"],
    ).json()

    assert not any(
        key.endswith(("_rate", "_pct", "_percent", "_ratio")) for key in body
    )
    assert "ball_detection_rate" not in body


def add_calibration(conn, job_id, frame_idx, homography):
    import json

    with conn.cursor() as cur:
        cur.execute(
            "insert into calibrations (job_id, frame_idx, keypoints, homography) "
            "values (%s, %s, %s, %s)",
            (job_id, frame_idx, json.dumps([]), json.dumps(homography)),
        )


def test_track_carries_the_newest_calibrations_homography(api, conn, owner):
    """The table plane trace projects the 2D track through the pipeline's own
    calibration, so the window travels with the newest job's homography. Two
    calibrations exist and the newer job's matrix wins, the same rule the
    points obey."""
    video = make_video(conn, owner["id"], "01")
    old_job = make_detect_job(conn, video, "2026-08-13T10:00:00Z")
    new_job = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, new_job, [(1, 1.0, 1.0)])
    add_calibration(conn, old_job, 0, [[1, 0, 0], [0, 1, 0], [0, 0, 1]])
    newer = [[2, 0, 0], [0, 2, 0], [0, 0, 1]]
    add_calibration(conn, new_job, 0, newer)

    body = api.get(
        f"/videos/{video}/ball-track",
        params={"from_frame": 0, "to_frame": 10},
        headers=owner["auth"],
    ).json()

    assert body["homography"] == newer


def test_track_homography_is_null_without_a_calibration(api, conn, owner):
    """Source 301 has no table keypoints, so its videos have no calibration
    and the field must be null rather than invented or omitted."""
    video = make_video(conn, owner["id"], "301")
    job = make_detect_job(conn, video, "2026-08-14T10:00:00Z")
    add_detections(conn, job, [(1, 1.0, 1.0)])

    body = api.get(
        f"/videos/{video}/ball-track",
        params={"from_frame": 0, "to_frame": 10},
        headers=owner["auth"],
    ).json()

    assert body["homography"] is None
