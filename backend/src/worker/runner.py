"""The worker: claim a job, run it, record what it cost.

Queue is the `jobs` table. Claiming is `FOR UPDATE SKIP LOCKED` inside
`claim_job()` in migration 0001, so two workers on the same machine, or on two
machines, never take the same row and neither of them blocks on the other. No
Celery, no Redis, no broker to run.

Three things are recorded on every run whether it succeeds or fails, because
deployment cost is one of the three numbers in spec section 11 and a number that
only exists for successful runs is a biased number: wall clock, peak memory with
its source, and the hardware label. Model name, model version and config come
from the job row and are echoed back so the row is self describing.

A crashed worker is handled by not relying on it. Nothing here runs on the way
down. The claim carries a lease, the worker heartbeats while it works, and
`requeue_expired_jobs()` returns anything whose heartbeat has gone stale. That
function is called by every worker at the top of its loop, so a single worker
recovers its own crashed predecessor without a separate reaper process.
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import traceback
from typing import Callable, Optional
from urllib.parse import urlsplit

import psycopg
from psycopg.rows import dict_row

from src.db import connect, database_url, open_connection, require_database_url
from src.worker import state
from src.worker.resources import peak_memory, reset_peak

# The registry lives in `src.worker.registry`, not here, and that is load
# bearing rather than tidiness. Under `python -m src.worker.runner` this module
# is `__main__`, and anything doing `from src.worker.runner import register`
# imports a second copy of it under the real name, giving two `HANDLERS` dicts.
# Registrations landed in one and `run_one` read the other. See registry.py.
# Re-exported so existing callers and tests keep working.
from src.worker.registry import HANDLERS, Handler, register  # noqa: F401

# What a handler may report about the shape of its inference time, beyond the
# total. Migration 0003 says why a total is not enough: it cannot tell a job
# that ran evenly from one that stalled once, and those mean opposite things.
# A handler that reports none of these leaves the columns null rather than
# having the total stand in for a distribution.
COMPUTE_FIELDS = (
    "compute_n", "compute_p50_ms", "compute_p95_ms", "compute_max_ms",
)


def worker_identity() -> str:
    """Host and pid. Enough to find the process that holds a claim."""
    return f"{socket.gethostname()}:{os.getpid()}"


def hardware_label() -> str:
    """Stamped on every job row. Not decoration: it is what makes a latency
    claim reportable at all, per SETUP-GUIDE step 4."""
    return os.environ.get("HARDWARE_LABEL") or "unspecified"


def db_region() -> str:
    """The database's region, stamped for the same reason as the hardware label.

    `wall_clock_s` includes every round trip the handler made, so it is partly a
    measurement of distance. Read from DB_REGION when set, otherwise inferred
    from a Supabase pooler hostname, which carries the region in the form
    `aws-0-<region>.pooler.supabase.com`. Returns 'unspecified' rather than
    guessing, because a wrong region in the row is worse than an absent one.
    """
    explicit = os.environ.get("DB_REGION")
    if explicit:
        return explicit

    url = database_url()
    if not url:
        return "unspecified"
    host = (urlsplit(url).hostname or "").lower()
    if host.endswith(".pooler.supabase.com"):
        head = host.split(".")[0]                      # aws-0-us-east-1
        parts = head.split("-", 2)
        if len(parts) == 3:
            return parts[2]                            # us-east-1
    return "unspecified"


class Heartbeat:
    """Keeps a claim alive while the job runs.

    Its own connection, because the job's connection may be inside a long
    transaction and a heartbeat that cannot commit is not a heartbeat.
    """

    def __init__(self, job_id: str, interval_s: float):
        self.job_id = job_id
        self.interval_s = interval_s
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _beat(self) -> None:
        """One connection, held for the life of the job, reopened if it dies.

        Reconnecting per beat cost a full TLS and auth handshake every time:
        measured at 540 ms against us-west-2 and 362 ms against us-east-1, on an
        interval whose floor is 1 s. It worked, which is why the risk in this
        change is the opposite direction: a held connection can go stale under a
        long job where a fresh one never could. So a failed beat drops the
        connection and the next beat builds a new one, rather than retrying on a
        socket the server may already have closed.
        """
        conn = None
        try:
            while not self._stop.wait(self.interval_s):
                try:
                    if conn is None or conn.closed:
                        conn = psycopg.connect(require_database_url(), autocommit=True)
                    conn.execute(
                        "update jobs set heartbeat_at = now() "
                        "where id = %s and status = 'running'",
                        (self.job_id,),
                    )
                except Exception:
                    # A failed heartbeat must not kill the job. If the database
                    # is unreachable the lease expires and the job is requeued,
                    # which is the designed outcome. Discard the connection so a
                    # stale socket is not retried forever.
                    if conn is not None:
                        try:
                            conn.close()
                        except Exception:
                            pass
                        conn = None
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def __enter__(self) -> "Heartbeat":
        self._thread = threading.Thread(target=self._beat, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=self.interval_s + 1)


def claim(conn: psycopg.Connection, worker: str, kinds: Optional[list[str]] = None):
    """Claim one queued job, or return None."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("select * from claim_job(%s, %s)", (worker, kinds))
        row = cur.fetchone()
    conn.commit()
    # claim_job returns a jobs row; a composite with a null id means nothing was
    # available, which is the ordinary idle case rather than an error.
    if not row or row.get("id") is None:
        return None
    return row


