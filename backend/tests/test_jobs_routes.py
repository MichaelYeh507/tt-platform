"""The queue surface, and the players there are none of.

The rule this file guards: **a cost figure never ships as a total alone.**
Migration 0003's argument is that `compute_s` is a running sum, so a uniformly
slow run and a fast run containing one 94 second stall produce the same number
and mean opposite things. The percentiles and the count travel with it or the
surface cannot tell those apart.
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
def video(conn, owner):
    return make_video(conn, owner["id"], f"s{uuid.uuid4().hex[:5]}")


def add_job(conn, video_id, kind="detect", status="succeeded", **extra):
    columns = {
        "wall_clock_s": 100.0, "compute_s": 80.0, "compute_n": 300,
        "compute_p50_ms": 265.0, "compute_p95_ms": 280.0,
        "compute_max_ms": 300.0, "peak_mem_mb": 1400.0,
        "peak_mem_source": "cuda_allocated",
        "hardware": "RTX 4060 Laptop GPU, Windows 11",
        "db_region": "us-east-1", "error": None,
    }
    columns.update(extra)
    names = ", ".join(columns)
    marks = ", ".join(["%s"] * len(columns))
    with conn.cursor() as cur:
        cur.execute(
            f"insert into jobs (video_id, kind, status, {names}) "
            f"values (%s, %s, %s, {marks}) returning id",
            (video_id, kind, status, *columns.values()),
        )
        return cur.fetchone()[0]


def test_a_cost_figure_never_ships_without_its_distribution(
    api, owner, conn, video
):
    """A total alone cannot tell a uniform slowdown from a single stall."""
    add_job(conn, video)

    body = api.get("/jobs", headers=owner["auth"]).json()
    job = body["jobs"][0]

    for field in (
        "compute_n", "compute_p50_ms", "compute_p95_ms", "compute_max_ms",
    ):
        assert field in job, f"{field} must travel with compute_s"
    assert job["compute_n"] == 300


def test_a_duration_carries_the_hardware_and_region_it_was_measured_on(
    api, owner, conn, video
):
    """`wall_clock_s` includes database round trips, 76.6 ms against 15.2.

    Without these the duration is partly a measurement of geography and is not
    comparable to anything.
    """
    add_job(conn, video)

    job = api.get("/jobs", headers=owner["auth"]).json()["jobs"][0]
    assert job["hardware"]
    assert job["db_region"] == "us-east-1"


def test_peak_memory_says_which_quantity_it_is(api, owner, conn, video):
    """GPU allocation and host RSS are different things.

    A column holding whichever was available is not a measurement.
    """
    add_job(conn, video)
    job = api.get("/jobs", headers=owner["auth"]).json()["jobs"][0]
    assert job["peak_mem_source"] in ("cuda_allocated", "host_rss")


def test_a_handler_that_reported_no_timing_leaves_it_null_not_zero(
    api, owner, conn, video
):
    """Zero would read as instantaneous inference rather than as absent."""
    add_job(
        conn, video, kind="bounce", compute_n=None, compute_p50_ms=None,
        compute_p95_ms=None, compute_max_ms=None,
    )

    body = api.get("/jobs", headers=owner["auth"]).json()
    job = next(j for j in body["jobs"] if j["kind"] == "bounce")
    assert job["compute_p50_ms"] is None

    summary = next(k for k in body["by_kind"] if k["kind"] == "bounce")
    assert summary["median_p50_ms"] is None


def test_totals_are_over_the_whole_table_not_the_returned_page(
    api, owner, conn, video
):
    """Otherwise a filter would change a total a reader is shown."""
    add_job(conn, video, status="succeeded")
    add_job(conn, video, status="failed", error="boom")
    add_job(conn, video, status="failed", error="boom again")

    filtered = api.get("/jobs?status=failed", headers=owner["auth"]).json()

    assert len(filtered["jobs"]) == 2, "the list is filtered"
    assert filtered["n_total"] == 3, "but the totals are not"
    assert filtered["n_failed"] == 2


def test_a_failure_carries_its_error_text(api, owner, conn, video):
    add_job(conn, video, status="failed", error="CUDA out of memory")
    job = api.get("/jobs?status=failed", headers=owner["auth"]).json()["jobs"][0]
    assert job["error"] == "CUDA out of memory"


def test_no_rate_appears_anywhere_on_the_queue_payload(api, owner, conn, video):
    """Succeeded over total is a reliability claim and has no gate seeded."""
    add_job(conn, video, status="succeeded")
    add_job(conn, video, status="failed", error="boom")

    body = api.get("/jobs", headers=owner["auth"]).json()
    text = str(body)
    for banned in ("success_rate", "failure_rate", "point_est", "ci_low"):
        assert banned not in text


def test_another_users_jobs_are_not_visible(api, conn, token_factory):
    mine = make_user(conn)
    theirs = make_user(conn)
    their_video = make_video(conn, theirs, f"s{uuid.uuid4().hex[:5]}")
    add_job(conn, their_video)

    auth = {"Authorization": f"Bearer {token_factory(mine)}"}
    body = api.get("/jobs", headers=auth).json()
    assert body["jobs"] == []


def test_players_is_empty_and_that_is_the_answer(api, owner):
    """TTHQ publishes video ids and not fixtures, so nobody can be named.

    An empty list rather than a placeholder row. Naming a player this project
    cannot identify is the same failure as reporting a rate it cannot support.
    """
    assert api.get("/players", headers=owner["auth"]).json() == []


def test_both_surfaces_require_a_caller(api):
    assert api.get("/jobs").status_code == 401
    assert api.get("/players").status_code == 401
