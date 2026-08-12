"""Deployment cost recorded as a distribution rather than a sum.

Spec section 11 asks for "median and range, never one number". `compute_s` is a
running total and answers neither: 299 triplets at 265 ms and 298 at 265 ms plus
one at 94 seconds produce the same figure. That is not a hypothetical, it is how
the 2.2x throughput gap of 2026-08-11 was manufactured, and establishing that the
code was never the cause took a 3000 frame profiling run.

The statistics half of this file needs no database. The row half does.
"""

from __future__ import annotations

import pytest

from src.worker.handlers import compute_stats


# ------------------------------------------------------- the statistics

def test_no_calls_reports_nothing_rather_than_zero():
    """A job that ran no inference has no median.

    Zero would be indistinguishable from an instantaneous call, and the whole
    point of these columns is that an absent measurement stays absent.
    """
    stats = compute_stats([])
    assert set(stats.values()) == {None}


def test_one_call_makes_every_statistic_that_call():
    stats = compute_stats([0.25])
    assert stats["compute_n"] == 1
    assert stats["compute_p50_ms"] == 250.0
    assert stats["compute_p95_ms"] == 250.0
    assert stats["compute_max_ms"] == 250.0
    assert stats["compute_s"] == 0.25


def test_percentiles_are_nearest_rank_on_hand_computed_values():
    """Ten known samples, so each statistic can be read off by eye."""
    calls = [0.010 * i for i in range(1, 11)]  # 10 ms to 100 ms
    stats = compute_stats(calls)
    assert stats["compute_n"] == 10
    # nearest rank: ceil(0.50 * 10) = 5th smallest = 50 ms
    assert stats["compute_p50_ms"] == 50.0
    # ceil(0.95 * 10) = 10th smallest = 100 ms
    assert stats["compute_p95_ms"] == 100.0
    assert stats["compute_max_ms"] == 100.0
    assert stats["compute_s"] == pytest.approx(0.55)


def test_input_order_does_not_change_the_statistics():
    ascending = compute_stats([0.1, 0.2, 0.3, 0.4])
    shuffled = compute_stats([0.3, 0.1, 0.4, 0.2])
    assert ascending == shuffled


def test_the_stall_that_started_this_is_visible_in_max_and_not_in_p95():
    """The reason `compute_max_ms` exists alongside the percentiles.

    One stalled triplet in 299 is the 99.7th percentile. A p50/p95 pair
    describes the body of the distribution and is blind to exactly the event
    that corrupts the mean, which is why section 11 asks for the range too.

    Numbers are the real ones: the 2026-08-12 replay ran at 0.267 s per triplet
    over 299 triplets, and the 2026-08-11 job recorded 173.481 s of compute_s
    over the same work. The difference is one stall.
    """
    steady = [0.267] * 298
    stalled = steady + [93.8]

    clean = compute_stats(steady)
    dirty = compute_stats(stalled)

    # The median is untouched, which is the point: throughput did not change.
    assert dirty["compute_p50_ms"] == pytest.approx(clean["compute_p50_ms"])
    # p95 does not see it either. 298 of 299 samples are steady.
    assert dirty["compute_p95_ms"] == pytest.approx(clean["compute_p95_ms"])
    # The total does see it, and reports it as if every triplet were slower.
    assert dirty["compute_s"] / 299 == pytest.approx(0.581, abs=0.01)
    # Only the max says what actually happened.
    assert dirty["compute_max_ms"] == pytest.approx(93800.0)


def test_statistics_satisfy_the_ordering_the_schema_enforces():
    """p50 <= p95 <= max, at every n, for a range of shapes.

    Migration 0003 declares these as check constraints, so a producer that
    violates them fails the insert. Asserting it here says which side is wrong
    when that happens.
    """
    shapes = [
        [0.1],
        [0.1, 0.2],
        [0.5, 0.1, 0.3],
        [0.267] * 50 + [93.8],
        list(reversed([0.001 * i for i in range(1, 200)])),
    ]
    for calls in shapes:
        stats = compute_stats(calls)
        assert stats["compute_p50_ms"] <= stats["compute_p95_ms"] <= stats["compute_max_ms"], calls
        assert stats["compute_n"] == len(calls)


# ------------------------------------------------------------- the row

from psycopg import errors  # noqa: E402

from src.worker import runner  # noqa: E402
from src.worker.state import SUCCEEDED  # noqa: E402
from tests.conftest import make_user, make_video, requires_db  # noqa: E402


@pytest.fixture
def db_video(conn):
    return make_video(conn, make_user(conn), "01")


def _running_job(conn, video_id):
    with conn.cursor() as cur:
        cur.execute(
            "insert into jobs (video_id, kind, status, claimed_by, claimed_at, "
            "heartbeat_at, attempts) values (%s, 'detect', 'running', 'w1', "
            "now(), now(), 1) returning id",
            (video_id,),
        )
        return cur.fetchone()[0]


@requires_db
def test_finish_writes_the_distribution_to_the_row(conn, db_video):
    job = _running_job(conn, db_video)
    stats = compute_stats([0.267] * 298 + [93.8])

    runner.finish(conn, job, SUCCEEDED, wall_clock_s=200.0,
                  compute_s=stats["compute_s"], compute=stats)

    with conn.cursor() as cur:
        cur.execute(
            "select compute_n, compute_p50_ms, compute_p95_ms, compute_max_ms "
            "from jobs where id = %s",
            (job,),
        )
        n, p50, p95, mx = cur.fetchone()
    assert n == 299
    assert float(p50) == pytest.approx(267.0)
    assert float(p95) == pytest.approx(267.0)
    assert float(mx) == pytest.approx(93800.0)


@requires_db
def test_a_handler_reporting_no_distribution_leaves_the_columns_null(conn, db_video):
    """A total must never stand in for a distribution it does not have."""
    job = _running_job(conn, db_video)
    runner.finish(conn, job, SUCCEEDED, wall_clock_s=1.0, compute_s=0.5)

    with conn.cursor() as cur:
        cur.execute(
            "select compute_s, compute_n, compute_p50_ms, compute_p95_ms, "
            "compute_max_ms from jobs where id = %s",
            (job,),
        )
        total, n, p50, p95, mx = cur.fetchone()
    assert float(total) == pytest.approx(0.5)
    assert (n, p50, p95, mx) == (None, None, None, None)


@requires_db
def test_percentiles_without_their_count_are_refused(conn, db_video):
    """Hard rule 1's shape: a distribution ships with its denominator."""
    job = _running_job(conn, db_video)
    with pytest.raises(errors.CheckViolation):
        with conn.cursor() as cur:
            cur.execute(
                "update jobs set compute_p50_ms = 265, compute_p95_ms = 280, "
                "compute_max_ms = 300 where id = %s",
                (job,),
            )


@requires_db
def test_percentiles_out_of_order_are_refused(conn, db_video):
    """A producer bug, not a strange machine. The schema says so."""
    job = _running_job(conn, db_video)
    with pytest.raises(errors.CheckViolation):
        with conn.cursor() as cur:
            cur.execute(
                "update jobs set compute_n = 10, compute_p50_ms = 500, "
                "compute_p95_ms = 100, compute_max_ms = 600 where id = %s",
                (job,),
            )


@requires_db
def test_a_max_below_the_95th_percentile_is_refused(conn, db_video):
    job = _running_job(conn, db_video)
    with pytest.raises(errors.CheckViolation):
        with conn.cursor() as cur:
            cur.execute(
                "update jobs set compute_n = 10, compute_p50_ms = 100, "
                "compute_p95_ms = 500, compute_max_ms = 200 where id = %s",
                (job,),
            )
