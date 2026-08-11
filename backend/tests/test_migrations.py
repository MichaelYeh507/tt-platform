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
    "name", ["0000_local_auth_shim.sql", "0001_init.sql", "0002_rls.sql"]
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


def test_the_local_auth_shim_says_it_is_local_only():
    shim = (MIGRATIONS / "0000_local_auth_shim.sql").read_text(encoding="utf-8")
    assert "FOR LOCAL POSTGRES ONLY" in shim
    assert "Never run this against Supabase" in shim


def test_no_migration_contains_an_em_dash():
    """Hard rule 7, in the files most likely to be pasted in from elsewhere."""
    for path in MIGRATIONS.glob("*.sql"):
        assert "—" not in path.read_text(encoding="utf-8"), path.name
