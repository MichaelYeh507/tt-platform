"""The migrations, checked without a database.

Two kinds of check, and both matter because the database that will run these
lives behind a network and a signup form. Nothing here should first be discovered
by a stranger applying the schema in Phase 6.

1. It parses. `pglast` embeds the real Postgres parser and the real PL/pgSQL
   parser, so a typo inside a trigger body fails here rather than at apply time.
   This catches syntax only. Whether a policy does what it says is
   `test_rls.py`, and that needs a live database.

2. It is internally consistent. Every table holding user data has RLS enabled;
   the evidence tables have no write policy; the seeded gates are the seeded
   gates. These are the properties that quietly rot when a table is added later.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"
INIT = (MIGRATIONS / "0001_init.sql").read_text(encoding="utf-8")
RLS = (MIGRATIONS / "0002_rls.sql").read_text(encoding="utf-8")

# Written by the schema, never by anything holding a browser session.
EVIDENCE_TABLES = {"eval_runs", "claim_gates", "frame_sets", "frame_set_members"}

# Everything else the migration creates is user data behind RLS.
EXPECTED_TABLES = {
    "profiles", "players", "matches", "videos", "frame_sets", "frame_set_members",
    "jobs", "detections", "calibrations", "rallies", "bounces", "trajectories",
    "strokes", "label_sets", "labels", "eval_runs", "claim_gates",
}


def created_tables(sql: str) -> set[str]:
    return set(re.findall(r"^create table (\w+)", sql, re.MULTILINE))


# ------------------------------------------------------------ it parses

@pytest.mark.parametrize(
    "name",
    ["0000_local_auth_shim.sql", "0001_init.sql", "0002_rls.sql",
     "0003_compute_percentiles.sql", "0004_coordinate_frame_comments.sql",
     "0005_detection_confidence_comments.sql", "0006_poses.sql"]
)
def test_migration_parses_under_the_postgres_grammar(name):
    pglast = pytest.importorskip("pglast", reason="pglast is not installed")
    sql = (MIGRATIONS / name).read_text(encoding="utf-8")
    statements = pglast.parse_sql(sql)
    assert statements, f"{name} parsed to nothing"


@pytest.mark.parametrize("name", ["0001_init.sql"])
def test_every_plpgsql_body_parses(name):
    """A trigger body is an opaque string to the SQL parser, so it needs the
    PL/pgSQL parser separately. This is where an OLD reference in an INSERT
    trigger, or a missing END, gets caught."""
    pytest.importorskip("pglast", reason="pglast is not installed")
    from pglast.parser import parse_plpgsql_json

    sql = (MIGRATIONS / name).read_text(encoding="utf-8")
    bodies = [
        body
        for body in re.findall(
            r"create or replace function.*?\$\$;", sql, re.DOTALL | re.IGNORECASE
        )
        if "language plpgsql" in body.lower()
    ]
    assert len(bodies) >= 5, "no plpgsql found; the test is not looking in the right place"
    for body in bodies:
        parse_plpgsql_json(body)  # raises ParseError on a bad body


@pytest.mark.parametrize(
    "name",
    ["0000_local_auth_shim.sql", "0001_init.sql", "0002_rls.sql",
     "0003_compute_percentiles.sql", "0004_coordinate_frame_comments.sql",
     "0005_detection_confidence_comments.sql", "0006_poses.sql"]
)
def test_every_do_block_parses(name):
    """`do $$ ... $$` bodies, which the test above does not reach.

    It looks only for `create or replace function`, so an anonymous block was
    invisible to both parsers: the SQL grammar treats the body as an opaque
    string and nothing else was reading it. The shim's refusal lives in one of
    these and has to be correct the first time it runs, on a database where
    being wrong is unrecoverable.
    """
    pytest.importorskip("pglast", reason="pglast is not installed")
    from pglast.parser import parse_plpgsql_json

    sql = (MIGRATIONS / name).read_text(encoding="utf-8")
    for body in re.findall(r"do \$\$(.*?)\$\$", sql, re.DOTALL | re.IGNORECASE):
        parse_plpgsql_json(f"do $${body}$$;")


def test_the_shim_refusal_is_a_do_block_that_the_parser_sees():
    """Guards the test above against the shim's refusal moving out of reach."""
    assert re.search(r"do \$\$.*?raise exception.*?\$\$", SHIM, re.DOTALL)


