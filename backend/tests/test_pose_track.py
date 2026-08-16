"""The per frame poses that draw the skeleton overlay.

**The case this file exists for is the composite frame.** `poses` carries one
row per person per frame, and overlapping pose jobs differ in how many people
they found. A naive `distinct on (frame_idx, person_idx)` mixes runs: where
the newest job found one person and an older job found two, the older job's
second person survives beside the newer job's first, and the overlay draws a
frame no run ever produced. `test_a_frame_never_mixes_people_from_two_jobs`
is the execution of exactly that arrangement.

Everything else mirrors `test_ball_track.py`: a gap stays a gap, the payload
carries no key that reads as a rate, and RLS decides visibility.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from src.api.services.pose_track import SKELETON_EDGES, pose_track
from src.engines.pose import N_KEYPOINTS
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


def make_pose_job(conn, video_id, started_at):
    with conn.cursor() as cur:
        cur.execute(
            "insert into jobs (video_id, kind, status, started_at) "
            "values (%s, 'pose', 'succeeded', %s) returning id",
            (video_id, started_at),
        )
        return cur.fetchone()[0]


def add_poses(conn, job_id, rows):
    """`rows` is (frame_idx, person_idx, score, base); joint j lands at
    (base + j, base + 2j) so any index slip changes an assertion."""
    with conn.cursor() as cur:
        cur.executemany(
            "insert into poses (job_id, frame_idx, person_idx, score, keypoints) "
            "values (%s, %s, %s, %s, %s)",
            [
                (
                    job_id,
                    frame,
                    person,
                    score,
                    json.dumps(
                        [[base + j, base + 2 * j, 1.0] for j in range(N_KEYPOINTS)]
                    ),
                )
                for frame, person, score, base in rows
            ],
        )


def track_as(conn, user_id, video_id, from_frame, to_frame):
    """Through `as_user`, which opens a transaction, for the reason
    test_ball_track.py documents at length: `switch_role` on the autocommit
    fixture evaporates and the reads run as postgres, exempt from policy."""
    with as_user(conn, user_id) as cur:
        return pose_track(cur, video_id, from_frame, to_frame)


# --------------------------------------------------------------------------
# the frame grouping and the winner rule


def test_people_group_under_their_frame_in_person_order(conn):
    user = make_user(conn)
    video = make_video(conn, user, "10")
    job = make_pose_job(conn, video, "2026-08-15T10:00:00Z")
    add_poses(conn, job, [(5, 0, 0.9, 100.0), (5, 1, 0.7, 200.0), (8, 0, 0.8, 300.0)])
    conn.commit()

    track = track_as(conn, user, video, 0, 10)

    assert track.n_frames_requested == 11
    assert track.n_frames_with_a_pose == 2
    assert track.n_people == 3
    assert track.n_jobs == 1
    assert [f.frame_idx for f in track.frames] == [5, 8]
    frame5 = track.frames[0]
    assert [p.person_idx for p in frame5.people] == [0, 1]
    assert frame5.people[1].keypoints[0] == [200.0, 200.0, 1.0]
    assert len(frame5.people[0].keypoints) == N_KEYPOINTS


def test_a_frame_never_mixes_people_from_two_jobs(conn):
    """The composite frame trap. The old job found two people on frame 5, the
    new job found one. The answer is the new job's one person, not a blend."""
    user = make_user(conn)
    video = make_video(conn, user, "10")
    old = make_pose_job(conn, video, "2026-08-14T10:00:00Z")
    new = make_pose_job(conn, video, "2026-08-15T10:00:00Z")
    add_poses(conn, old, [(5, 0, 0.9, 100.0), (5, 1, 0.8, 200.0)])
    add_poses(conn, new, [(5, 0, 0.95, 300.0)])
    conn.commit()

    track = track_as(conn, user, video, 0, 10)

    [frame] = track.frames
    assert len(frame.people) == 1
    assert frame.people[0].keypoints[0] == [300.0, 300.0, 1.0]
    assert track.n_jobs == 1


