"""The queue, against a real database.

`FOR UPDATE SKIP LOCKED` and lease expiry cannot be tested without one. The
whole point of SKIP LOCKED is what happens when two transactions reach the same
row at the same time, and that is a property of Postgres rather than of the SQL
text.

Skips entirely without TEST_DATABASE_URL. See conftest.py.
"""

from __future__ import annotations

import pytest
from psycopg import errors

from tests.conftest import make_user, make_video, requires_db, scratch_database_url

pytestmark = requires_db


@pytest.fixture
def video(conn):
    return make_video(conn, make_user(conn), "01")


def enqueue(conn, video_id, kind="detect", **fields):
    columns = ["video_id", "kind"] + list(fields)
    values = [video_id, kind] + list(fields.values())
    placeholders = ", ".join(["%s"] * len(values))
    with conn.cursor() as cur:
        cur.execute(
            f"insert into jobs ({', '.join(columns)}) values ({placeholders}) returning id",
            values,
        )
        return cur.fetchone()[0]


# ------------------------------------------------------------ claiming

def test_claiming_an_empty_queue_returns_nothing(conn):
    with conn.cursor() as cur:
        cur.execute("select id from claim_job('w1')")
        assert cur.fetchone()[0] is None


def test_a_claim_moves_the_job_to_running_and_records_the_worker(conn, video):
    job = enqueue(conn, video)
    with conn.cursor() as cur:
        cur.execute("select id from claim_job('w1')")
        assert cur.fetchone()[0] == job
        cur.execute(
            "select status, claimed_by, attempts, heartbeat_at is not null "
            "from jobs where id = %s",
            (job,),
        )
        status, worker, attempts, beating = cur.fetchone()
    assert (status, worker, attempts, beating) == ("running", "w1", 1, True)


def test_jobs_are_claimed_oldest_first(conn, video):
    first = enqueue(conn, video)
    second = enqueue(conn, video)
    with conn.cursor() as cur:
        cur.execute("select id from claim_job('w1')")
        assert cur.fetchone()[0] == first
        cur.execute("select id from claim_job('w1')")
        assert cur.fetchone()[0] == second


def test_a_worker_can_restrict_itself_to_certain_kinds(conn, video):
    enqueue(conn, video, kind="detect")
    rally = enqueue(conn, video, kind="rally")
    with conn.cursor() as cur:
        cur.execute("select id from claim_job('w1', array['rally'])")
        assert cur.fetchone()[0] == rally


def test_two_workers_never_claim_the_same_job(conn, video):
    """The reason SKIP LOCKED is here at all.

    Two real connections, both inside an open transaction, both reaching for a
    single queued job. One takes it; the other must skip past rather than block
    on the lock and then claim the same row.
    """
    import psycopg

    job = enqueue(conn, video)
    url = scratch_database_url()

    with psycopg.connect(url) as a, psycopg.connect(url) as b:
        with a.cursor() as cur_a, b.cursor() as cur_b:
            cur_a.execute("select id from claim_job('worker-a')")
            first = cur_a.fetchone()[0]

            # a has not committed, so its lock is still held.
            cur_b.execute("select id from claim_job('worker-b')")
            second = cur_b.fetchone()[0]

            assert first == job
            assert second is None, "second worker claimed a job already held"
            a.commit()
            b.commit()


def test_a_second_worker_takes_the_next_job_rather_than_waiting(conn, video):
    """SKIP LOCKED means a contended row costs nothing: the second worker walks
    past it to the next one instead of blocking."""
    import psycopg

    first = enqueue(conn, video)
    second = enqueue(conn, video)
    url = scratch_database_url()

    with psycopg.connect(url) as a, psycopg.connect(url) as b:
        with a.cursor() as cur_a, b.cursor() as cur_b:
            cur_a.execute("select id from claim_job('worker-a')")
            cur_b.execute("select id from claim_job('worker-b')")
            assert cur_a.fetchone()[0] == first
            assert cur_b.fetchone()[0] == second
            a.commit()
            b.commit()


# ------------------------------------------------------------ transitions

def test_the_database_refuses_an_illegal_transition(conn, video):
    job = enqueue(conn, video)
    with conn.cursor() as cur:
        with pytest.raises(errors.RaiseException, match="illegal job transition"):
            cur.execute("update jobs set status = 'succeeded' where id = %s", (job,))


def test_a_succeeded_job_cannot_be_reopened(conn, video):
    job = enqueue(conn, video)
    with conn.cursor() as cur:
        cur.execute("select claim_job('w1')")
        cur.execute("update jobs set status = 'succeeded' where id = %s", (job,))
        with pytest.raises(errors.RaiseException):
            cur.execute("update jobs set status = 'queued' where id = %s", (job,))


