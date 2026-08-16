"""Link players to matches through the titles both were derived from.

`derive_match_titles.py` wrote the source video's own title onto the match
verbatim and created one player row per individual the title names. This
script closes the loop it left open: parse the stored title with the same
parser and record, in `match_players`, which side of the ' vs ' named each
player. No network: the stored title IS the source title, so parsing it
locally cites the same document.

What it refuses, unchanged from the derivation script: `player_near` and
`player_far` stay null, because near and far are spatial facts the title does
not contain. `title_side` is recorded instead, which is a fact about the
title.

Players are matched case insensitively, because the derivation deduplicated
case insensitively: source 01 spells "FAN Zhendong" where source 301 spells
"Fan Zhendong", and both must link to the one row that exists. A name in a
title with no player row is reported and skipped rather than created here;
creating players is the derivation script's job and doing it in two places is
how counts drift.

Idempotent: the insert is a no-op where the link already exists.

Usage:
  python scripts/link_players.py [--dry-run]
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from derive_match_titles import parse_wtt_title  # noqa: E402


def link_players(conn, dry_run: bool = False) -> int:
    """Parse every match title and write the links. Returns links written."""
    linked = 0
    matches = conn.execute(
        "select id, title, created_by from matches order by title"
    ).fetchall()

    for match_id, title, owner in matches:
        parsed = parse_wtt_title(title)
        if not parsed.sides:
            print(f"{title!r}: no ' vs ' segment, nothing to link")
            continue

        print(f"{title!r}:")
        for side_index, side in enumerate(parsed.sides, start=1):
            for name in side:
                row = conn.execute(
                    "select id, full_name from players "
                    "where lower(full_name) = lower(%s) and created_by = %s",
                    (name, owner),
                ).fetchone()
                if row is None:
                    print(f"  {name!r}: no player row, skipped "
                          "(run derive_match_titles.py first)")
                    continue
                player_id, stored_name = row
                print(f"  side {side_index}: {stored_name}")
                if dry_run:
                    continue
                conn.execute(
                    """
                    insert into match_players (match_id, player_id, title_side)
                    values (%s, %s, %s)
                    on conflict (match_id, player_id) do nothing
                    """,
                    (match_id, player_id, side_index),
                )
                linked += 1
    return linked


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    arguments = parser.parse_args()

    import psycopg
    from dotenv import load_dotenv

    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    dsn = os.environ["DATABASE_URL"]

    with psycopg.connect(dsn) as conn:
        linked = link_players(conn, dry_run=arguments.dry_run)
        conn.commit()

    print(f"done, {linked} links written"
          + (" (dry run, nothing written)" if arguments.dry_run else ""))


if __name__ == "__main__":
    main()
