"""The evidence surface: every number in the system, with what it was computed over.

Spec section 9 calls this the differentiating surface, and it is the route hard
rule 1 exists for. Nothing here can return a rate that is not either an
`eval_runs` row above its seeded threshold or the gated shape. The decision is
made in `services/evidence.py` and this module only chooses which rows to ask
for, so there is one place to read to know what the API is allowed to say.

**Requires a signed in caller, decided 2026-08-14.** `0002_rls.sql` gives
`eval_runs`, `claim_gates`, `frame_sets` and `frame_set_members` a select policy
of `auth.role() = 'authenticated'` and gives anon none, so an anonymous read
returns **zero rows rather than an error**: the table grant is there and only the
policy is missing. Serving this to anon would render an empty evidence page that
looks exactly like a project with no measurements, which is the worst failure
available to this particular surface. It uses `db_cursor` and 401s instead.

Spec section 13's Phase 5 exit condition asked that a **stranger** load a match
and see gated analytics, and it has been restated to a **signed in stranger**
rather than met by opening the tables. Granting anon select here is nearly
costless on its own, but a match also needs `matches`, `videos`, `rallies`,
`bounces` and `trajectories`, all owner scoped, so the small change would not
have reached the condition. Recorded with its cost in `PROJECT-STATE.md` under
"Decisions overruled".
"""

from __future__ import annotations

from typing import Optional

import psycopg
from fastapi import APIRouter, Depends, Query

from src.api.deps import db_cursor
from src.api.schemas import ClaimOut
from src.api.services import evidence

router = APIRouter(prefix="/evidence", tags=["evidence"])


@router.get("/claims", response_model=list[ClaimOut])
def list_claims(
    metric: Optional[str] = Query(
        default=None, description="one metric, or every metric when absent"
    ),
    cur: psycopg.Cursor = Depends(db_cursor),
) -> list:
    """Every row in `eval_runs`, each one gated on its own denominator.

    A stratum below its gate comes back gated carrying its own count rather than
    being dropped. Dropping it would make the page look like the strata do not
    exist; bypassing the gate would publish a rate from 80 boundaries. Neither
    is what the gate is for.
    """
    return evidence.all_claims(cur, metric=metric)


@router.get("/headline", response_model=list[ClaimOut])
def headline_claims(cur: psycopg.Cursor = Depends(db_cursor)) -> list:
    """One claim per seeded gate, pooled, for the cards at the top of a page.

    Every seeded gate appears, including the three that have nothing behind
    them. As of 2026-08-14 that is two measured and three gated, and the three
    gated ones are the honest state of this project rather than a gap in it.
    """
    return evidence.pooled_claims(cur)
