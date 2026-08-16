"""Players linked to matches through the titles both were derived from.

Two things this file guards.

**The link is provenance, not inference.** `link_players.py` reads the stored
match title, which is the source video's own title verbatim, with the same
parser that created the player rows. A name the title does not contain never
gets a link, and a title with no ' vs ' links nobody.

**`player_near` and `player_far` stay null.** Near and far are spatial facts
about which end a player stood at; the title does not carry them, and the
linker writing them would be an invented fact wearing a real column.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import make_user, requires_db

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from link_players import link_players  # noqa: E402

pytestmark = requires_db


@pytest.fixture
def api(schema, conn, verifier):
    from psycopg_pool import ConnectionPool

    from src.api import db as api_db
    from src.api.app import create_app

    pool = ConnectionPool(conninfo=schema, min_size=1, max_size=4, open=True)
    api_db.set_pool(pool)

    app = create_app()
    app.state.token_verifier = verifier
    try:
        with TestClient(app) as client:
            yield client
    finally:
        api_db.set_pool(None)
        pool.close()


@pytest.fixture
def owner(conn, token_factory):
    user_id = make_user(conn)
    return {
        "id": user_id,
        "auth": {"Authorization": f"Bearer {token_factory(user_id)}"},
    }


def make_match(conn, owner_id, title):
    with conn.cursor() as cur:
        cur.execute(
            "insert into matches (title, created_by) values (%s, %s) returning id",
            (title, owner_id),
        )
        return cur.fetchone()[0]


def make_player(conn, owner_id, name):
    with conn.cursor() as cur:
        cur.execute(
            "insert into players (full_name, created_by) values (%s, %s) "
            "returning id",
            (name, owner_id),
        )
        return cur.fetchone()[0]


def test_links_each_named_player_with_their_title_side(conn, owner):
    match_id = make_match(
        conn, owner["id"],
        "FULL MATCH | Chen Xingtong vs Annett Kaufmann | WS R64 | #ITTFWorlds2025",
    )
    chen = make_player(conn, owner["id"], "Chen Xingtong")
    annett = make_player(conn, owner["id"], "Annett Kaufmann")

    assert link_players(conn) == 2

    rows = dict(conn.execute(
        "select player_id, title_side from match_players where match_id = %s",
        (match_id,),
    ).fetchall())
    assert rows == {chen: 1, annett: 2}


def test_matches_names_case_insensitively_because_the_dedup_did(conn, owner):
    """Source 01 spells 'FAN Zhendong', source 301 'Fan Zhendong'; one row."""
    make_match(
        conn, owner["id"],
        "FULL MATCH | Fan Zhendong vs Wang Chuqin | MS F | #WTTChongqing 2024",
    )
    fan = make_player(conn, owner["id"], "FAN Zhendong")
    make_player(conn, owner["id"], "WANG Chuqin")

    assert link_players(conn) == 2
    linked = [r[0] for r in conn.execute(
        "select player_id from match_players where title_side = 1"
    ).fetchall()]
    assert linked == [fan]


def test_a_name_with_no_player_row_is_skipped_never_created(conn, owner):
    make_match(conn, owner["id"], "A vs B")

    assert link_players(conn) == 0
    assert conn.execute("select count(*) from players").fetchone()[0] == 0
    assert conn.execute("select count(*) from match_players").fetchone()[0] == 0


def test_a_title_with_no_vs_links_nobody(conn, owner):
    make_match(conn, owner["id"], f"TTHQ {uuid.uuid4().hex[:4]}")
    make_player(conn, owner["id"], "Chen Xingtong")

    assert link_players(conn) == 0
    assert conn.execute("select count(*) from match_players").fetchone()[0] == 0


def test_idempotent_a_second_run_writes_nothing_new(conn, owner):
    make_match(conn, owner["id"], "A vs B")
    make_player(conn, owner["id"], "A")
    make_player(conn, owner["id"], "B")

    assert link_players(conn) == 2
    link_players(conn)
    assert conn.execute("select count(*) from match_players").fetchone()[0] == 2


def test_near_and_far_stay_null_because_a_title_has_no_spatial_fact(conn, owner):
    match_id = make_match(conn, owner["id"], "A vs B")
    make_player(conn, owner["id"], "A")
    make_player(conn, owner["id"], "B")

    link_players(conn)
    near, far = conn.execute(
        "select player_near, player_far from matches where id = %s",
        (match_id,),
    ).fetchone()
    assert near is None and far is None


def test_the_players_route_counts_matches_through_the_links(api, conn, owner):
    """Through the API rather than the query, because the product reads it
    this way and an RLS or grant gap on match_players would only show here."""
    make_match(conn, owner["id"], "A vs B")
    make_match(conn, owner["id"], "A vs C")
    make_player(conn, owner["id"], "A")
    make_player(conn, owner["id"], "B")
    make_player(conn, owner["id"], "C")
    link_players(conn)

    body = api.get("/players", headers=owner["auth"]).json()
    counts = {p["full_name"]: p["match_count"] for p in body}
    assert counts == {"A": 2, "B": 1, "C": 1}


def test_a_video_cited_portrait_derives_its_thumb_at_read_time(api, conn, owner):
    """When the source is a video, the stored facts are its URL, verbatim
    title and a side; the thumbnail URL is derived at read time and
    confirmed starts false."""
    player_id = make_player(conn, owner["id"], "Chen Xingtong")
    with conn.cursor() as cur:
        cur.execute(
            "update players set portrait_source_url = %s, "
            "portrait_source_label = %s, portrait_side = %s where id = %s",
            ("https://www.youtube.com/watch?v=heviBtSlwbE",
             "FULL MATCH | Chen Xingtong vs Annett Kaufmann | WS R64 | "
             "#ITTFWorlds2025", "left", player_id),
        )

    body = api.get("/players", headers=owner["auth"]).json()
    row = next(p for p in body if p["full_name"] == "Chen Xingtong")
    assert row["portrait_thumb_url"] == (
        "https://i.ytimg.com/vi/heviBtSlwbE/hqdefault.jpg"
    )
    assert row["portrait_side"] == "left"
    assert row["portrait_confirmed"] is False


def test_a_stored_image_url_wins_over_derivation(api, conn, owner):
    """A WTT headshot citation stores its image URL directly, because it is
    not derivable from the profile page URL."""
    player_id = make_player(conn, owner["id"], "FAN Zhendong")
    image = ("https://photofiles.worldtabletennis.com/wtt-media/photos/"
             "200px_webp/121404_Headshot_R_FAN_Zhendong.webp")
    with conn.cursor() as cur:
        cur.execute(
            "update players set portrait_source_url = %s, "
            "portrait_source_label = %s, portrait_image_url = %s, "
            "portrait_side = 'full' where id = %s",
            ("https://www.worldtabletennis.com/playerDescription?playerId=121404",
             "121404_Headshot_R_FAN_Zhendong.webp", image, player_id),
        )

    body = api.get("/players", headers=owner["auth"]).json()
    row = next(p for p in body if p["full_name"] == "FAN Zhendong")
    assert row["portrait_thumb_url"] == image
    assert row["portrait_side"] == "full"


def test_a_player_without_a_portrait_carries_nulls_not_a_stand_in(
    api, conn, owner
):
    make_player(conn, owner["id"], "Pistej")
    body = api.get("/players", headers=owner["auth"]).json()
    row = next(p for p in body if p["full_name"] == "Pistej")
    assert row["portrait_thumb_url"] is None
    assert row["portrait_source_url"] is None
    assert row["portrait_side"] is None


def test_a_match_carries_the_players_its_title_names(api, conn, owner):
    """The matches list includes each match's named players with their title
    side, so identity headers render without a second round trip. A match
    whose title named nobody carries an empty list, never a stand-in."""
    make_match(conn, owner["id"], "A vs B")
    unnamed = make_match(conn, owner["id"], f"TTHQ {uuid.uuid4().hex[:4]}")
    make_player(conn, owner["id"], "A")
    make_player(conn, owner["id"], "B")
    link_players(conn)

    body = api.get("/matches", headers=owner["auth"]).json()
    named = next(m for m in body if m["title"] == "A vs B")
    assert [(p["full_name"], p["title_side"]) for p in named["players"]] == [
        ("A", 1), ("B", 2),
    ]
    empty = next(m for m in body if m["id"] == str(unnamed))
    assert empty["players"] == []


def test_the_detail_route_returns_the_player_and_their_matches(api, conn, owner):
    a_match = make_match(conn, owner["id"], "A vs B")
    make_match(conn, owner["id"], "C vs D")
    player = make_player(conn, owner["id"], "A")
    make_player(conn, owner["id"], "B")
    link_players(conn)

    body = api.get(f"/players/{player}", headers=owner["auth"]).json()
    assert body["player"]["full_name"] == "A"
    assert [m["id"] for m in body["matches"]] == [str(a_match)]


def test_the_detail_route_answers_404_never_a_cast_error(api, conn, owner):
    """A malformed id must be a miss, not a 500 from binding junk into a
    uuid comparison."""
    make_player(conn, owner["id"], "A")
    assert api.get("/players/not-a-uuid", headers=owner["auth"]).status_code == 404


def test_someone_elses_player_is_404_not_403(api, conn, owner, token_factory):
    player = make_player(conn, owner["id"], "A")
    stranger = make_user(conn)
    auth = {"Authorization": f"Bearer {token_factory(stranger)}"}
    assert api.get(f"/players/{player}", headers=auth).status_code == 404


def test_the_detail_route_requires_a_caller(api, conn, owner):
    player = make_player(conn, owner["id"], "A")
    assert api.get(f"/players/{player}").status_code == 401


def test_another_owners_links_are_invisible(api, conn, owner, token_factory):
    make_match(conn, owner["id"], "A vs B")
    make_player(conn, owner["id"], "A")
    make_player(conn, owner["id"], "B")
    link_players(conn)

    stranger = make_user(conn)
    auth = {"Authorization": f"Bearer {token_factory(stranger)}"}
    assert api.get("/players", headers=auth).json() == []
