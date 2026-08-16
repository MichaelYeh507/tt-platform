"""Database fixtures for the schema and RLS tests.

These tests need a real Postgres, because what they assert is enforced by
Postgres: check constraints, triggers, row level security, and FOR UPDATE SKIP
LOCKED. None of that can be tested against a mock without testing the mock.

**They run only when TEST_DATABASE_URL is set, and they drop and recreate the
public schema of whatever it points at.** That is why they use their own variable
rather than DATABASE_URL: a fixture that resets a schema must never be one
misread environment away from resetting a real one. Point it at a scratch
database, never at anything holding measurements.

A separate variable name is a convention, and a convention is not a guard, so
`scratch_database_url` refuses to return a URL that points at the same database
as DATABASE_URL and the session stops before any DDL runs. The comparison is on
the Supabase project ref rather than on the host, because the two are not the
same test. Both projects reach the session pooler through one shared hostname,
`aws-0-<region>.pooler.supabase.com`, with the ref carried in the username as
`postgres.<ref>`; a direct connection carries it in the host as
`db.<ref>.supabase.co`; and the session and transaction poolers for one project
differ only by port. Comparing hosts would therefore both miss the real
collision and reject two legitimately different projects.

Without it every test in test_schema.py and test_rls.py skips, so `pytest -q` is
still green on a laptop with no database, and the skips say why.

Identity. Supabase's auth.uid() reads `request.jwt.claim.sub` before falling back
to the JWT claims JSON, so setting that GUC is enough to act as a given user, on
Supabase and against the local shim alike. No token is minted and none is needed.

**The API tests are the exception, and they do mint one.** Phase 3 added a
FastAPI surface that verifies a Supabase access token and then sets the identity
the paragraph above describes. Skipping the verification and pushing a claims
dict straight into the GUC would test the fixture rather than the code, so the
token fixtures below generate a real EC keypair, sign real ES256 tokens with it,
and point the app's verifier at the public half. The production project signs
asymmetrically, read from its JWKS endpoint on 2026-08-12, so this is the same
algorithm and the same code path with a different key.
"""

from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"

# Applied by name, in this order, and never by globbing the directory. A glob
# would pick up 0000_local_auth_shim.sql, which must never reach Supabase: it
# replaces auth.uid() with one that trusts an unsigned session variable, and
# because auth is a separate schema, dropping public does not undo it. The shim
# refuses to apply itself on a Supabase database, so this list is the second of
# two independent protections rather than the only one.
LOCAL_ONLY_SHIM = "0000_local_auth_shim.sql"
SCHEMA_MIGRATIONS = (
    "0001_init.sql",
    "0002_rls.sql",
    "0003_compute_percentiles.sql",
    "0004_coordinate_frame_comments.sql",
    "0005_detection_confidence_comments.sql",
    "0006_poses.sql",
    "0007_match_players.sql",
    "0008_player_portraits.sql",
    "0009_portrait_sources.sql",
)


def _main_database_url() -> str | None:
    """DATABASE_URL, read the way the application reads it.

    Goes through `src.db` so that a URL living only in `backend/.env` is still
    visible here. Reading `os.environ` alone would leave the guard blind in the
    exact layout `.env.example` recommends, where DATABASE_URL sits in the file
    and TEST_DATABASE_URL is exported in the shell.

    The import is lazy because `src.db` imports psycopg at module level and the
    non database tests are meant to run without it. An ImportError means no
    connection can be opened at all, so there is nothing for the guard to
    protect and falling back to the environment is safe.
    """
    try:
        from src.db import database_url
    except ImportError:
        return os.environ.get("DATABASE_URL") or None
    return database_url()


def _libpq_view(url: str) -> dict | None:
    """What libpq will actually connect to, or None if psycopg is unavailable.

    `urlsplit` and libpq disagree about URLs whose password contains an
    unencoded `@`: Python splits the userinfo on the last one, libpq on the
    first. A guard that reasons about a different host than the one the
    connection uses is not a guard, so this is the authority and `urlsplit` is
    only the cross check.
    """
    try:
        from psycopg.conninfo import conninfo_to_dict
    except ImportError:
        return None
    try:
        return conninfo_to_dict(url)
    except Exception:
        return None