def requeue_expired(conn: psycopg.Connection) -> list[str]:
    with conn.cursor() as cur:
        cur.execute("select * from requeue_expired_jobs()")
        ids = [r[0] for r in cur.fetchall()]
    conn.commit()
    return ids


def finish(
    conn: psycopg.Connection,
    job_id: str,
    status: str,
    wall_clock_s: float,
    error: Optional[str] = None,
    compute_s: Optional[float] = None,
    compute: Optional[dict] = None,
) -> None:
    """Close the job row out.

    `compute_s` is inference only and arrives from the handler, which is the
    only layer that can tell model time from decode and database time. It stays
    null when a handler does not report it, because a compute figure that is
    silently the wall clock is worse than none.
    """
    state.check_transition(state.RUNNING, status)
    mem_mb, mem_source = peak_memory()
    _finish_on(conn, job_id, status, wall_clock_s, error, compute_s,
               compute or {}, mem_mb, mem_source)


def _finish_on(conn, job_id, status, wall_clock_s, error, compute_s,
               compute, mem_mb, mem_source) -> None:
    """Write the outcome, retrying once on a connection built for the purpose.

    A worker that has just spent minutes in a handler may find its connection
    closed by the pooler, and the first thing it does on the way out is record
    what happened. Without the retry the recording fails on the same dead socket
    that caused the failure, and the row is left in `running` with no status, no
    error and no timings: indistinguishable from a worker still working, which
    is the one state the heartbeat and the lease exist to rule out.

    One retry, on a new connection, and no further. If the database is genuinely
    unreachable the lease expires and `requeue_expired_jobs()` returns the job,
    which is the designed recovery and does not need help from a process that is
    already failing. What this buys is the far more common case: the database is
    fine and only this socket is gone.
    """
    try:
        _finish_write(conn, job_id, status, wall_clock_s, error, compute_s,
                      compute, mem_mb, mem_source)
        return
    except (psycopg.OperationalError, psycopg.InterfaceError):
        pass

    with connect() as fresh:
        _finish_write(fresh, job_id, status, wall_clock_s, error, compute_s,
                      compute, mem_mb, mem_source)


def _finish_write(conn, job_id, status, wall_clock_s, error, compute_s,
                  compute, mem_mb, mem_source) -> None:
    conn.execute(
        """
        update jobs
           set status        = %s,
               finished_at   = now(),
               wall_clock_s  = %s,
               compute_s     = %s,
               compute_n     = %s,
               compute_p50_ms = %s,
               compute_p95_ms = %s,
               compute_max_ms = %s,
               peak_mem_mb   = %s,
               peak_mem_source = %s,
               hardware      = %s,
               db_region     = %s,
               error         = %s,
               claimed_by    = null,
               claimed_at    = null,
               heartbeat_at  = null
         where id = %s
        """,
        (
            status,
            wall_clock_s,
            compute_s,
            compute.get("compute_n"),
            compute.get("compute_p50_ms"),
            compute.get("compute_p95_ms"),
            compute.get("compute_max_ms"),
            mem_mb,
            mem_source,
            hardware_label(),
            db_region(),
            error,
            job_id,
        ),
    )
    conn.commit()


