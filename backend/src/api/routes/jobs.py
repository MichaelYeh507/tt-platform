"""The job queue and the players, both read only.

Two surfaces that share a module because both are small and neither creates
anything. Enqueueing a job is a worker concern and spec section 7 puts it on
`POST /videos/{id}/jobs`, which is not built and is deliberately not stubbed
here: a route that accepts a job and drops it is worse than no route.

**No rate is returned.** Counts of succeeded and failed jobs are counts. The
moment one is divided by the other it becomes a reliability claim and needs a
denominator, an interval and a gate, none of which is seeded for it.
"""

from __future__ import annotations

from typing import Optional

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query

from src.api.deps import db_cursor
from src.api.schemas import JobsViewOut, MatchOut, PlayerDetailOut, PlayerOut
from src.api.services import jobs_view

router = APIRouter(tags=["operations"])


@router.get("/jobs", response_model=JobsViewOut)
def list_jobs(
    limit: int = Query(default=200, ge=1, le=1000),
    status: Optional[str] = Query(
        default=None, description="queued, running, succeeded or failed"
    ),
    cur: psycopg.Cursor = Depends(db_cursor),
) -> JobsViewOut:
    """The queue, newest first, with per kind totals over the whole table.

    The totals are not computed over the returned page, so narrowing `limit` or
    filtering by `status` cannot change a total a reader is shown.
    """
    return JobsViewOut.model_validate(
        jobs_view.list_jobs(cur, limit=limit, status=status)
    )


@router.get("/players", response_model=list[PlayerOut])
def list_players(cur: psycopg.Cursor = Depends(db_cursor)) -> list:
    """Players named by the source videos' own titles.

    Names and match links are derived provenance, never inference: the
    documented decision chain is in `scripts/derive_match_titles.py` and
    `scripts/link_players.py`. `player_near` and `player_far` stay null
    because a title carries no spatial fact.
    """
    return [PlayerOut.model_validate(p) for p in jobs_view.list_players(cur)]


@router.get("/players/{player_id}", response_model=PlayerDetailOut)
def get_player(
    player_id: str, cur: psycopg.Cursor = Depends(db_cursor)
) -> PlayerDetailOut:
    """One player and the matches whose source titles name them.

    404 for absent and for someone else's alike: RLS filters the lookup, and
    distinguishing the two would make this an oracle for which players exist.
    """
    detail = jobs_view.player_detail(cur, player_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="no such player")
    return PlayerDetailOut(
        player=PlayerOut.model_validate(detail.player),
        matches=[MatchOut.model_validate(m) for m in detail.matches],
    )
