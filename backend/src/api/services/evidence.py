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


@dataclass(frozen=True)
class NoIntervalClaim:
    """A row whose sample is too small for an interval to exist at all.

    Carries `n` and no point estimate. That is the whole point: `median.py`
    returns `low=None, high=None` below n = 6 rather than filling the bounds
    with the min and the max, on the stated grounds that "an interval that
    always exists is one that stops meaning anything at the sizes where it
    matters most". A point estimate with nothing around it is the same trap one
    step later, so it is not emitted.

    **This is not a seeded threshold and hard rule 3 is not in play.** The floor
    is binomial arithmetic: P(X < 1) for X ~ Binomial(n, 0.5) first falls at or
    below 0.025 at n = 6, so no rank bounds the median below that. It was
    written into `median.py` before Phase 4 ran and is not a number anyone chose
    after seeing a result.

    Four rows in the real database are this: n = 5, 4, 1 and 1, the last two
    being a "median" of a single observation.
    """

    metric: str
    stratum: Optional[str]
    n: int
    unit: str
    ci_method: str
    # Why no interval exists, in the same place a gated claim keeps its
    # rationale, so a surface can render the two states with one layout.
    rationale: str

    kind: str = "no_interval"


# Three variants, and the third is not a loosening of hard rule 1.
#
# The rule is that no rate ships without a denominator and an interval, or else
# ships in the gated shape. `NoIntervalClaim` emits no rate at all: it has no
# point estimate to quote. Adding it removes a way to publish a number rather
# than adding one, and it was added because the alternative in the code as
# written was a 500, which teaches a reader nothing.
Claim = MeasuredClaim | GatedClaim | NoIntervalClaim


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

    # Checked before the gate, because a row with no interval is not a claim
    # under either branch: it has nothing to gate and nothing to publish. Four
    # rows in the real database reach here, and before this existed they raised
    # a ValidationError on the way out and the route answered 500.
    if measured.ci_low is None or measured.ci_high is None:
        return NoIntervalClaim(
            metric=measured.metric,
            stratum=measured.stratum,
            n=measured.denominator,
            unit=measured.unit,
            ci_method=measured.ci_method,
            rationale=(
                f"no {measured.ci_method.replace('_', ' ')} interval exists at "
                f"n = {measured.denominator}"
            ),
        )

    gate = gates.get(measured.metric)
    if gate is None:
        return measured
    if measured.denominator < gate.min_n:
        return gated_for(cur, gate, stratum=measured.stratum,
                         have=measured.denominator)
    return measured


def pooled_claim_for(cur: psycopg.Cursor, metric: str,
                     gates: Optional[dict[str, Gate]] = None) -> Optional[Claim]:
    """The pooled claim for one metric, gated, or None if it has neither.

    "Neither" means no `eval_runs` row and no seeded gate, which is a metric
    this project has not promised anything about. A metric with a gate and no
    row comes back gated, which is the state of three of the five.
    """
    gates = load_gates(cur) if gates is None else gates
    cur.execute(
        f"select {_EVAL_COLUMNS} from eval_runs "
        "where metric = %s and stratum is null order by run_at desc limit 1",
        (metric,),
    )
    row = cur.fetchone()
    if row is not None:
        return claim_for_row(cur, row, gates)
    if metric in gates:
        return gated_for(cur, gates[metric])
    return None


def pooled_claims(cur: psycopg.Cursor) -> list[Claim]:
    """Every pooled number this project has, plus every gate with none.

    Deliberately **not** driven by `claim_gates` alone. Doing that omitted
    `rally_boundary_median_offset_frames`, which has no seeded gate because it
    is not a rate and the five seeded gates are all proportions. The effect was
    that one of Phase 4's three published numbers, the +12 frame median on
    n = 93, was missing from the headline of the page whose whole job is to show
    the project's numbers. Found 2026-08-14 by reading the real table rather
    than the fixtures.

    So the union of two things:

      every pooled eval_runs row     what has been measured
      every gate with no such row    what has been promised and not measured

    `bounce_placement_rate`, `stroke_side_accuracy` and `ball_detection_rate`
    are the second kind as of 2026-08-14 and render as gated rather than being
    left out. A surface that silently omits what it has not measured is
    indistinguishable from one that never intended to measure it.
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

    claims: list[Claim] = [
        claim_for_row(cur, rows[metric], gates) for metric in sorted(rows)
    ]
    claims.extend(
        gated_for(cur, gates[metric])
        for metric in sorted(gates)
        if metric not in rows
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
