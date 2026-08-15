"""Create one `matches` row per source broadcast and link its videos to it.

    python scripts/link_matches.py --plan     # what it would do, no writes
    python scripts/link_matches.py

**Why this exists.** `matches` was empty and every `videos.match_id` was null as
of 2026-08-14, found while starting the Phase 5 match surfaces. The schema has
carried the column since Phase 1 and nothing ever wrote it, because Phase 2a
through 4 all address a video directly and none of them needs the grouping. The
page whose exit condition is "loads a match" does need it.

**A match is one `manifest_key`, and that is derived rather than decided.** A
`--range` fetch produces its own `videos` row with its own frame 0, so `10`,
`10@300-900`, `10@900-1500` and `10@1500-2100` are four rows cut from one
broadcast, and `manifest_key` is what already records which broadcast. Four keys
exist, 01, 03, 10 and 301, and the Phase 3 close independently describes the
label set as spanning "5 sources and 4 matches". The grouping agrees with a
count nobody derived it from.

**Titles say what is known and no more.** `matches.title` is not null so
something must go there, and it is the manifest key with its source kind. The
players, the event and the date are **not** invented: TTHQ publishes video ids,
not fixtures, so `player_near`, `player_far`, `event_name` and `played_on` stay
null and the player surfaces stay empty rather than being furnished with names
this project cannot support. A fabricated fixture card would be exactly the
"model inference rendered as measurement" failure hard rule 2 is about, one
level down in the stack.

**Idempotent.** Reruns match on `title`, so a second run relinks rather than
duplicating. Nothing here deletes.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict

import psycopg

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.db import require_database_url  # noqa: E402


def title_for(manifest_key: str, source_kind: str) -> str:
    """What is known about this broadcast, and nothing more.

    `TTHQ 01` rather than a fixture. The key is the identifier the corpus, the
    manifest and every results document already use, so a reader who sees this
    on a card can find the same string in `PHASE4-RESULTS.md`.
    """
    return f"{source_kind.upper()} {manifest_key}"


def plan(cur) -> dict[str, list[tuple]]:
    """Group videos by manifest_key, newest schema fields only."""
    cur.execute(
        """
        select id, source_ref, manifest_key, source_kind, created_by, match_id
          from videos
         where manifest_key is not null
         order by source_ref
        """
    )
    groups: dict[str, list[tuple]] = defaultdict(list)
    for row in cur.fetchall():
        groups[row[2]].append(row)
    return groups


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", action="store_true", help="print, do not write")
    args = parser.parse_args()

    with psycopg.connect(require_database_url(), connect_timeout=30) as conn:
        with conn.cursor() as cur:
            groups = plan(cur)
            if not groups:
                print("no videos carry a manifest_key. Run fetch.py first.")
                return 1

            for key in sorted(groups):
                videos = groups[key]
                kind = videos[0][3]
                owner = next((v[4] for v in videos if v[4]), None)
                name = title_for(key, kind)

                print(f"{name}: {len(videos)} video(s)")
                for v in videos:
                    linked = "already linked" if v[5] else "to link"
                    print(f"    {v[1]:<22} {linked}")

                if args.plan:
                    continue

                if owner is None:
                    # created_by is nullable on videos but a match with no owner
                    # is invisible under RLS, which would look like the link
                    # failed rather than like the owner is missing.
                    print(f"    SKIPPED: no video in {key} has a created_by")
                    continue

                cur.execute(
                    "select id from matches where title = %s and created_by = %s",
                    (name, owner),
                )
                found = cur.fetchone()
                if found:
                    match_id = found[0]
                else:
                    cur.execute(
                        "insert into matches (title, created_by) values (%s, %s) "
                        "returning id",
                        (name, owner),
                    )
                    match_id = cur.fetchone()[0]

                cur.execute(
                    "update videos set match_id = %s where manifest_key = %s "
                    "and match_id is distinct from %s",
                    (match_id, key, match_id),
                )
                print(f"    linked {cur.rowcount} video(s) to {match_id}")

            if args.plan:
                print("\n--plan, nothing written")
            else:
                conn.commit()
                print("\ncommitted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
