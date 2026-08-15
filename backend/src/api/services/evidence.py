"""Reading `eval_runs` out to a surface, under the gate.

This is where hard rule 1 is decided. Every number the dashboard can display
comes through here and leaves as exactly one of two shapes, measured or gated,
and there is no path that returns a bare value.

The rule that does the work is not "is there a row". It is **is the row's
denominator at or above the seeded threshold**. Those are different questions
and the difference is the whole point:

    rally_boundary_recall, pooled       denominator 200   gate 100   measured
    rally_boundary_recall, source 03    denominator  80   gate 100   GATED

Both rows exist and both were computed honestly. The second one is a real number
with a real Wilson interval sitting in the table, and it is still not allowed
onto a card, because 80 boundaries from the source the segmenter handles worst is
exactly the stratum somebody would quote. NEXT-SESSION puts it as: per source and
per kind rows exist and every one is below the gate of 100, that is the gate
working, do not surface a stratum by bypassing it.

So a stratum below its gate degrades to the gated shape carrying its own count,
which is both honest and useful: it says how far the stratum is from being
sayable rather than pretending it does not exist.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional

import psycopg

from src.api.services.gates import TARGET_BY_GATE

# Everything a claim needs to be checked, in the order the row stores it.
_EVAL_COLUMNS = (
    "metric, stratum, numerator, denominator, eligible_n, point_est, "
    "ci_low, ci_high, ci_method, frame_set_id, label_set_id, run_at, config"
)


@dataclass(frozen=True)
class Gate:
    """A seeded threshold, read from `claim_gates` rather than written here."""

    metric: str
    min_n: int
    rationale: str


def load_gates(cur: psycopg.Cursor) -> dict[str, Gate]:
    cur.execute("select metric, min_n, rationale from claim_gates")
    return {
        metric: Gate(metric=metric, min_n=min_n, rationale=rationale)
        for metric, min_n, rationale in cur.fetchall()
    }


def _as_float(value: Optional[Decimal]) -> Optional[float]:
    """psycopg returns `numeric` as Decimal, which is not JSON serialisable.

    Converting at the boundary rather than changing the column type: the
    database is right to store these as exact decimals, and the loss only
    matters at a precision no interval here is quoted to.
    """
    return None if value is None else float(value)


@dataclass(frozen=True)
class MeasuredClaim:
    metric: str
    stratum: Optional[str]
    numerator: Optional[int]
    denominator: int
    eligible_n: Optional[int]
    point_est: float
    ci_low: float
    ci_high: float
    ci_method: str
    unit: str
    frame_set_id: str
    label_set_id: Optional[str]
    run_at: datetime
    config: dict

    kind: str = "measured"


@dataclass(frozen=True)
class GatedClaim:
    metric: str
    stratum: Optional[str]
    have: int
    need: int
    rationale: str

    kind: str = "gated"


Claim = MeasuredClaim | GatedClaim


def _row_to_measured(row) -> MeasuredClaim:
    config = row[12] or {}
    return MeasuredClaim(
        metric=row[0],
        stratum=row[1],
        numerator=row[2],
        denominator=row[3],
        eligible_n=row[4],
        point_est=_as_float(row[5]),
        ci_low=_as_float(row[6]),
        ci_high=_as_float(row[7]),
        ci_method=row[8],
        # The unit lives in config because that is where phase4.py writes it.
        # Defaulting to proportion would be the 1200 percent bug with extra
        # steps, so an absent unit is an absent unit and the frontend refuses it.
        unit=config.get("unit", "unknown"),
        frame_set_id=str(row[9]),
        label_set_id=str(row[10]) if row[10] else None,
        run_at=row[11],
        config=config,
    )


def _labels_available(cur: psycopg.Cursor, metric: str) -> int:
    """How many labels exist that could move this gate.

    Counts non-replay labels across every set whose target maps to the metric.
    A replay is the same point again from a different camera, so it cannot move
    a gate named for rallies, and the labeling surface excludes it from `have`
    for the same reason. Counting it would let a threshold be reached with
    footage that is not what the gate is about.
    """
    target = TARGET_BY_GATE.get(metric)
    if target is None:
        return 0
    cur.execute(
        """
        select count(*)
          from labels l
          join label_sets s on s.id = l.label_set_id
         where s.target = %s
           and not coalesce((l.payload->>'replay')::boolean, false)
        """,
        (target,),
    )
    row = cur.fetchone()
    return row[0] if row else 0


def gated_for(cur: psycopg.Cursor, gate: Gate, stratum: Optional[str] = None,
              have: Optional[int] = None) -> GatedClaim:
    """The gated shape for a metric, with a real count in `have`.

    `have` is passed in when a row exists and fell short, because then the
    honest count is that row's own denominator rather than the corpus wide label
    total. A stratum with 80 boundaries is 80 of 100, not 200 of 100.
    """
    return GatedClaim(
        metric=gate.metric,
        stratum=stratum,
        have=_labels_available(cur, gate.metric) if have is None else have,
        need=gate.min_n,
        rationale=gate.rationale,
    )


def claim_for_row(cur: psycopg.Cursor, row, gates: dict[str, Gate]) -> Claim:
    """One eval_runs row, gated.

    A metric with no seeded gate is returned measured. That is not a loophole:
    `claim_gates` is the list of things this project promised to gate, and a
    reproduction figure like `pck_2px` is checked against a published number
    rather than against a threshold of our own. Adding a gate for one now would
    be seeding a threshold after seeing the number, which hard rule 3 forbids.
    """
    measured = _row_to_measured(row)
    gate = gates.get(measured.metric)
    if gate is None:
        return measured
    if measured.denominator < gate.min_n:
        return gated_for(cur, gate, stratum=measured.stratum,
                         have=measured.denominator)
    return measured


def pooled_claims(cur: psycopg.Cursor) -> list[Claim]:
    """One claim per seeded gate, for the headline cards.

    Every gate appears, including the three with no labels behind them at all.
    `bounce_placement_rate`, `stroke_side_accuracy` and `ball_detection_rate`
    are gated by construction as of 2026-08-14, and they render as gated rather
    than being left out: a surface that silently omits what it has not measured
    is indistinguishable from one that never intended to measure it.
    """
    gates = load_gates(cur)
    cur.execute(
        f"""
        select distinct on (metric) {_EVAL_COLUMNS}
          from eval_runs
         where stratum is null
         order by metric, run_at desc
        """
    )
    rows = {row[0]: row for row in cur.fetchall()}

    claims: list[Claim] = []
    for metric in sorted(gates):
        row = rows.get(metric)
        claims.append(
            claim_for_row(cur, row, gates) if row is not None
            else gated_for(cur, gates[metric])
        )
    return claims


def all_claims(cur: psycopg.Cursor, metric: Optional[str] = None) -> list[Claim]:
    """Every row in `eval_runs`, gated individually. The evidence surface.

    Ordered so the pooled row of each metric leads its strata, because that is
    the order the page reads in: the claim, then what it decomposes into.
    """
    gates = load_gates(cur)
    if metric:
        cur.execute(
            f"select {_EVAL_COLUMNS} from eval_runs where metric = %s "
            "order by metric, stratum nulls first, run_at desc",
            (metric,),
        )
    else:
        cur.execute(
            f"select {_EVAL_COLUMNS} from eval_runs "
            "order by metric, stratum nulls first, run_at desc"
        )
    return [claim_for_row(cur, row, gates) for row in cur.fetchall()]