def run_one(conn: psycopg.Connection, worker: str, kinds: Optional[list[str]] = None) -> bool:
    """Claim and run a single job. Returns False when the queue was empty."""
    job = claim(conn, worker, kinds)
    if job is None:
        return False

    handler = HANDLERS.get(job["kind"])
    heartbeat_interval = max(1.0, job["lease_s"] / 3.0)

    reset_peak()
    started = time.perf_counter()
    try:
        if handler is None:
            raise RuntimeError(
                f"no handler registered for job kind {job['kind']!r}"
            )
        with Heartbeat(job["id"], heartbeat_interval):
            result = handler(job)
    except Exception:
        finish(
            conn,
            job["id"],
            state.FAILED,
            time.perf_counter() - started,
            error=traceback.format_exc(limit=20),
        )
        return True

    # Handlers report inference time under `compute_s` in their result. A
    # handler that does not report it leaves the column null rather than having
    # the wall clock stand in for it.
    reported = result if isinstance(result, dict) else {}
    finish(
        conn,
        job["id"],
        state.SUCCEEDED,
        time.perf_counter() - started,
        compute_s=reported.get("compute_s"),
        compute={k: reported.get(k) for k in COMPUTE_FIELDS},
    )
    return True


def loop(
    kinds: Optional[list[str]] = None,
    idle_sleep_s: float = 2.0,
    max_jobs: Optional[int] = None,
) -> int:
    """Run until the queue is empty and `max_jobs` is reached, or forever.

    `max_jobs` exists so a test, or a one-shot run, terminates. Without it this
    is the deployed shape: poll, claim, work, repeat.
    """
    worker = worker_identity()
    done = 0
    conn = open_connection()
    try:
        while max_jobs is None or done < max_jobs:
            try:
                for job_id in requeue_expired(conn):
                    print(f"requeued expired job {job_id}", flush=True)
                claimed = run_one(conn, worker, kinds)
            except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
                # The pooler closes an idle connection, and this loop is idle
                # by design between jobs. Rebuild and carry on rather than
                # ending the process: the deployed shape polls forever, so a
                # connection that outlives one socket is the requirement, not a
                # nicety. Anything claimed when the socket died keeps its lease
                # and is requeued by the next pass or by another worker.
                print(f"connection lost, reconnecting: {exc}", flush=True)
                _close_quietly(conn)
                conn = open_connection()
                continue

            if claimed:
                done += 1
                continue
            if max_jobs is not None:
                break
            time.sleep(idle_sleep_s)
    finally:
        _close_quietly(conn)
    return done


def _close_quietly(conn) -> None:
    try:
        conn.close()
    except Exception:
        pass


def main() -> int:
    # Importing the handler module is what runs its @register decorators. Without
    # this, `python -m src.worker.runner` starts a worker with an empty HANDLERS
    # and fails every job it claims with "no handler registered", which is the
    # documented command failing at the documented task. Imported here rather
    # than at module scope because handlers pulls in torch and cv2, and the
    # queue tests import this module without wanting either.
    from src.worker import handlers  # noqa: F401

    # A worker with no handlers fails every job it claims. It has shipped that
    # way twice, and both times the startup line said so and nobody read it, so
    # refusing to start is what the line should have done in the first place.
    if not HANDLERS:
        print(
            "no handlers registered. The worker would claim jobs and fail every "
            "one of them. See src/worker/registry.py.",
            flush=True,
        )
        return 1

    # `--check` prints the registry and exits, so a test can run the real
    # command rather than importing the module and proving nothing.
    if "--check" in sys.argv:
        print(f"handlers={sorted(HANDLERS)}", flush=True)
        return 0

    kinds_raw = os.environ.get("WORKER_KINDS")
    kinds = [k.strip() for k in kinds_raw.split(",")] if kinds_raw else None
    print(
        f"worker {worker_identity()} on {hardware_label()}, "
        f"kinds={kinds or 'all'}, db_region={db_region()}, "
        f"handlers={sorted(HANDLERS)}",
        flush=True,
    )
    loop(kinds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
