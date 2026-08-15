"""Derive match titles, events and player names from the source videos' own
titles. Approved by the project owner 2026-08-15.

The distinction that makes this legitimate: `videos.source_url` already records
where every video came from, and the video's own YouTube title names the
players. Reading the title and storing it verbatim is **provenance**, the same
kind of fact as the URL itself. Reading names off a scoreboard with a model is
**inference**, which `link_matches.py` deliberately declined and which stays
declined.

What it writes, and what it refuses to write:

  matches.title        the fetched title, verbatim. Verbatim is the citation:
                       an edited title is a claim of ours, an exact one is a
                       claim of the channel's.
  matches.event_name   the last title segment, '#' stripped, e.g.
                       "ITTFWorlds2021" or "WTT Feeder Havirov 2025".
  players.full_name    one row per individual named in the title, exactly as
                       spelled there. Doubles sides split on '/'. No
                       enrichment: "Pistej" stays "Pistej" because the source
                       says no more.
  player_near/far      **never.** Near and far are spatial facts about which
                       end a player stood at, and the title does not contain
                       them. A title order mapped onto table ends would be an
                       invented fact wearing a real column.
  matches.played_on    **never.** The titles carry a year; `played_on` is a
                       date, and a year dressed as a date is fabricated
                       precision.

Titles come from YouTube's public oEmbed endpoint, which needs no API key.
The script is idempotent: a match whose title already differs from the
placeholder is left alone unless --force, and players are deduplicated by
(full_name, created_by).

Usage:
  python scripts/derive_match_titles.py [--dry-run] [--force]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

OEMBED = "https://www.youtube.com/oembed?url={url}&format=json"


@dataclass
class ParsedTitle:
    raw: str
    sides: list[list[str]] = field(default_factory=list)  # 2 sides, 1+ names each
    category: str | None = None  # e.g. "MS F", "MD R32"
    event: str | None = None


def parse_wtt_title(raw: str) -> ParsedTitle:
    """Parse the World Table Tennis channel's title format.

    Observed shape, measured on all four corpus titles before this rule was
    written: pipe separated segments; one segment contains ' vs ' and names
    the sides; a short segment of category and round codes; the last segment
    is the event, sometimes as a hashtag. "FULL MATCH" is furniture.

    A title that does not match yields sides=[] rather than a guess, and the
    caller writes the verbatim title and nothing else.
    """
    parsed = ParsedTitle(raw=raw)
    segments = [segment.strip() for segment in raw.split("|") if segment.strip()]
    if not segments:
        return parsed

    for segment in segments:
        if " vs " in segment and not parsed.sides:
            sides = segment.split(" vs ")
            if len(sides) == 2:
                parsed.sides = [
                    [name.strip() for name in side.split("/") if name.strip()]
                    for side in sides
                ]
        elif segment.upper() != "FULL MATCH":
            tokens = segment.split()
            # A category segment is short and starts with a discipline code.
            if tokens and tokens[0].upper() in ("MS", "WS", "MD", "WD", "XD") \
                    and len(tokens) <= 3:
                parsed.category = segment
    # The event is the last segment that is neither the sides nor the category.
    for segment in reversed(segments):
        if " vs " in segment or segment == parsed.category:
            continue
        if segment.upper() == "FULL MATCH":
            continue
        parsed.event = segment.lstrip("#").strip()
        break
    return parsed


def fetch_title(url: str) -> dict:
    request = urllib.request.Request(
        OEMBED.format(url=urllib.parse.quote(url, safe="")),
        headers={"User-Agent": "tt-platform provenance fetch"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true",
                        help="rewrite titles that are no longer placeholders")
    arguments = parser.parse_args()

    import psycopg
    from dotenv import load_dotenv

    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    dsn = os.environ["DATABASE_URL"]

    with psycopg.connect(dsn) as conn:
        rows = conn.execute(
            """
            select m.id, m.title, v.manifest_key, v.source_url, v.created_by
              from matches m
              join videos v on v.match_id = m.id
             where v.source_url is not null
             group by m.id, m.title, v.manifest_key, v.source_url, v.created_by
             order by v.manifest_key
            """
        ).fetchall()

        seen: set[str] = set()
        for match_id, current_title, manifest_key, source_url, owner in rows:
            if manifest_key in seen:
                continue
            seen.add(manifest_key)

            placeholder = current_title == f"TTHQ {manifest_key}"
            if not placeholder and not arguments.force:
                print(f"{manifest_key}: title already set, skipping "
                      f"({current_title!r})")
                continue

            data = fetch_title(source_url)
            parsed = parse_wtt_title(data["title"])
            names = [name for side in parsed.sides for name in side]

            print(f"{manifest_key}: {parsed.raw!r}")
            print(f"  event: {parsed.event!r}  category: {parsed.category!r}")
            print(f"  players: {names}")
            if arguments.dry_run:
                continue

            with conn.cursor() as cur:
                cur.execute(
                    "update matches set title = %s, event_name = %s "
                    "where id = %s",
                    (parsed.raw, parsed.event, match_id),
                )
                for name in names:
                    # Deduplicated case insensitively: source 01 spells
                    # "FAN Zhendong" and source 301 "Fan Zhendong", and two
                    # rows for one human is a wrong count. First spelling
                    # encountered wins; folding case claims no new fact.
                    cur.execute(
                        """
                        insert into players (full_name, created_by)
                        select %s, %s
                         where not exists (
                           select 1 from players
                            where lower(full_name) = lower(%s)
                              and created_by = %s)
                        """,
                        (name, owner, name, owner),
                    )
            conn.commit()
        print("done" + (" (dry run, nothing written)" if arguments.dry_run else ""))


if __name__ == "__main__":
    main()