def _reject_ambiguous(label: str, url: str) -> None:
    """Refuse a URL the two parsers read differently.

    This is always a broken connection string rather than a subtle one. The
    usual cause is a password containing `@`, `#`, `/` or `?` pasted in raw.
    """
    view = _libpq_view(url)
    if view is None:
        return
    libpq_host = (view.get("host") or "").lower()
    split_host = (urlsplit(url).hostname or "").lower()
    if libpq_host and split_host and libpq_host != split_host:
        raise RuntimeError(
            f"{label} is ambiguous: libpq reads the host as {libpq_host!r} "
            f"while urlsplit reads it as {split_host!r}. The password almost "
            "certainly contains an unencoded character that terminates URI "
            "parsing. Percent encode it: @ becomes %40, # becomes %23, "
            "$ becomes %24, / becomes %2F, ? becomes %3F, : becomes %3A. "
            "Refusing rather than guessing, because the two readings point at "
            "different databases and only one of them is the one that would be "
            "connected to."
        )


def _project_ref(url: str) -> str | None:
    """The Supabase project ref, or None for anything that is not Supabase.

    The ref identifies the database. Host and port do not: see the module
    docstring.
    """
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    user = unquote(parts.username or "")

    if host.startswith("db.") and host.endswith(".supabase.co"):
        return host.split(".")[1]
    if host.endswith(".pooler.supabase.com") and "." in user:
        # postgres.<ref>, identical across the session and transaction poolers.
        return user.split(".", 1)[1]
    return None


def _same_database(a: str, b: str) -> bool:
    """Whether two connection strings reach the same database.

    Conservative by construction: every branch that cannot prove two URLs are
    distinct reports them as the same, because the cost of a false positive is
    a skipped test run and the cost of a false negative is a dropped schema.
    """
    if a.strip() == b.strip():
        return True

    ref_a, ref_b = _project_ref(a), _project_ref(b)
    if ref_a and ref_b:
        return ref_a == ref_b

    pa, pb = urlsplit(a), urlsplit(b)
    return (
        (pa.hostname or "").lower() == (pb.hostname or "").lower()
        and (pa.port or 5432) == (pb.port or 5432)
        and pa.path.lstrip("/") == pb.path.lstrip("/")
    )


def scratch_database_url() -> str | None:
    """The scratch database, or None.

    Raises rather than skipping when it points at the main database. A skip
    would be a quiet pass on a misconfiguration whose only symptom, otherwise,
    is a dropped schema.

    Deliberately not named with a `test_` prefix: a module importing it would
    otherwise have pytest collect it as a test case.
    """
    main = _main_database_url()  # loads backend/.env, so read it before the env
    scratch = os.environ.get("TEST_DATABASE_URL") or None
    if not scratch:
        return None

    # Before comparing them, establish that each URL means one thing. Comparing
    # two strings neither parser agrees on proves nothing about either.
    _reject_ambiguous("TEST_DATABASE_URL", scratch)
    if main:
        _reject_ambiguous("DATABASE_URL", main)

    if main and _same_database(scratch, main):
        raise RuntimeError(
            "TEST_DATABASE_URL and DATABASE_URL reach the same database. The "
            "schema fixture drops and recreates the public schema, so running "
            "this way would destroy whatever DATABASE_URL holds. Point "
            "TEST_DATABASE_URL at a separate scratch project. Note that two "
            "Supabase projects share one session pooler hostname and differ "
            "only in the username, postgres.<project-ref>, so check the ref "
            "rather than the host."
        )
    return scratch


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


def _auth_uid_source(conn) -> str:
    with conn.cursor() as cur:
        cur.execute(
            "select prosrc from pg_proc p "
            "join pg_namespace n on n.oid = p.pronamespace "
            "where n.nspname = 'auth' and p.proname = 'uid'"
        )
        row = cur.fetchone()
        return row[0] if row else ""


