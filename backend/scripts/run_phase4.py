"""Phase 4: the two rally boundary rates, with their intervals, into `eval_runs`.

    python scripts/run_phase4.py --dry-run     # match and print, write nothing
    python scripts/run_phase4.py               # the same, then write the rows

**What it does, in order.** Reads the frozen label set and the produced
`rallies` rows for the five examined extents; matches them under the tolerance
seeded on 2026-08-13; prints every count with its denominator; then creates and
freezes the evaluation frame set and writes one `eval_runs` row per metric per
stratum.

**Nothing here chooses anything.** The tolerance, the gates and the extents were
all fixed before any of these numbers existed, and this script has no flag that
changes them. `--dry-run` exists so the shape of the inputs can be checked
without leaving a half written measurement behind, not so the output can be
inspected before deciding whether to keep it.

**It is not idempotent and refuses rather than becoming so.** A second run finds
the frame set already there and stops. Two frame sets naming the same footage,
or two sets of rows against one set, would leave a reader unable to say which
number is the measurement, and re-running is not the normal recovery: deciding
which of the two is right is.

**No GPU, no torch, no video.** Everything it reads is already a row.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import psycopg  # noqa: E402

from src.db import require_database_url  # noqa: E402
from src.eval import frame_set as frame_set_mod  # noqa: E402
from src.eval.phase4 import (  # noqa: E402
    EXAMINED_EXTENTS,
    FRAME_SET_NAME,
    Report,
    build_frame_set,
    build_report,
    extent_frame_count,
    load_inputs,
    write_eval_runs,
)


def _rule(title: str) -> None:
    print(f"\n{title}")
    print("-" * len(title))


def print_report(report: Report) -> None:
    inputs = report.inputs

    _rule("Inputs")
    print(f"label set          {inputs.label_set_id}  frozen {inputs.label_set_frozen_at}")
    print(f"rally boundaries   {len(inputs.labeled)}")
    print(f"replay marks       {len(inputs.replay_marks)}  excluded from both rates")
    print(f"ambiguous labels   {inputs.ambiguous_labels}")
    print(f"labeled spans      {len(report.spans)}")
    print(f"produced spans     {len(inputs.produced_spans)} inside the extents")
    print(f"produced boundaries {len(inputs.produced)}")
    print(f"spans excluded by the extent rule  {len(inputs.produced_outside_extent)}")
    for span in inputs.produced_outside_extent:
        first, last = EXAMINED_EXTENTS[span.source_ref]
        print(
            f"    {span.source_ref} {span.start_frame}-{span.end_frame} "
            f"outside {first}-{last}  job {span.job_id}"
        )
    print(f"spans straddling an extent edge    {len(inputs.partly_outside_extent)}")
    for span in inputs.partly_outside_extent:
        print(f"    {span.source_ref} {span.start_frame}-{span.end_frame}")
    print(f"tolerance          {inputs.tolerance_by_source}")
    print(f"extent frames      {extent_frame_count()}")

    _rule("Assignment")
    print(f"greedy nearest first  {report.greedy_size} pairs")
    print(f"maximum matching      {report.optimal_size} pairs")
    if report.greedy_size != report.optimal_size:
        print(
            "  the seeded rule matched fewer pairs than an optimal assignment "
            "would have. The published numbers are the seeded rule's; this gap "
            "is the cost of fixing the rule in advance and belongs in the record"
        )
    else:
        print("  the two agree, so the seeded rule cost nothing on this data")

    _rule("Rates")
    header = f"{'stratum':<22}{'recall':>26}{'precision':>26}"
    print(header)
    for stratum in report.strata:
        m = stratum.matching
        name = stratum.name or "pooled"
        recall = f"{m.n_matched}/{m.n_labeled}" if m.n_labeled else "-"
        precision = f"{m.n_matched}/{m.n_produced}" if m.n_produced else "-"
        if m.n_labeled:
            recall += f" = {m.n_matched / m.n_labeled:.3f}"
        if m.n_produced:
            precision += f" = {m.n_matched / m.n_produced:.3f}"
        print(f"{name:<22}{recall:>26}{precision:>26}")

    _rule("Per rally, hard rule 10")
    print(f"{'stratum':<22}{'both':>8}{'one':>8}{'neither':>10}{'total':>8}")
    for stratum in report.strata:
        if stratum.rollup is None:
            continue
        r = stratum.rollup
        name = stratum.name or "pooled"
        print(f"{name:<22}{r.both:>8}{r.one:>8}{r.neither:>10}{r.total:>8}")

    _rule("Boundary offset, produced minus labeled, matched pairs only")
    print(f"{'stratum':<22}{'n':>5}{'median':>9}{'ci':>16}{'range':>14}{'median ms':>11}")
    for stratum in report.strata:
        if stratum.offsets is None:
            continue
        o = stratum.offsets
        e = o.estimate
        ci = f"[{e.low:g}, {e.high:g}]" if e.has_interval else "none at n"
        ms = f"{o.median_ms:.0f}" if o.median_ms is not None else "-"
        name = stratum.name or "pooled"
        print(
            f"{name:<22}{o.n:>5}{e.point:>9.1f}{ci:>16}"
            f"{f'{o.low} to {o.high}':>14}{ms:>11}"
        )

    _rule("The 100 and 7 misses, by what was nearest")
    misses = report.misses
    print(f"labeled boundaries that matched nothing   {misses.total}")
    print(f"  a production within tolerance went elsewhere  {misses.contended}")
    print(f"  nearest same kind production within 2x tol    {misses.just_outside}")
    print(f"  nearest same kind production beyond that      {misses.far}")
    print(f"  no same kind production in that source at all {misses.nothing}")
    if misses.nearest_distances:
        d = misses.nearest_distances
        print(
            f"  nearest distance, frames: min {d[0]}, median "
            f"{d[len(d) // 2]}, max {d[-1]}"
        )

    _rule("False positives, attribution only")
    print(f"unmatched productions            {len(report.matching.unmatched_produced)}")
    print(f"  of which sit on a labeled replay {report.replay_attributed}")
    print("  a replay is not a rally, so these stay false positives and this")
    print("  count moves nothing. It is here because the replay marks were")
    print("  collected for exactly this attribution")
    print("by source:")
    for source_ref in sorted(EXAMINED_EXTENTS):
        print(f"    {source_ref:<16}{report.unmatched_produced_by_source.get(source_ref, 0)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="match and print, write no frame set and no eval_runs rows",
    )
    args = parser.parse_args()

    with psycopg.connect(require_database_url()) as conn:
        inputs = load_inputs(conn)
        report = build_report(inputs)
        print_report(report)

        if args.dry_run:
            print("\ndry run: nothing written")
            return 0

        _rule("Writing")
        frame_set_id = build_frame_set(conn, inputs)
        with conn.cursor() as cur:
            cur.execute(
                "select frame_count, digest from frame_sets where id = %s",
                (frame_set_id,),
            )
            frame_count, digest = cur.fetchone()

        # The digest is only worth having if it is the same digest a reader can
        # recompute. src/eval/frame_set.py and migration 0001 are two
        # implementations of one definition, and this is the moment they are
        # both applied to the same membership.
        members = [
            frame_set_mod.Member(source_ref, frame)
            for source_ref, (first, last) in EXAMINED_EXTENTS.items()
            for frame in range(first, last + 1)
        ]
        local_digest = frame_set_mod.digest_of(members)
        if local_digest != digest:
            raise RuntimeError(
                "the database digest and src/eval/frame_set.py disagree about "
                f"this membership: {digest} against {local_digest}. One of the "
                "two definitions has drifted and no row should be written until "
                "it is established which"
            )

        print(f"frame set {FRAME_SET_NAME!r}")
        print(f"  id     {frame_set_id}")
        print(f"  frames {frame_count}")
        print(f"  digest {digest}")
        print("  digest agrees with src/eval/frame_set.py")

        written = write_eval_runs(conn, report, frame_set_id)
        conn.commit()
        print(f"eval_runs rows written: {written}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