def test_a_failed_job_can_be_requeued(conn, video):
    job = enqueue(conn, video)
    with conn.cursor() as cur:
        cur.execute("select claim_job('w1')")
        cur.execute("update jobs set status = 'failed' where id = %s", (job,))
        cur.execute("update jobs set status = 'queued' where id = %s", (job,))
        cur.execute("select status from jobs where id = %s", (job,))
        assert cur.fetchone()[0] == "queued"


# ------------------------------------------------------------ crashed workers

def test_a_crashed_workers_claim_is_released(conn, video):
    """The crash is simulated by the only thing a crash actually does: the
    heartbeat stops. No cleanup code runs, because a killed process runs none.
    """
    job = enqueue(conn, video, lease_s=1)
    with conn.cursor() as cur:
        cur.execute("select claim_job('doomed-worker')")
        cur.execute(
            "update jobs set heartbeat_at = now() - interval '10 seconds' where id = %s",
            (job,),
        )
        cur.execute("select requeue_expired_jobs()")
        cur.execute("select status, claimed_by from jobs where id = %s", (job,))
        assert cur.fetchone() == ("queued", None)


def test_a_released_job_can_be_claimed_by_another_worker(conn, video):
    job = enqueue(conn, video, lease_s=1)
    with conn.cursor() as cur:
        cur.execute("select claim_job('doomed-worker')")
        cur.execute(
            "update jobs set heartbeat_at = now() - interval '10 seconds' where id = %s",
            (job,),
        )
        cur.execute("select requeue_expired_jobs()")
        cur.execute("select id from claim_job('healthy-worker')")
        assert cur.fetchone()[0] == job
        cur.execute("select claimed_by, attempts from jobs where id = %s", (job,))
        assert cur.fetchone() == ("healthy-worker", 2)


def test_a_live_worker_keeps_its_claim(conn, video):
    """The failure this must not have: reaping a job that is still running."""
    job = enqueue(conn, video, lease_s=120)
    with conn.cursor() as cur:
        cur.execute("select claim_job('w1')")
        cur.execute("select requeue_expired_jobs()")
        cur.execute("select status, claimed_by from jobs where id = %s", (job,))
        assert cur.fetchone() == ("running", "w1")


def test_a_job_that_keeps_crashing_its_worker_eventually_fails(conn, video):
    """Without the attempt ceiling this is an infinite loop that looks like a
    busy queue."""
    job = enqueue(conn, video, lease_s=1, max_attempts=2)
    with conn.cursor() as cur:
        for _ in range(2):
            cur.execute("select claim_job('doomed')")
            cur.execute(
                "update jobs set heartbeat_at = now() - interval '10 seconds' "
                "where id = %s",
                (job,),
            )
            cur.execute("select requeue_expired_jobs()")
        cur.execute("select status, error, attempts from jobs where id = %s", (job,))
        status, error, attempts = cur.fetchone()
    assert status == "failed"
    assert attempts == 2
    assert "lease expired" in error


# ------------------------------------------------------------ what a run records

def test_a_finished_job_records_its_cost(conn, video):
    """Deployment cost is one of the three numbers in spec section 11, and a
    number that only exists for successful runs is a biased number."""
    job = enqueue(conn, video, model_name="segformerpp_b0", model_version="hub-main")
    with conn.cursor() as cur:
        cur.execute("select claim_job('w1')")
        cur.execute(
            """
            update jobs
               set status = 'succeeded', finished_at = now(), wall_clock_s = 350.1,
                   peak_mem_mb = 1402, peak_mem_source = 'cuda_allocated',
                   hardware = 'RTX 4060 Laptop GPU, 8188 MiB'
             where id = %s
            """,
            (job,),
        )
        cur.execute(
            "select wall_clock_s, peak_mem_mb, peak_mem_source, hardware, "
            "model_name, model_version from jobs where id = %s",
            (job,),
        )
        row = cur.fetchone()
    assert float(row[0]) == 350.1
    assert float(row[1]) == 1402
    assert row[2] == "cuda_allocated"
    assert row[3] and row[4] == "segformerpp_b0" and row[5] == "hub-main"


def test_peak_memory_must_say_which_quantity_it_is(conn, video):
    """Peak GPU allocation and peak host RSS are different numbers. A column
    holding whichever was available is not a measurement."""
    job = enqueue(conn, video)
    with conn.cursor() as cur:
        with pytest.raises(errors.CheckViolation):
            cur.execute(
                "update jobs set peak_mem_source = 'whatever' where id = %s", (job,)
            )
