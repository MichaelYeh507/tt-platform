"""The worker survives the pooler closing a connection under it.

Opened after 2026-08-12, when a `detect` job ran long, both connections the
worker process held were closed while idle, and the job was left `running` with
no status, no error and no timings. That row is indistinguishable from a worker
still working, which is the single state the heartbeat and the lease exist to
rule out, so the failure defeated its own recovery mechanism.

Three behaviours are asserted here, and each is a different half of the problem.

  * `finish()` records the outcome even when the connection it was handed is
    dead. Without this the worker cannot report that it failed.
  * `loop()` rebuilds its connection instead of ending the process. The deployed
    shape polls forever, so surviving one socket is the requirement.
  * `detect` writes on a connection opened after inference rather than one held
    across it. This is the root cause rather than a mitigation: the heartbeat's
    connection queried every 5 seconds and survived the same two hour window
    that killed both idle ones. Idle is what gets reaped.

A closed connection is a faithful stand-in for a reaped one. psycopg raises the
same `OperationalError` from a socket the server closed as from one closed
locally, and the code under test cannot distinguish them; what it branches on is
the exception, which is what these tests produce.
"""

from __future__ import annotations

import psycopg
import pytest

from src.db import open_connection
from src.worker import runner
from src.worker.state import FAILED, SUCCEEDED
from tests.conftest import make_user, make_video, requires_db

pytestmark = requires_db


@pytest.fixture(autouse=True)
def worker_uses_the_scratch_database(monkeypatch, db_url):
    """Point the code under test at the same database the fixtures use.

    `runner` and `handlers` build their own connections from `DATABASE_URL`,
    which is the main project. The fixtures use `TEST_DATABASE_URL`. Without
    this the retry under test would open main, update zero rows because the job
    id does not exist there, raise nothing, and the assertion would fail for a
    reason unrelated to the behaviour being tested. Worse, a test about
    reconnection would be quietly writing to the project holding every
    measurement.
    """
    monkeypatch.setenv("DATABASE_URL", db_url)


@pytest.fixture
def video(conn):
    return make_video(conn, make_user(conn), "01")


def enqueue(conn, video_id, kind="detect"):
    with conn.cursor() as cur:
        cur.execute(
            "insert into jobs (video_id, kind) values (%s, %s) returning id",
            (video_id, kind),
        )
        return cur.fetchone()[0]


def claim_directly(conn, job_id, worker="w1"):
    """Move a job to running without going through `run_one`."""
    with conn.cursor() as cur:
        cur.execute(
            "update jobs set status = 'running', claimed_by = %s, "
            "claimed_at = now(), heartbeat_at = now(), attempts = 1 "
            "where id = %s",
            (worker, job_id),
        )
    conn.commit()


# ---------------------------------------------------------------- finish()

def test_finish_records_the_outcome_on_a_dead_connection(conn, video, monkeypatch):
    """The case that lost a job: the connection dies during the handler."""
    job = enqueue(conn, video)
    claim_directly(conn, job)

    dead = open_connection()
    dead.close()

    runner.finish(dead, job, SUCCEEDED, wall_clock_s=1.5, compute_s=1.0)

    with conn.cursor() as cur:
        cur.execute(
            "select status, wall_clock_s, compute_s, claimed_by "
            "from jobs where id = %s",
            (job,),
        )
        status, wall, compute, claimed_by = cur.fetchone()
    assert status == SUCCEEDED
    assert float(wall) == pytest.approx(1.5)
    assert float(compute) == pytest.approx(1.0)
    # The claim is released, so a requeue pass cannot pick up a finished job.
    assert claimed_by is None


def test_finish_records_a_failure_and_its_error_on_a_dead_connection(conn, video):
    """A worker that cannot report its own failure is worse than one that dies.

    This is the specific shape observed: the handler raised, and the `finish`
    call meant to record that raised too, on the same socket.
    """
    job = enqueue(conn, video)
    claim_directly(conn, job)

    dead = open_connection()
    dead.close()

    runner.finish(dead, job, FAILED, wall_clock_s=2.0, error="handler exploded")

    with conn.cursor() as cur:
        cur.execute("select status, error from jobs where id = %s", (job,))
        status, error = cur.fetchone()
    assert status == FAILED
    assert error == "handler exploded"


def test_finish_still_raises_when_the_database_is_genuinely_gone(conn, video, monkeypatch):
    """One retry, not a retry loop.

    If the database is unreachable the lease is the recovery path and this
    process should stop rather than spin. The test proves the retry is bounded
    by making the fresh connection fail too.
    """
    job = enqueue(conn, video)
    claim_directly(conn, job)

    dead = open_connection()
    dead.close()

    def refuse(*args, **kwargs):
        raise psycopg.OperationalError("database is gone")

    monkeypatch.setattr(runner, "connect", refuse)

    with pytest.raises(psycopg.OperationalError):
        runner.finish(dead, job, SUCCEEDED, wall_clock_s=1.0)

    # And the row is untouched, so the lease can still recover it.
    with conn.cursor() as cur:
        cur.execute("select status from jobs where id = %s", (job,))
        assert cur.fetchone()[0] == "running"


# ------------------------------------------------------------------ loop()

def test_loop_rebuilds_a_connection_the_pooler_closed(conn, video, monkeypatch):
    """The deployed shape polls forever, so it must outlive one socket."""
    job = enqueue(conn, video)

    ran = []

    @runner.register("resilience_probe")
    def _handler(job_row):
        ran.append(job_row["id"])
        return {}

    with conn.cursor() as cur:
        cur.execute("update jobs set kind = 'detect' where id = %s", (job,))
    conn.commit()
    runner.HANDLERS["detect"] = _handler

    calls = {"n": 0}
    real_requeue = runner.requeue_expired

    def flaky_requeue(connection):
        calls["n"] += 1
        if calls["n"] == 1:
            # Kill the connection the way the pooler does, mid loop.
            connection.close()
            raise psycopg.OperationalError("server closed the connection unexpectedly")
        return real_requeue(connection)

    monkeypatch.setattr(runner, "requeue_expired", flaky_requeue)

    try:
        done = runner.loop(max_jobs=1)
    finally:
        runner.HANDLERS.pop("detect", None)

    assert calls["n"] >= 2, "the loop gave up instead of reconnecting"
    assert done == 1
    assert ran == [job]

    with conn.cursor() as cur:
        cur.execute("select status from jobs where id = %s", (job,))
        assert cur.fetchone()[0] == SUCCEEDED


# ----------------------------------------------------------------- detect

def test_detect_holds_no_connection_across_inference():
    """The root cause, asserted against the source.

    A mitigation that reconnects after the fact still loses the write when the
    handler is the thing that dies. The handler must simply not be holding an
    idle connection while torch runs, and the shape of the loop is what
    guarantees that. Asserted structurally because reproducing a pooler timeout
    in a test would mean waiting out the pooler.
    """
    import ast
    import inspect

    from src.worker import handlers

    tree = ast.parse(inspect.getsource(handlers.detect))
    for node in ast.walk(tree):
        if not isinstance(node, ast.With):
            continue
        opens_connection = any(
            isinstance(item.context_expr, ast.Call)
            and getattr(item.context_expr.func, "id", None) == "connect"
            for item in node.items
        )
        if not opens_connection:
            continue
        has_loop = any(isinstance(inner, (ast.For, ast.While)) for inner in ast.walk(node))
        assert not has_loop, (
            "detect holds a connection across its frame loop. It sits idle for "
            "the whole of inference and the session pooler closes it."
        )