# ------------------------------------------------------------ it is consistent

def test_the_migration_creates_the_tables_the_spec_describes():
    assert created_tables(INIT) == EXPECTED_TABLES


def test_every_table_has_row_level_security_enabled():
    """A table added to 0001 and forgotten in 0002 is readable by everyone."""
    enabled = set(re.findall(r"alter table (\w+)\s+enable row level security", RLS))
    assert created_tables(INIT) - enabled == set()


def test_no_write_policy_exists_on_any_evidence_table():
    """The claim the evidence page rests on. `for all` or an explicit insert,
    update or delete policy on any of these would let a browser session change a
    number, and RLS would allow it."""
    for table in EVIDENCE_TABLES:
        policies = re.findall(rf'create policy "[^"]+" on {table}\s+for (\w+)', RLS)
        assert policies, f"{table} has no policy at all, so it is unreadable"
        assert set(policies) == {"select"}, f"{table} has a write policy: {policies}"


def test_user_owned_tables_are_reachable_by_their_owner():
    owned = created_tables(INIT) - EVIDENCE_TABLES
    for table in owned:
        assert re.search(rf'create policy "[^"]+" on {table}\b', RLS), table


def test_the_seeded_gates_match_the_spec():
    """Hard rule 3: thresholds are seeded before results are seen. A test that
    pins them is what makes a later edit visible in a diff."""
    seeded = dict(
        (metric, int(n))
        for metric, n in re.findall(r"\('(\w+)',\s+(\d+),", INIT)
    )
    assert seeded == {
        "rally_boundary_recall": 100,
        "rally_boundary_precision": 100,
        "bounce_placement_rate": 150,
        "stroke_side_accuracy": 200,
        "ball_detection_rate": 500,
    }


def test_eval_runs_still_carries_both_denominator_constraints():
    assert "denominator_within_eligible" in INIT
    assert "model_gated_metrics_need_eligible_n" in INIT
    assert "metric not like 'pck%' or eligible_n is not null" in INIT


def test_eval_runs_requires_a_frame_set():
    """The Task 0 invariant: every number names the frames it was computed over."""
    block = INIT.split("create table eval_runs")[1].split(");")[0]
    assert re.search(r"frame_set_id\s+uuid not null references frame_sets", block)


def test_the_claim_loop_uses_skip_locked():
    assert "for update skip locked" in INIT
    # Both the claim and the reaper need it: two workers reaping at once must not
    # block each other any more than two workers claiming at once.
    assert INIT.count("for update skip locked") == 2


SHIM = (MIGRATIONS / "0000_local_auth_shim.sql").read_text(encoding="utf-8")


def _statements_only(sql: str) -> str:
    """Strip `--` comments, so a test cannot match the prose describing the code.

    Naive about `--` inside string literals. No migration here has one, and a
    test that silently matched a comment is the failure this exists to stop.
    """
    return "\n".join(line.split("--")[0] for line in sql.splitlines())


SHIM_SQL = _statements_only(SHIM)


def test_the_local_auth_shim_says_it_is_local_only():
    assert "FOR LOCAL POSTGRES ONLY" in SHIM
    assert "Never run this against Supabase" in SHIM


def test_the_local_auth_shim_refuses_to_run_on_supabase():
    """A comment is not a guard.

    The test above asserts the file says it is local only, which protects
    nobody. This one asserts the file refuses, at apply time, on any database
    that looks like Supabase, whatever applied it and for whatever reason.
    """
    refusal = SHIM_SQL.split("create schema if not exists auth")[0]
    assert "raise exception" in refusal, "the refusal must abort, not warn"
    assert "supabase_admin" in refusal
    assert "encrypted_password" in refusal
    assert "'storage'" in refusal


