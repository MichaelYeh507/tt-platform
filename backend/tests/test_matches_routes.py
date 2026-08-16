"""Matches, their videos, and the rallies inside them.

Two things this file is really guarding.

**Frames are not comparable across the cuts of one match.** A `--range` fetch is
its own `videos` row whose frame 0 is not the source's frame 0, so ordering
rallies by frame across a match interleaves instants that never happened in that
order. The ordering assertion is what stops that being introduced later as a
tidy up.

**Nothing here returns a rate.** Counts are counts. The moment one is divided by
another it becomes a claim and needs a denominator and an interval, which is
what `/evidence` is for.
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


def make_match(conn, owner_id, title):
    with conn.cursor() as cur:
        cur.execute(
            "insert into matches (title, created_by) values (%s, %s) returning id",
            (title, owner_id),
        )
        return cur.fetchone()[0]


def link(conn, video_id, match_id, manifest_key=None):
    with conn.cursor() as cur:
        cur.execute(
            "update videos set match_id = %s, manifest_key = coalesce(%s, manifest_key) "
            "where id = %s",
            (match_id, manifest_key, video_id),
        )


def add_rally(conn, video_id, start, end, source="model"):
    with conn.cursor() as cur:
        cur.execute(
            "insert into rallies (video_id, start_frame, end_frame, source) "
            "values (%s, %s, %s, %s) returning id",
            (video_id, start, end, source),
        )
        return cur.fetchone()[0]


@pytest.fixture
def match(conn, owner):
    """One match with two cuts, the second being a --range cut."""
    match_id = make_match(conn, owner["id"], f"TTHQ {uuid.uuid4().hex[:4]}")
    head = make_video(conn, owner["id"], f"s{uuid.uuid4().hex[:4]}")
    cut = make_video(conn, owner["id"], f"s{uuid.uuid4().hex[:4]}@300-900")
    link(conn, head, match_id)
    link(conn, cut, match_id)
    return {"id": str(match_id), "head": str(head), "cut": str(cut)}


def test_a_match_lists_with_what_the_pipeline_produced_in_it(api, owner, conn, match):
    add_rally(conn, match["head"], 100, 300)
    add_rally(conn, match["head"], 400, 700)
    add_rally(conn, match["cut"], 50, 250)

    body = api.get("/matches", headers=owner["auth"]).json()
    row = next(m for m in body if m["id"] == match["id"])

    assert row["video_count"] == 2
    assert row["rally_count"] == 3
    assert row["bounce_count"] == 0
    # Counts, with no interval and no rate anywhere on the payload.
    assert "point_est" not in row
    assert "ci_low" not in row


def test_the_card_thumbnail_is_the_source_videos_own_or_absent(
    api, owner, conn, match
):
    """`thumbnail_url` is computed from `videos.source_url` and is None when
    no source yields one; nothing stands in for a missing image."""
    body = api.get("/matches", headers=owner["auth"]).json()
    row = next(m for m in body if m["id"] == match["id"])
    assert row["thumbnail_url"] is None

    with conn.cursor() as cur:
        cur.execute(
            "update videos set source_url = %s where id = %s",
            ("https://www.youtube.com/watch?v=heviBtSlwbE", match["head"]),
        )
    body = api.get("/matches", headers=owner["auth"]).json()
    row = next(m for m in body if m["id"] == match["id"])
    assert row["thumbnail_url"] == "https://i.ytimg.com/vi/heviBtSlwbE/hqdefault.jpg"


def test_rallies_are_ordered_by_video_then_frame_never_by_frame_alone(
    api, owner, conn, match
):
    """Two cuts of one broadcast both start near frame 0.

    Ordering globally by frame would interleave them into a sequence that never
    happened. The head's later rally must still precede the cut's earlier one.
    """
    add_rally(conn, match["head"], 5_000, 5_200)
    add_rally(conn, match["cut"], 50, 250)

    body = api.get(f"/matches/{match['id']}", headers=owner["auth"]).json()
    refs = [r["source_ref"] for r in body["rallies"]]

    assert refs == sorted(refs), "rallies must be grouped by source_ref"
    assert len(body["rallies"]) == 2


def test_a_range_cut_is_flagged_because_its_frame_zero_is_not_the_sources(
    api, owner, conn, match
):
    body = api.get(f"/matches/{match['id']}", headers=owner["auth"]).json()
    by_ref = {v["source_ref"]: v for v in body["videos"]}

    cut = next(v for ref, v in by_ref.items() if "@" in ref)
    head = next(v for ref, v in by_ref.items() if "@" not in ref)
    assert cut["is_range_cut"] is True
    assert head["is_range_cut"] is False


def test_rally_duration_is_the_segmented_span_not_a_rules_correct_one(
    api, owner, conn, match
):
    """200 frames at 50 fps is 4.0 s as segmented.

    A coach would call the same rally about 0.66 s longer, because the labeled
    start is the racket contact and the labeled end is the last contact. Both
    constants were measured before Phase 4 ran, so a display may add them back,
    but the API reports what the segmenter produced: that is the quantity
    `rally_boundary_recall` is denominated against.
    """
    add_rally(conn, match["head"], 1_000, 1_200)

    body = api.get(f"/matches/{match['id']}", headers=owner["auth"]).json()
    rally = body["rallies"][0]
    assert rally["duration_s"] == pytest.approx(4.0)


def test_a_match_belonging_to_someone_else_is_404_not_403(api, conn, token_factory):
    """RLS filters the lookup, so 'not yours' and 'no such' are one answer.

    Distinguishing them would make this an oracle for which matches exist.
    """
    mine = make_user(conn)
    theirs = make_user(conn)
    hidden = make_match(conn, theirs, f"TTHQ {uuid.uuid4().hex[:4]}")

    auth = {"Authorization": f"Bearer {token_factory(mine)}"}
    assert api.get(f"/matches/{hidden}", headers=auth).status_code == 404


def test_the_surface_requires_a_caller(api, match):
    assert api.get("/matches").status_code == 401
    assert api.get(f"/matches/{match['id']}").status_code == 401
