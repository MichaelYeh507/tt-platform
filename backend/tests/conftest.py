"""Database fixtures for the schema and RLS tests.

These tests need a real Postgres, because what they assert is enforced by
Postgres: check constraints, triggers, row level security, and FOR UPDATE SKIP
LOCKED. None of that can be tested against a mock without testing the mock.

**They run only when TEST_DATABASE_URL is set, and they drop and recreate the
public schema of whatever it points at.** That is why they use their own variable
rather than DATABASE_URL: a fixture that resets a schema must never be one
misread environment away from resetting a real one. Point it at a scratch
database, never at anything holding measurements.

Without it every test in test_schema.py and test_rls.py skips, so `pytest -q` is
still green on a laptop with no database, and the skips say why.

Identity. Supabase's auth.uid() reads `request.jwt.claim.sub` before falling back
to the JWT claims JSON, so setting that GUC is enough to act as a given user, on
Supabase and against the local shim alike. No token is minted and none is needed.
"""

from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def scratch_database_url() -> str | None:
    """The scratch database, or None.

    Deliberately not named with a `test_` prefix: a module importing it would
    otherwise have pytest collect it as a test case.
    """
    return os.environ.get("TEST_DATABASE_URL") or None


requires_db = pytest.mark.skipif(
    not scratch_database_url(),
    reason="TEST_DATABASE_URL is not set; see tests/conftest.py. It must point at "
           "a scratch database because the fixture drops the public schema.",
)


def _apply(conn, name: str) -> None:
    sql = (MIGRATIONS / name).read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql)


def _has_supabase_auth(conn) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "select exists (select 1 from information_schema.tables "
            "where table_schema = 'auth' and table_name = 'users')"
        )
        return cur.fetchone()[0]


@pytest.fixture(scope="session")
def db_url() -> str:
    url = scratch_database_url()
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    return url


@pytest.fixture(scope="session")
def schema(db_url):
    """Drop and rebuild the schema once, then apply every migration in order."""
    psycopg = pytest.importorskip("psycopg")

    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("drop schema if exists public cascade")
            cur.execute("create schema public")

        # Supabase ships the real auth schema. The shim is for a bare Postgres
        # and running it against Supabase would replace auth.uid() with one that
        # trusts an unsigned session variable.
        if not _has_supabase_auth(conn):
            _apply(conn, "0000_local_auth_shim.sql")

        _apply(conn, "0001_init.sql")
        _apply(conn, "0002_rls.sql")

    yield db_url


@pytest.fixture
def conn(schema):
    """A connection as the owning role, with RLS not applied.

    Test setup runs here. Anything asserting a policy switches role explicitly
    through `as_user` or `as_anon`.
    """
    import psycopg

    with psycopg.connect(schema, autocommit=True) as connection:
        yield connection
        _truncate(connection)


def _truncate(connection) -> None:
    with connection.cursor() as cur:
        cur.execute(
            """
            select string_agg(format('%I.%I', schemaname, tablename), ', ')
              from pg_tables
             where schemaname = 'public' and tablename <> 'claim_gates'
            """
        )
        tables = cur.fetchone()[0]
        if tables:
            # Frozen label sets and frame sets have row triggers that refuse
            # deletes. TRUNCATE does not fire row level triggers, so it clears
            # them without needing the triggers disabled.
            cur.execute(f"truncate {tables} restart identity cascade")
        try:
            cur.execute("delete from auth.users")
        except Exception:
            # Supabase does not always grant delete on auth.users. Profiles
            # cascade from it, and the truncate above already cleared those, so
            # leftover auth rows are inert.
            connection.rollback()


@contextmanager
def as_role(connection, role: str, user_id=None):
    """Act as `role`, optionally as a specific signed-in user.

    Rolls back on exit, so the identity, and anything written under it, does not
    leak into the next assertion.
    """
    with connection.cursor() as cur:
        cur.execute("begin")
        cur.execute("select set_config('request.jwt.claim.role', %s, true)", (role,))
        cur.execute(
            "select set_config('request.jwt.claim.sub', %s, true)",
            (str(user_id) if user_id else "",),
        )
        cur.execute(f"set local role {role}")
        try:
            yield cur
        finally:
            cur.execute("rollback")


@contextmanager
def as_user(connection, user_id):
    with as_role(connection, "authenticated", user_id) as cur:
        yield cur


@contextmanager
def as_anon(connection):
    with as_role(connection, "anon") as cur:
        yield cur


@contextmanager
def as_service_role(connection):
    with as_role(connection, "service_role") as cur:
        yield cur


def make_user(connection, email: str | None = None):
    """Create an auth user and its profile. Returns the uuid."""
    user_id = uuid.uuid4()
    email = email or f"{user_id}@example.test"
    with connection.cursor() as cur:
        cur.execute("insert into auth.users (id, email) values (%s, %s)", (user_id, email))
        cur.execute(
            "insert into profiles (id, display_name) values (%s, %s)",
            (user_id, email.split("@")[0]),
        )
    return user_id


def make_video(connection, owner, source_ref: str, split: str = "holdout"):
    with connection.cursor() as cur:
        cur.execute(
            "insert into videos (source_kind, source_ref, created_by, in_tthq_split, fps) "
            "values ('tthq', %s, %s, %s, 50) returning id",
            (source_ref, owner, split),
        )
        return cur.fetchone()[0]


def make_frozen_frame_set(connection, video_id, frames, name="fs"):
    """A frame set with members, frozen, which is the only state eval_runs
    accepts."""
    with connection.cursor() as cur:
        cur.execute(
            "insert into frame_sets (name, purpose, ground_truth, recipe) "
            "values (%s, 'reproduction', 'test fixture', '{}') returning id",
            (name,),
        )
        frame_set_id = cur.fetchone()[0]
        cur.executemany(
            "insert into frame_set_members (frame_set_id, video_id, frame_idx) "
            "values (%s, %s, %s)",
            [(frame_set_id, video_id, f) for f in frames],
        )
        cur.execute("select freeze_frame_set(%s)", (frame_set_id,))
    return frame_set_id
