"""Database connections.

One helper, deliberately. The worker needs a real connection to hold a
transaction open across `FOR UPDATE SKIP LOCKED`, so there is no pooling layer
and no ORM between it and the queue.

`DATABASE_URL` is a Postgres connection string, not the Supabase REST endpoint.
The distinction matters: row locking is a database feature and PostgREST does not
expose it.

Either the direct connection or the session pooler on 5432 works. The transaction
pooler on 6543 does not, and the reason is not the row lock: `FOR UPDATE SKIP
LOCKED` holds inside a transaction and a transaction stays on one connection
under either mode. It is that transaction pooling returns the connection at every
commit, discarding session state, and psycopg prepares a statement once it
repeats, which the claim loop does by design.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

import psycopg

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_once() -> None:
    """Read backend/.env if present. Absent is normal in CI and in tests."""
    env_path = BACKEND_DIR / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(env_path, override=False)


def database_url() -> Optional[str]:
    """The connection string, or None when the database is not configured.

    Returns None rather than raising so tests can skip cleanly. Code that cannot
    proceed without a database should call `require_database_url`.
    """
    _load_dotenv_once()
    return os.environ.get("DATABASE_URL") or None


def require_database_url() -> str:
    url = database_url()
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set. Copy backend/.env.example to backend/.env "
            "and fill in a Postgres connection string from Supabase Settings, "
            "API: the direct connection or the session pooler on 5432. The REST "
            "URL will not work, because the worker needs FOR UPDATE SKIP LOCKED, "
            "and the transaction pooler on 6543 drops the session state psycopg "
            "relies on."
        )
    return url


@contextmanager
def connect(autocommit: bool = False) -> Iterator[psycopg.Connection]:
    with psycopg.connect(require_database_url(), autocommit=autocommit) as conn:
        yield conn


def open_connection(autocommit: bool = False) -> psycopg.Connection:
    """A connection the caller owns and must close.

    `connect` is the right thing almost everywhere. The worker's claim loop is
    the exception: it holds one connection across many jobs and has to be able
    to replace it when the pooler closes it, which a `with` block cannot express
    without reopening the block on every iteration and losing the point of
    holding it at all.
    """
    return psycopg.connect(require_database_url(), autocommit=autocommit)
