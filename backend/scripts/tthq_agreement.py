"""Compare a label set against TTHQ's own boundaries, and measure the offset.

    python scripts/tthq_agreement.py --label-set <uuid>
    python scripts/tthq_agreement.py --label-set <uuid> --window 60

**What this is for.** Nothing else in Phase 3 checks the labeler. Throughput is
self reported and the labels are their own ground truth, so a systematic
misreading of the protocol would be invisible. TTHQ annotated 24 boundaries past
the head clips, and this compares them against ours on the frames where both
exist.

**This project marks a start at the same place TTHQ does**, the racket contact
that serves the ball into play, decided 2026-08-13. So the offset here should sit
near zero and the check is a genuine agreement check rather than a measurement of
two different definitions. Three things worth reading in it:

- the **median** offset, which should be near zero. A median far from zero means
  one side is applying a different definition rather than applying the same one
  badly, and the size of it says which: about 18 frames at 50 fps is a toss, and
  would mean somebody marked the release instead of the strike;
- the **spread**, which is the more interesting number, because it is what says
  whether either annotator was consistent. A tight spread around a nonzero median
  is a definitional difference; a wide spread is carelessness;
- the **unmatched** counts, which are boundaries one side has and the other does
  not, and those are the real disagreements.

Never one number. Spec section 11 asks for median and range everywhere, and an
offset quoted as a single figure would hide exactly the variation that says
whether the labeling was consistent.

This writes nothing. It is a check, not a measurement that lands in `eval_runs`:
24 boundaries is far below the seeded gate of 100 and no rate belongs here.
"""

from __future__ import annotations

import argparse
import statistics
import sys
from collections import defaultdict
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from src.db import _load_dotenv_once, connect  # noqa: E402

_load_dotenv_once()


def load_labels(cur, label_set_id: str) -> dict[tuple[str, str], list[int]]:
    """`(source_ref, kind) -> sorted frames` for one label set."""
    cur.execute(
        """
        select v.source_ref, l.payload->>'kind', l.frame_idx
          from labels l join videos v on v.id = l.video_id
         where l.label_set_id = %s and l.frame_idx is not null
         order by v.source_ref, l.frame_idx
        """,
        (label_set_id,),
    )
    out: dict[tuple[str, str], list[int]] = defaultdict(list)
    for ref, kind, frame in cur.fetchall():
        out[(ref, kind)].append(frame)
    return out


def describe(name: str, values: list[int]) -> None:
    if not values:
        print(f"  {name:<22} none")
        return
    ordered = sorted(values)
    print(
        f"  {name:<22} n={len(ordered):<4} median {statistics.median(ordered):>6.1f}"
        f"   range {ordered[0]} to {ordered[-1]}"
        + (f"   p10 {ordered[int(0.1*(len(ordered)-1))]}"
           f"  p90 {ordered[int(0.9*(len(ordered)-1))]}" if len(ordered) >= 10 else "")
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label-set", required=True, help="the internal set's uuid")
    parser.add_argument(
        "--external", help="the TTHQ set's uuid. Defaults to the only external "
                           "rally_boundary set when there is exactly one",
    )
    parser.add_argument(
        "--window", type=int, default=60,
        help="frames within which two boundaries of the same kind are treated "
             "as the same event. Deliberately generous, because this is an "
             "agreement check rather than a recall: the Phase 4 match tolerance "
             "is a separate and still unseeded decision and must not be "
             "inherited from here (default 60)",
    )
    args = parser.parse_args()

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, name, origin, frozen_at from label_sets where id = %s",
                (args.label_set,),
            )
            mine = cur.fetchone()
            if mine is None:
                raise SystemExit(f"no label set {args.label_set}")
            if mine[2] != "internal":
                raise SystemExit(
                    f"{args.label_set} has origin {mine[2]!r}. This compares an "
                    "internal set against the external one, not the reverse."
                )

            if args.external:
                external_id = args.external
            else:
                cur.execute(
                    "select id from label_sets where origin = 'external' "
                    "and target = 'rally_boundary'"
                )
                found = cur.fetchall()
                if len(found) != 1:
                    raise SystemExit(
                        f"{len(found)} external rally_boundary sets exist; pass "
                        "--external. Load TTHQ's with "
                        "scripts/load_tthq_boundaries.py."
                    )
                external_id = found[0][0]

            ours = load_labels(cur, args.label_set)
            theirs = load_labels(cur, str(external_id))

    print(f"ours   : {mine[1]}  ({'frozen' if mine[3] else 'open'})")
    print(f"theirs : TTHQ, {external_id}")
    print(f"window : {args.window} frames\n")

    offsets: dict[str, list[int]] = {"start": [], "end": []}
    unmatched_ours = unmatched_theirs = 0
    per_source: dict[str, list[int]] = defaultdict(list)

    for kind in ("start", "end"):
        for (ref, k), their_frames in theirs.items():
            if k != kind:
                continue
            our_frames = list(ours.get((ref, kind), []))
            for their in their_frames:
                # Nearest of ours to theirs, consumed so two of theirs cannot
                # both claim the same one of ours.
                candidates = [f for f in our_frames if abs(f - their) <= args.window]
                if not candidates:
                    unmatched_theirs += 1
                    continue
                nearest = min(candidates, key=lambda f: abs(f - their))
                our_frames.remove(nearest)
                # Positive means ours is later than theirs. Both mark the
                # racket contact, so a start should come out near zero.
                offsets[kind].append(nearest - their)
                per_source[ref].append(nearest - their)
            unmatched_ours += len(our_frames)

    print("offset of our boundary minus theirs, in frames")
    print("  both mark the racket contact, so this should sit near zero")
    describe("start", offsets["start"])
    describe("end", offsets["end"])

    print("\nunmatched")
    print(f"  theirs with no match  {unmatched_theirs}")
    print(f"  ours with no match    {unmatched_ours}")

    if per_source:
        print("\nper source, start and end pooled")
        for ref in sorted(per_source):
            describe(ref, per_source[ref])

    starts = offsets["start"]
    if starts:
        median = statistics.median(starts)
        spread = max(starts) - min(starts)
        print(f"""
Reading it. Both definitions mark the racket contact, so a median near zero is
what agreement looks like. A median near minus 18 at 50 fps, or minus 11 at 30,
is the flight time of a legal 16 cm toss and would mean the release was marked
instead of the strike. The spread is what says whether either annotator was
consistent: tight around a nonzero median is a definitional difference, wide is
carelessness.

Measured here: start median {median:.1f} frames, spread {spread} frames, n={len(starts)}.""")

    print("""
No eval_runs row is written and none should be. 24 boundaries is far below the
seeded gate of 100 for rally_boundary_recall, and this is an agreement check on
the labeler rather than a measurement of the segmenter.""")
    return 0


if __name__ == "__main__":
    sys.exit(main())
