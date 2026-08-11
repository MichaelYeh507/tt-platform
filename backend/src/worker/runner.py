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
import threading
import time
import traceback
from typing import Callable, Optional

import psycopg
from psycopg.rows import dict_row

from src.db import connect
from src.worker import state
from src.worker.resources import peak_memory, reset_peak

# kind -> handler. A handler takes the job row and returns a dict merged into the
# job's recorded result, or raises. Phase 2 registers the real ones.
Handler = Callable[[dict], Optional[dict]]
HANDLERS: dict[str, Handler] = {}


def register(kind: str) -> Callable[[Handler], Handler]:
    def decorator(fn: Handler) -> Handler:
        HANDLERS[kind] = fn
        return fn

    return decorator


def worker_identity() -> str:
    """Host and pid. Enough to find the process that holds a claim."""
    return f"{socket.gethostname()}:{os.getpid()}"


def hardware_label() -> str:
    """Stamped on every job row. Not decoration: it is what makes a latency
    claim reportable at all, per SETUP-GUIDE step 4."""
    return os.environ.get("HARDWARE_LABEL") or "unspecified"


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
        while not self._stop.wait(self.interval_s):
            try:
                with connect(autocommit=True) as conn:
                    conn.execute(
                        "update jobs set heartbeat_at = now() "
                        "where id = %s and status = 'running'",
                        (self.job_id,),
                    )
            except Exception:
                # A failed heartbeat must not kill the job. If the database is
                # unreachable the lease will expire and the job is requeued,
                # which is the designed outcome.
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
) -> None:
    state.check_transition(state.RUNNING, status)
    mem_mb, mem_source = peak_memory()
    conn.execute(
        """
        update jobs
           set status        = %s,
               finished_at   = now(),
               wall_clock_s  = %s,
               peak_mem_mb   = %s,
               peak_mem_source = %s,
               hardware      = %s,
               error         = %s,
               claimed_by    = null,
               claimed_at    = null,
               heartbeat_at  = null
         where id = %s
        """,
        (status, wall_clock_s, mem_mb, mem_source, hardware_label(), error, job_id),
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
            handler(job)
    except Exception:
        finish(
            conn,
            job["id"],
            state.FAILED,
            time.perf_counter() - started,
            error=traceback.format_exc(limit=20),
        )
        return True

    finish(conn, job["id"], state.SUCCEEDED, time.perf_counter() - started)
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
    with connect() as conn:
        while max_jobs is None or done < max_jobs:
            for job_id in requeue_expired(conn):
                print(f"requeued expired job {job_id}", flush=True)
            if run_one(conn, worker, kinds):
                done += 1
                continue
            if max_jobs is not None:
                break
            time.sleep(idle_sleep_s)
    return done


def main() -> int:
    kinds_raw = os.environ.get("WORKER_KINDS")
    kinds = [k.strip() for k in kinds_raw.split(",")] if kinds_raw else None
    print(
        f"worker {worker_identity()} on {hardware_label()}, "
        f"kinds={kinds or 'all'}",
        flush=True,
    )
    loop(kinds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
