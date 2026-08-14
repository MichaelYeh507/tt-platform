"""Labeling throughput for a label set, reported as a distribution rather than a rate.

    python scripts/labeling_rate.py --label-set <uuid>
    python scripts/labeling_rate.py --label-set <uuid> --split-at 2026-08-13T19:12:00Z

**Why this exists.** Phase 3's exit condition asks for "200 rally boundaries
labeled at 150+/hr" and never says what counts as active labeling time. A rate
computed from `labels.labeled_at` needs an idle cut, a gap length above which the
labeler is taken to have stopped rather than slowed, and the answer moves with
it. The three cut points first reported on 2026-08-13 were computed by an inline
query that no longer exists, which is the reason this file does. Every figure in
`PROJECT-STATE.md` under "Throughput was measured" is reproducible from here.

**The rate is a step function, not a curve.** Active time changes only when the
cut crosses an actual gap, so the answer is constant between consecutive gaps and
jumps at each one. Reporting three cut points hides that: two of them can sit on
the same plateau, and one can sit in the dense part of the distribution where
every extra 30 seconds moves the number. This prints the plateaus, so a reader
can see which cuts are interchangeable and which single gap a threshold turns on.

**Replay marks cost time and do not count.** A replay span is marked with the
same start and end mechanics and is real labeling work, so it stays in the
timeline that gaps are computed over. It is not a rally boundary, so it is out of
the numerator. Mixing the two inflates the rate by 28 percent on this set.

This writes nothing. It is a check, not a measurement that lands in `eval_runs`:
labeling throughput is a fact about the tool and the labeler, not a model rate,
and no `claim_gates` row governs it.
"""

from __future__ import annotations

import argparse
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from src.db import _load_dotenv_once, connect  # noqa: E402

_load_dotenv_once()


def gaps_of(times: list[datetime]) -> list[float]:
    """Seconds between consecutive marks, in timeline order."""
    ordered = sorted(times)
    return [(ordered[i] - ordered[i - 1]).total_seconds()
            for i in range(1, len(ordered))]


def active_seconds(gaps: list[float], cut_s: float) -> float:
    """Time attributed to labeling: every gap at or below the cut.

    A gap longer than the cut is the labeler stopping, so it is dropped whole
    rather than truncated to the cut. Truncating would credit the session with
    time nobody spent labeling, which is the more flattering of the two and the
    harder to defend.
    """
    return sum(g for g in gaps if g <= cut_s)


def rate_per_hour(n: int, active_s: float) -> float:
    """Boundaries per hour. Raises on zero active time rather than returning inf."""
    if active_s <= 0:
        raise ValueError("no active time, so no rate exists")
    return n / (active_s / 3600.0)


def plateaus(gaps: list[float], floor_s: float = 60.0) -> list[tuple[float, float]]:
    """Cut intervals over which the answer does not change, as [lo, hi) in seconds.

    Active time is constant for any cut between two consecutive distinct gaps, so
    these are the intervals a cut can be moved within without moving the number.
    Only gaps above `floor_s` are considered, because below a minute the
    distribution is dense and every plateau is a fraction of a second wide.
    """
    big = sorted({g for g in gaps if g > floor_s})
    if not big:
        return [(floor_s, float("inf"))]
    edges = [floor_s] + big
    return [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)] + \
           [(edges[-1], float("inf"))]


def natural_break(gaps: list[float], floor_s: float = 60.0) -> tuple[float, float, float]:
    """The largest ratio between consecutive gaps above the floor.

    Returns `(lower, upper, ratio)`. This is where the distribution separates
    into working pauses and stopping, if it separates at all. It is descriptive:
    a distribution with no break returns the largest of several small ratios and
    the caller has to read the whole list to see that.
    """
    big = sorted(g for g in gaps if g > floor_s)
    if len(big) < 2:
        raise ValueError("fewer than two gaps above the floor, so no break exists")
    lo, hi, best = big[0], big[1], big[1] / big[0]
    for a, b in zip(big, big[1:]):
        if b / a > best:
            lo, hi, best = a, b, b / a
    return lo, hi, best


