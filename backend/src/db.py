"""Database connections.

One helper, deliberately. The worker needs a real connection to hold a
transaction open across `FOR UPDATE SKIP LOCKED`, so there is no pooling layer
and no ORM between it and the queue.

`DATABASE_URL` is the direct Postgres connection string, not the Supabase REST
endpoint. The distinction matters: row locking is a database feature and PostgREST
does not expose it.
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
            "and fill in the direct Postgres connection string from Supabase "
            "Settings, API. The pooled REST URL will not work: the worker needs "
            "FOR UPDATE SKIP LOCKED."
        )
    return url


@contextmanager
def connect(autocommit: bool = False) -> Iterator[psycopg.Connection]:
    with psycopg.connect(require_database_url(), autocommit=autocommit) as conn:
        yield conn
