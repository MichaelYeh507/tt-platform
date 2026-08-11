"""The job state machine, as data.

This exists separately from the SQL trigger in migration 0001 so the transition
rules can be tested without a database, and so there is one place to read them.
`tests/test_worker_state.py` asserts that this table and the trigger's branches
agree; if someone edits one, that test is what notices.

The interesting state is not a transition at all. A worker that crashes cannot
run cleanup, so it cannot release its claim. Nothing in a state machine fixes
that. The claim expires instead: the worker heartbeats while it runs, and a job
whose heartbeat is older than its lease is returned to the queue by whoever
notices. `is_expired` is that rule, and it is the only reason a running job can
go back to queued.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

QUEUED = "queued"
RUNNING = "running"
SUCCEEDED = "succeeded"
FAILED = "failed"

STATUSES = (QUEUED, RUNNING, SUCCEEDED, FAILED)

# Mirrors jobs_valid_transition() in 0001_init.sql.
TRANSITIONS: dict[str, frozenset[str]] = {
    QUEUED: frozenset({RUNNING}),
    # back to queued is lease expiry, not a worker's own decision
    RUNNING: frozenset({SUCCEEDED, FAILED, QUEUED}),
    FAILED: frozenset({QUEUED}),  # retry
    SUCCEEDED: frozenset(),  # terminal: a result that can be reopened is not a result
}

TERMINAL = frozenset({SUCCEEDED})


class IllegalTransition(ValueError):
    """Raised instead of silently ignoring a transition the database would reject."""


def can_transition(old: str, new: str) -> bool:
    if old not in TRANSITIONS:
        raise ValueError(f"unknown status {old!r}")
    if new not in STATUSES:
        raise ValueError(f"unknown status {new!r}")
    if old == new:
        return True  # a no-op update is not a transition
    return new in TRANSITIONS[old]


def check_transition(old: str, new: str) -> None:
    if not can_transition(old, new):
        raise IllegalTransition(f"illegal job transition {old} -> {new}")


def is_expired(
    status: str,
    heartbeat_at: Optional[datetime],
    lease_s: int,
    now: Optional[datetime] = None,
) -> bool:
    """Has this job's claim lapsed.

    A running job with no heartbeat at all counts as expired. That case is a
    worker that died between claiming and its first heartbeat, and leaving it
    running forever is the failure this whole mechanism exists to prevent.
    """
    if status != RUNNING:
        return False
    if heartbeat_at is None:
        return True
    now = now or datetime.now(timezone.utc)
    if heartbeat_at.tzinfo is None:
        heartbeat_at = heartbeat_at.replace(tzinfo=timezone.utc)
    return now - heartbeat_at > timedelta(seconds=lease_s)


def next_status_for_expired(attempts: int, max_attempts: int) -> str:
    """Where an expired claim goes: back to the queue, or to failed.

    Without the attempt ceiling, a job that crashes the worker every time is an
    infinite loop that looks like a busy queue.
    """
    return FAILED if attempts >= max_attempts else QUEUED
