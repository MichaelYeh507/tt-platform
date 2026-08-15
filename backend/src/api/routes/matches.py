"""Matches, the videos cut from them, and the rallies produced inside those.

Read only. Nothing here creates a match: the four that exist were derived from
`videos.manifest_key` by `scripts/link_matches.py`, which is where the grouping
rule is written down. A create route would need a title, a fixture and two
players from a caller, and nothing in the corpus can supply them.

**No rate is returned from this module.** Counts of rallies, bounces and
trajectories are counts, not estimates of anything, and they carry no interval
because there is nothing to be uncertain about: the pipeline produced exactly
this many rows. The moment one of them is divided by another it becomes a claim
and belongs on `/evidence` with a denominator. `/matches/{id}/analytics` is that
route and is deliberately not in this file.
"""

from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status

from src.api.deps import db_cursor
from src.api.schemas import (
    MatchDetailOut,
    MatchOut,
    RallyOut,
    VideoInMatchOut,
)
from src.api.services import matches as match_service

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("", response_model=list[MatchOut])
def list_matches(cur: psycopg.Cursor = Depends(db_cursor)) -> list:
    """Every match visible to the caller. RLS decides which."""
    return match_service.list_matches(cur)


@router.get("/{match_id}", response_model=MatchDetailOut)
def get_match(
    match_id: str, cur: psycopg.Cursor = Depends(db_cursor)
) -> MatchDetailOut:
    """One match, its videos, and every rally produced inside it.

    404 covers both "no such match" and "not yours", because RLS filters the
    lookup and distinguishing the two would turn this into an oracle for which
    matches exist.
    """
    match = match_service.get_match(cur, match_id)
    if match is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such match")

    # Validated from the service dataclasses rather than constructed from dicts.
    # `RallyOut.duration_s` is a property on the dataclass, and `from_attributes`
    # is what reads it.
    return MatchDetailOut(
        match=MatchOut.model_validate(match),
        videos=[
            VideoInMatchOut.model_validate(v)
            for v in match_service.videos_in(cur, match_id)
        ],
        rallies=[
            RallyOut.model_validate(r)
            for r in match_service.rallies_in(cur, match_id)
        ],
    )