def test_the_newest_job_wins_per_frame_not_per_window(conn):
    """Two jobs covering different frames both contribute; overlap resolves
    to the newer."""
    user = make_user(conn)
    video = make_video(conn, user, "10")
    old = make_pose_job(conn, video, "2026-08-14T10:00:00Z")
    new = make_pose_job(conn, video, "2026-08-15T10:00:00Z")
    add_poses(conn, old, [(3, 0, 0.9, 100.0), (5, 0, 0.9, 110.0)])
    add_poses(conn, new, [(5, 0, 0.95, 300.0)])
    conn.commit()

    track = track_as(conn, user, video, 0, 10)

    assert [f.frame_idx for f in track.frames] == [3, 5]
    assert track.frames[0].people[0].keypoints[0] == [100.0, 100.0, 1.0]
    assert track.frames[1].people[0].keypoints[0] == [300.0, 300.0, 1.0]
    assert track.n_jobs == 2


def test_a_gap_stays_a_gap(conn):
    """Frames 6 and 7 have no pose and are absent, not interpolated. Deleting
    this assertion is the moment somebody adds interpolation; the module
    docstring says why not."""
    user = make_user(conn)
    video = make_video(conn, user, "10")
    job = make_pose_job(conn, video, "2026-08-15T10:00:00Z")
    add_poses(conn, job, [(5, 0, 0.9, 100.0), (8, 0, 0.9, 200.0)])
    conn.commit()

    track = track_as(conn, user, video, 5, 8)
    assert [f.frame_idx for f in track.frames] == [5, 8]


def test_an_invisible_video_returns_none(conn):
    owner_id = make_user(conn)
    stranger = make_user(conn)
    video = make_video(conn, owner_id, "10")
    job = make_pose_job(conn, video, "2026-08-15T10:00:00Z")
    add_poses(conn, job, [(5, 0, 0.9, 100.0)])
    conn.commit()

    assert track_as(conn, stranger, video, 0, 10) is None


# --------------------------------------------------------------------------
# the route


def test_route_returns_no_rate_and_untransformed_scores(api, conn, owner):
    """No key may end in a rate suffix, and a negative heatmap score must
    survive to the payload: a serializer that clamps it into [0, 1] has
    manufactured a confidence."""
    video = make_video(conn, owner["id"], "10")
    job = make_pose_job(conn, video, "2026-08-15T10:00:00Z")
    with conn.cursor() as cur:
        cur.execute(
            "insert into poses (job_id, frame_idx, person_idx, score, keypoints) "
            "values (%s, 5, 0, 0.9, %s)",
            (job, json.dumps([[10.0, 20.0, -3.5]] * N_KEYPOINTS)),
        )
    conn.commit()

    response = api.get(
        f"/videos/{video}/pose-track",
        params={"from_frame": 0, "to_frame": 10},
        headers=owner["auth"],
    )
    assert response.status_code == 200
    body = response.json()
    assert not any(
        key.endswith(("_rate", "_pct", "_percent", "_ratio")) for key in body
    )
    assert body["n_frames_with_a_pose"] == 1
    assert body["n_people"] == 1
    assert body["frames"][0]["people"][0]["keypoints"][0] == [10.0, 20.0, -3.5]


def test_route_refuses_an_oversized_window(api, conn, owner):
    video = make_video(conn, owner["id"], "10")
    conn.commit()
    response = api.get(
        f"/videos/{video}/pose-track",
        params={"from_frame": 0, "to_frame": 7000},
        headers=owner["auth"],
    )
    assert response.status_code == 422


def test_skeleton_edges_index_into_coco(conn):
    """Every edge endpoint is a valid COCO index; an off by one here draws a
    bone to nowhere on every frame."""
    for a, b in SKELETON_EDGES:
        assert 0 <= a < N_KEYPOINTS
        assert 0 <= b < N_KEYPOINTS