def test_the_shim_requires_an_explicit_opt_in_and_so_fails_closed():
    """The marker checks are a denylist and a denylist fails open.

    If Supabase renames a schema or drops a role, a guard that only looks for
    Supabase markers stops firing and the shim applies. The opt-in inverts that:
    nothing on a Supabase project sets `tt.allow_local_shim`, so refusing is the
    default and a third party changing something cannot turn the guard off.
    """
    refusal = SHIM_SQL.split("create schema if not exists auth")[0]
    assert "tt.allow_local_shim" in refusal
    assert "current_setting('tt.allow_local_shim', true)" in refusal
    assert "<> 'yes'" in refusal, "the check must be for the opt-in being absent"


def test_the_opt_in_is_checked_before_the_marker_denylist():
    """Order encodes which one is the mechanism.

    The opt-in has to be the gate. If the markers were checked first, a Supabase
    rename would reach the shim before anything asked whether this was meant to
    be local.
    """
    refusal = SHIM_SQL.split("create schema if not exists auth")[0]
    assert refusal.index("tt.allow_local_shim") < refusal.index("supabase_admin")


def test_the_shim_refuses_before_it_replaces_anything():
    """Order matters more than presence.

    A refusal after `create or replace function auth.uid()` would abort a
    transaction that had already redefined identity. It is inside a transaction
    so it would roll back, but relying on that is relying on the file staying
    transactional. The refusal comes first.
    """
    assert SHIM_SQL.index("raise exception") < SHIM_SQL.index(
        "create or replace function auth.uid"
    )


def test_the_shim_does_not_use_its_own_auth_users_as_the_signal():
    """It creates that table itself, so it would refuse on the second local run.

    The detection has to key on objects Supabase has and the shim never makes.
    """
    refusal = SHIM_SQL.split("create schema if not exists auth")[0]
    assert "from auth.users" not in refusal


def test_the_fixture_applies_migrations_by_name_and_never_by_glob():
    """The second of the two protections around the shim.

    If the fixture ever globs `migrations/`, it picks up 0000 and applies it in
    order, including against Supabase. This pins the explicit list. The shim's
    own refusal is the first protection; neither is meant to be the only one.
    """
    source = (Path(__file__).resolve().parent / "conftest.py").read_text(encoding="utf-8")

    body = source.split("def schema(")[1].split("\ndef ")[0]
    assert ".glob(" not in body, "the schema fixture must not glob migrations/"
    assert "SCHEMA_MIGRATIONS" in body

    from conftest import LOCAL_ONLY_SHIM, SCHEMA_MIGRATIONS

    # An exact tuple, not a membership check. A new migration is meant to
    # require editing this line: that is the point of pinning it, and it is the
    # moment someone notices if 0000 ever appears in the list.
    assert SCHEMA_MIGRATIONS == (
        "0001_init.sql", "0002_rls.sql", "0003_compute_percentiles.sql",
        "0004_coordinate_frame_comments.sql",
        "0005_detection_confidence_comments.sql",
        "0006_poses.sql",
        "0007_match_players.sql",
        "0008_player_portraits.sql",
        "0009_portrait_sources.sql",
    )
    assert LOCAL_ONLY_SHIM not in SCHEMA_MIGRATIONS


def test_the_fixture_checks_identity_after_applying_to_supabase():
    """The empirical check, run every session rather than once by hand.

    Reading auth.uid()'s prosrc is the only way to tell a real Supabase identity
    function from the shim's after the fact, because both are named auth.uid()
    and dropping the public schema leaves either one standing.
    """
    source = (Path(__file__).resolve().parent / "conftest.py").read_text(encoding="utf-8")
    assert "request.jwt.claims" in source
    assert "_assert_identity_is_not_the_shim" in source
    body = source.split("def schema(")[1].split("\ndef ")[0]
    assert "_assert_identity_is_not_the_shim(conn)" in body


def test_no_migration_contains_an_em_dash():
    """Hard rule 7, in the files most likely to be pasted in from elsewhere."""
    for path in MIGRATIONS.glob("*.sql"):
        assert "—" not in path.read_text(encoding="utf-8"), path.name