def parse_when(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def load(cur, label_set_id: str) -> list[tuple[datetime, bool]]:
    cur.execute(
        """
        select l.labeled_at,
               coalesce((l.payload->>'replay')::boolean, false) as is_replay
          from labels l
         where l.label_set_id = %s
         order by l.labeled_at
        """,
        (label_set_id,),
    )
    return [(row[0], row[1]) for row in cur.fetchall()]


def report(name: str, marks: list[tuple[datetime, bool]], cuts: list[float]) -> None:
    if len(marks) < 2:
        print(f"\n=== {name}: {len(marks)} marks, not enough for a gap ===")
        return
    times = [m[0] for m in marks]
    n_boundary = sum(1 for m in marks if not m[1])
    gaps = gaps_of(times)
    ordered = sorted(gaps)
    wall = (max(times) - min(times)).total_seconds() / 60.0

    print(f"\n=== {name} ===")
    print(f"  {len(marks)} marks, {n_boundary} rally boundaries, "
          f"{len(marks) - n_boundary} replay marks")
    print(f"  {min(times).isoformat()} .. {max(times).isoformat()}")
    print(f"  wall clock {wall:.1f} min")
    print(f"  gap median {statistics.median(ordered):.1f} s, "
          f"p90 {ordered[int(0.90 * (len(ordered) - 1))]:.1f} s, "
          f"max {ordered[-1] / 60:.1f} min")

    big = [g for g in ordered if g > 60]
    print(f"  gaps over 60 s, ascending, in minutes ({len(big)} of {len(gaps)}):")
    print("   ", "  ".join(f"{g / 60:.1f}" for g in big) if big else "    none")
    if len(big) >= 2:
        lo, hi, ratio = natural_break(gaps)
        print(f"  largest jump: {lo / 60:.1f} min to {hi / 60:.1f} min, {ratio:.1f}x")

    print("  rate against idle cut:")
    for cut_min in cuts:
        active = active_seconds(gaps, cut_min * 60)
        dropped = sum(1 for g in gaps if g > cut_min * 60)
        rate = rate_per_hour(n_boundary, active)
        print(f"    {cut_min:>6g} min : active {active / 60:>6.1f} min, "
              f"{dropped:>2} gaps dropped, {rate:>6.1f} boundaries/hr")

    print("  plateaus, cut intervals over which the answer does not move:")
    for lo, hi in plateaus(gaps):
        mid = lo + 1.0 if hi == float("inf") else (lo + hi) / 2.0
        active = active_seconds(gaps, mid)
        rate = rate_per_hour(n_boundary, active)
        hi_s = "inf" if hi == float("inf") else f"{hi / 60:.1f}"
        print(f"    cut in [{lo / 60:>5.1f}, {hi_s:>5}) min : "
              f"active {active / 60:>6.1f} min, {rate:>6.1f} boundaries/hr")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label-set", required=True, help="the set's uuid")
    parser.add_argument(
        "--split-at",
        help="ISO timestamp. Reports the halves either side of it as well as the "
             "whole, for a session whose tool changed partway through",
    )
    parser.add_argument(
        "--cuts", default="1,2,3,4,5,6,7,10,15,20,30",
        help="idle cuts in minutes, comma separated",
    )
    args = parser.parse_args()
    cuts = [float(c) for c in args.cuts.split(",")]

    with connect() as conn, conn.cursor() as cur:
        marks = load(cur, args.label_set)
    if not marks:
        print("no labels in that set")
        return 1

    if args.split_at:
        when = parse_when(args.split_at)
        report(f"BEFORE {when.isoformat()}", [m for m in marks if m[0] < when], cuts)
        report(f"AFTER {when.isoformat()}", [m for m in marks if m[0] >= when], cuts)
    report("WHOLE SESSION", marks, cuts)

    print("\nNo single figure is the throughput. Any rate quoted from this run "
          "carries its idle cut, and a cut inside a plateau above is "
          "interchangeable with every other cut in the same plateau.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
