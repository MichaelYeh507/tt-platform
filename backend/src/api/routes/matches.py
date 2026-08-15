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
from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.api.deps import db_cursor
from src.api.schemas import (
    MatchAnalyticsOut,
    MatchDetailOut,
    MatchOut,
    RallyOut,
    TrajectorySetOut,
    VideoInMatchOut,
    claim_out,
)
from src.api.services import analytics, evidence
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
    return _detail(cur, match_id, match)


def _detail(cur, match_id, match) -> MatchDetailOut:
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


# Which claims qualify which shape on the analytics surface.
#
# Named here rather than inferred, because the correspondence is a judgement
# about what a reader needs in view and not something derivable from the tables.
# The rally boundary pair qualifies the length histogram, since a span produced
# by a segmenter with 0.465 recall is not the object a human would have marked.
# `bounce_placement_rate` qualifies the heatmap, which spec section 12 records as
# "inherits bounce accuracy; disclosed". `stroke_side_accuracy` qualifies the
# stroke split.
_ANALYTICS_METRICS = (
    "rally_boundary_recall",
    "rally_boundary_precision",
    "bounce_placement_rate",
    "stroke_side_accuracy",
)


@router.get("/{match_id}/trajectories", response_model=TrajectorySetOut)
def match_trajectories(
    match_id: str,
    limit: int = Query(default=60, ge=1, le=250),
    cur: psycopg.Cursor = Depends(db_cursor),
) -> TrajectorySetOut:
    """3D paths for this match, with the count of impossible points.

    The sub floor totals are computed over the whole match rather than over the
    returned slice, so raising or lowering `limit` cannot change the rate a
    reader is shown.
    """
    if match_service.get_match(cur, match_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such match")
    return TrajectorySetOut.model_validate(
        analytics.trajectories_in(cur, match_id, limit=limit)
    )


@router.get("/{match_id}/analytics", response_model=MatchAnalyticsOut)
def match_analytics(
    match_id: str, cur: psycopg.Cursor = Depends(db_cursor)
) -> MatchAnalyticsOut:
    """Distributions over this match, and the claims that qualify them.

    **The claims are not decoration.** Three of the four come back gated, which
    is the honest state of this project: bounce placement and stroke side have no
    labels at all, so the shapes they qualify are drawn from a pipeline whose
    accuracy is unmeasured, and a surface that showed the shapes alone would be
    asserting more than it can support.

    The distributions themselves are counts and carry their own n, so they are
    not gated. Nothing on this route divides one count by another.
    """
    if match_service.get_match(cur, match_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such match")

    gates = evidence.load_gates(cur)
    claims = [
        claim_out(claim)
        for metric in _ANALYTICS_METRICS
        if (claim := evidence.pooled_claim_for(cur, metric, gates)) is not None
    ]

    return MatchAnalyticsOut(
        match_id=match_id,
        rally_length=analytics.rally_length_distribution(cur, match_id),
        bounce_placement=analytics.bounce_heatmap(cur, match_id),
        in_flight_speed=analytics.in_flight_speed_distribution(cur, match_id),
        stroke_split=analytics.stroke_split(cur, match_id),
        claims=claims,
        # Named in the payload rather than left to the frontend to remember.
        # `in_flight_speed` has no ground truth and no seeded gate, so it is
        # neither measured nor gated and there is no claim that can qualify it.
        # Saying so in the response is what stops it being rendered as though it
        # were like the shapes beside it.
        unvalidated=["in_flight_speed"],
    )