def _assert_identity_is_not_the_shim(conn) -> None:
    """Fail loudly if auth.uid() is the shim's rather than Supabase's.

    Supabase's reads the verified claims JSON, `request.jwt.claims`. The shim
    reads only the `request.jwt.claim.sub` GUC, which any connected role can set
    without a signature. Finding the latter on a Supabase database means the
    shim has been applied, and every RLS assertion afterwards is vacuous: the
    tests would be green because the identity function does whatever the test
    told it to.
    """
    src = _auth_uid_source(conn)
    if not src:
        raise RuntimeError(
            "auth.uid() does not exist on this database. 0002_rls.sql calls it "
            "from every policy, so nothing below would mean anything."
        )
    if "request.jwt.claims" not in src:
        raise RuntimeError(
            "auth.uid() on this Supabase database does not read "
            "request.jwt.claims, which means 0000_local_auth_shim.sql has "
            "replaced it with the unsigned session variable version. Dropping "
            "the public schema does not undo this, because auth is a separate "
            "schema. Every RLS test after this point would pass against the "
            "shim. This project needs recreating.\n"
            f"auth.uid() body:\n{src}"
        )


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
        # trusts an unsigned session variable. Explicit, not incidental: the
        # decision is taken here and the shim refuses independently.
        on_supabase = _has_supabase_auth(conn)
        if not on_supabase:
            # The shim refuses unless this is set. Setting it is the deliberate
            # act the opt-in exists to require, and it happens only on the
            # branch that has already established there is no auth schema.
            with conn.cursor() as cur:
                cur.execute("set tt.allow_local_shim = 'yes'")
            _apply(conn, LOCAL_ONLY_SHIM)

        for name in SCHEMA_MIGRATIONS:
            _apply(conn, name)

        # The shim's own auth.uid() reads a session GUC directly. Supabase's
        # reads the verified JWT claims. If this assertion ever fails on a
        # Supabase database, the shim has been applied and every RLS result
        # after it is void rather than merely wrong.
        if on_supabase:
            _assert_identity_is_not_the_shim(conn)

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


def switch_role(cur, role: str, user_id=None) -> None:
    """Change identity inside an already open transaction.

    `as_role` opens its own transaction and rolls it back on exit, which is
    right for a single assertion and wrong when a test needs one role to write a
    row that another role then fails to change. Rolling back between the two
    would leave nothing to change, and the test could not tell a refused write
    from an absent row.
    """
    cur.execute("reset role")
    cur.execute("select set_config('request.jwt.claim.role', %s, true)", (role,))
    cur.execute(
        "select set_config('request.jwt.claim.sub', %s, true)",
        (str(user_id) if user_id else "",),
    )
    cur.execute(f"set local role {role}")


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


# --------------------------------------------------------------------------
# Token fixtures for the API tests.
#
# The production project signs access tokens with ES256 and publishes only the
# public half, so nothing here can be a shared secret. These generate a keypair
# per session and hand the app a verifier holding the public key, which means
# the tests exercise `TokenVerifier.verify` itself rather than a bypass.
# --------------------------------------------------------------------------

TEST_ISSUER = "https://test.invalid/auth/v1"


@pytest.fixture(scope="session")
def signing_key():
    """A P-256 private key. ES256 is what the real project uses."""
    ec = pytest.importorskip(
        "cryptography.hazmat.primitives.asymmetric.ec",
        reason="cryptography is needed to sign a test token",
    )
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(scope="session")
def token_factory(signing_key):
    """Mint an access token. Every argument has a way to make it invalid."""
    import datetime as _dt

    import jwt as _jwt

    def make(
        subject,
        role: str = "authenticated",
        audience: str = "authenticated",
        issuer: str = TEST_ISSUER,
        expires_in_s: int = 3600,
        algorithm: str = "ES256",
        key=None,
        drop: tuple[str, ...] = (),
        **extra,
    ) -> str:
        now = _dt.datetime.now(_dt.timezone.utc)
        claims = {
            "sub": str(subject),
            "role": role,
            "aud": audience,
            "iss": issuer,
            "iat": int(now.timestamp()),
            "exp": int((now + _dt.timedelta(seconds=expires_in_s)).timestamp()),
            "email": f"{subject}@example.test",
            **extra,
        }
        for field in drop:
            claims.pop(field, None)
        return _jwt.encode(claims, key or signing_key, algorithm=algorithm)

    return make


@pytest.fixture(scope="session")
def verifier(signing_key):
    """A verifier holding only the public half, as the real one does."""
    from src.api.auth import TokenVerifier

    public = signing_key.public_key()
    return TokenVerifier(key_resolver=lambda _token: public, expected_issuer=TEST_ISSUER)
