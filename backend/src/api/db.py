"""Per-request connections that run under the caller's identity.

The API does not decide who may read or write anything. It verifies who is
asking, tells Postgres, and lets `0002_rls.sql` decide. Everything here exists
to make that handover exact.

**Why a pool, when `src/db.py` says there is no pooling layer.** That sentence is
about the worker, which holds one connection across a `FOR UPDATE SKIP LOCKED`
transaction and cannot have it swapped underneath. An API is the opposite shape:
many short requests, none of them holding a lock across a round trip. Connecting
costs 212 to 362 ms against the session pooler, measured and recorded in
`PROJECT-STATE.md`, and paying that on every label write would put a third of a
second between a keystroke and a stored boundary. `no Celery, no Redis` in
CLAUDE.md is about the queue, not about libpq connections, so this is a new
decision rather than a reversal, and it is recorded here rather than assumed.

**Why the role is switched rather than a second user connected.** `DATABASE_URL`
connects as `postgres`, which owns the tables, and a table owner is not subject
to its own row level security. Running a request as that role would make every
policy in `0002_rls.sql` decorative. `set local role authenticated` moves the
current role for the transaction, and RLS then applies exactly as it would for a
browser session going through PostgREST. `tests/conftest.py` has been exercising
this shape since Phase 1, which is why it is the shape used here.

**Why the identity is set before the role, and not after.** The order is
inherited from `conftest.as_role`, which is the version that has been proven
against the real database. Setting a custom GUC after dropping to a less
privileged role works today, but the ordering costs nothing and removes the
question.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Iterator, Optional

import psycopg
from psycopg_pool import ConnectionPool

from src.api.auth import Identity
from src.db import require_database_url

# Roles this module will ever switch into. `set role` cannot be parameterised,
# so the value is interpolated, and an allowlist is what keeps that from being a
# way to ask for `service_role`. Nothing derived from a request may reach it.
ALLOWED_ROLES = frozenset({"anon", "authenticated"})

_pool: Optional[ConnectionPool] = None
_pool_lock = threading.Lock()


def _make_pool(conninfo: str) -> ConnectionPool:
    return ConnectionPool(
        conninfo=conninfo,
        min_size=1,
        max_size=8,
        # The session pooler closes connections that sit idle, and this project
        # has already lost a job to exactly that: PROJECT-STATE records two
        # connections reaped after two hours idle, and a `finish()` that could
        # not record its own failure because it wrote on the dead one. `check`
        # runs a liveness probe as a connection leaves the pool, so a reaped
        # socket costs a reconnect rather than a failed request.
        check=ConnectionPool.check_connection,
        max_idle=120.0,
        open=False,
        name="tt-api",
    )


def pool() -> ConnectionPool:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = _make_pool(require_database_url())
            _pool.open()
        return _pool


def set_pool(new_pool: Optional[ConnectionPool]) -> None:
    """Point this module at another pool, or drop it. For tests and shutdown."""
    global _pool
    with _pool_lock:
        _pool = new_pool


def close_pool() -> None:
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None


def _apply_identity(cur, role: str, claims_json: Optional[str]) -> None:
    if role not in ALLOWED_ROLES:
        raise ValueError(f"refusing to switch to role {role!r}")
    # `true` is the local flag: these die with the transaction, so one request
    # cannot leave its identity behind on a pooled connection for the next one.
    cur.execute(
        "select set_config('request.jwt.claims', %s, true)", (claims_json or "",)
    )
    # auth.uid() prefers the singular GUC over the claims JSON, so leaving a
    # stale one set would silently override the identity just installed. Both
    # are cleared explicitly rather than trusted to be absent.
    cur.execute("select set_config('request.jwt.claim.sub', %s, true)", ("",))
    cur.execute("select set_config('request.jwt.claim.role', %s, true)", ("",))
    cur.execute(f"set local role {role}")


@contextmanager
def as_service() -> Iterator[psycopg.Cursor]:
    """A cursor with no role switch, for the one lookup that has no caller.

    Used only by the media route, which authenticates with a ticket rather than
    a token and therefore has no identity to become. The ticket was issued
    through a route that did run under the caller's RLS, so the ownership
    question was already answered; this reads one column by primary key.

    Kept separate from `as_identity` and named for what it is, rather than
    reached by passing None, so that using it is a deliberate act that shows up
    in a diff.
    """
    with pool().connection() as conn:
        conn.autocommit = False
        with conn.cursor() as cur:
            try:
                yield cur
            finally:
                conn.rollback()


@contextmanager
def as_identity(identity: Optional[Identity]) -> Iterator[psycopg.Cursor]:
    """A cursor inside a transaction running as `identity`, or as anon.

    Commits on a clean exit and rolls back on an exception, so a request that
    raises halfway writes nothing. The role and the claims are transaction local
    and go away with it either way.
    """
    role = identity.role if identity else "anon"
    claims = identity.claims_json() if identity else None

    with pool().connection() as conn:
        # The pool hands out connections with autocommit off, so the first
        # statement opens a transaction and `set local` has one to be local to.
        conn.autocommit = False
        with conn.cursor() as cur:
            try:
                _apply_identity(cur, role, claims)
                yield cur
            except Exception:
                conn.rollback()
                raise
            else:
                conn.commit()
            finally:
                # Returning a connection with a non-default role would leak the
                # caller into the next request. Rollback already discards a
                # `set local`, but a committed transaction does not, so this is
                # not redundant.
                try:
                    conn.rollback()
                    with conn.cursor() as reset:
                        reset.execute("reset role")
                except Exception:
                    # A connection too broken to reset must not be reused.
                    conn.close()
