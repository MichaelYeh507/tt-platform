"""The job state machine, and the rule that survives a worker being killed.

Spec test priority 9: valid transitions only, and crashed workers release their
claims. The second half is the one worth thinking about. A crashed process runs
no cleanup, so nothing it could have been asked to do on the way out matters.
The claim has to expire on its own, and these tests are about that expiry rule
rather than about any code path a dying worker takes.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.worker.state import (
    FAILED,
    QUEUED,
    RUNNING,
    STATUSES,
    SUCCEEDED,
    TRANSITIONS,
    IllegalTransition,
    can_transition,
    check_transition,
    is_expired,
    next_status_for_expired,
)

MIGRATION = Path(__file__).resolve().parent.parent / "migrations" / "0001_init.sql"

LEGAL = [
    (QUEUED, RUNNING),
    (RUNNING, SUCCEEDED),
    (RUNNING, FAILED),
    (RUNNING, QUEUED),
    (FAILED, QUEUED),
]

ILLEGAL = [
    (QUEUED, SUCCEEDED),   # a result with no run behind it
    (QUEUED, FAILED),
    (SUCCEEDED, RUNNING),  # succeeded is terminal
    (SUCCEEDED, QUEUED),
    (SUCCEEDED, FAILED),
    (FAILED, RUNNING),     # a retry goes through the queue, so it is claimed fairly
    (FAILED, SUCCEEDED),
]


@pytest.mark.parametrize("old,new", LEGAL)
def test_legal_transitions_are_allowed(old, new):
    assert can_transition(old, new)
    check_transition(old, new)


@pytest.mark.parametrize("old,new", ILLEGAL)
def test_illegal_transitions_are_refused(old, new):
    assert not can_transition(old, new)
    with pytest.raises(IllegalTransition):
        check_transition(old, new)


@pytest.mark.parametrize("status", STATUSES)
def test_a_no_op_update_is_not_a_transition(status):
    assert can_transition(status, status)


def test_succeeded_is_terminal():
    assert TRANSITIONS[SUCCEEDED] == frozenset()


def test_unknown_statuses_raise_rather_than_returning_false():
    # Returning False would let a typo look like a refused transition.
    with pytest.raises(ValueError):
        can_transition("runing", RUNNING)
    with pytest.raises(ValueError):
        can_transition(RUNNING, "done")


def test_python_and_sql_agree_on_the_transition_table():
    """Drift between the trigger and this module is the whole risk here.

    The trigger is the enforcement and this module is what the worker reasons
    with. If they disagree, the worker attempts transitions the database rejects,
    or believes a transition is forbidden that the database allows.
    """
    sql = MIGRATION.read_text(encoding="utf-8")
    body = sql.split("create or replace function jobs_valid_transition()")[1]
    body = body.split("$$;")[0]

    from_sql: set[tuple[str, str]] = set()
    for old, new in re.findall(
        r"old\.status\s*=\s*'(\w+)'\s*and\s*new\.status\s*=\s*'(\w+)'", body
    ):
        from_sql.add((old, new))
    for old, group in re.findall(
        r"old\.status\s*=\s*'(\w+)'\s*and\s*new\.status\s*in\s*\(([^)]*)\)", body
    ):
        for new in re.findall(r"'(\w+)'", group):
            from_sql.add((old, new))

    from_python = {
        (old, new) for old, allowed in TRANSITIONS.items() for new in allowed
    }

    assert from_sql, "no transitions parsed out of the trigger; the test is broken"
    assert from_sql == from_python


# ------------------------------------------------------------ expiry

def test_a_running_job_with_a_fresh_heartbeat_is_not_expired():
    now = datetime.now(timezone.utc)
    assert not is_expired(RUNNING, now - timedelta(seconds=5), lease_s=120, now=now)


def test_a_running_job_with_a_stale_heartbeat_is_expired():
    now = datetime.now(timezone.utc)
    assert is_expired(RUNNING, now - timedelta(seconds=121), lease_s=120, now=now)


def test_a_running_job_that_never_heartbeat_is_expired():
    """The worker died between claiming the job and its first beat.

    Treating a null heartbeat as fresh would leave that job running forever,
    which is exactly the stuck queue this mechanism exists to prevent.
    """
    assert is_expired(RUNNING, None, lease_s=120)


@pytest.mark.parametrize("status", [QUEUED, SUCCEEDED, FAILED])
def test_only_running_jobs_can_expire(status):
    assert not is_expired(status, None, lease_s=1)


def test_a_naive_heartbeat_timestamp_is_read_as_utc():
    # psycopg returns aware datetimes, but a caller constructing one by hand
    # should not silently get a TypeError comparing naive to aware.
    now = datetime.now(timezone.utc)
    stale = (now - timedelta(seconds=300)).replace(tzinfo=None)
    assert is_expired(RUNNING, stale, lease_s=120, now=now)


def test_an_expired_claim_goes_back_to_the_queue_while_attempts_remain():
    assert next_status_for_expired(attempts=1, max_attempts=3) == QUEUED


def test_an_expired_claim_fails_once_attempts_are_exhausted():
    """Without the ceiling, a job that kills its worker is an infinite loop
    that looks like a busy queue."""
    assert next_status_for_expired(attempts=3, max_attempts=3) == FAILED
    assert next_status_for_expired(attempts=4, max_attempts=3) == FAILED
