"""Three annotations of the same footage, compared pairwise.

    python scripts/annotation_agreement.py
    python scripts/annotation_agreement.py --window 120

**The question this answers.** Phase 4 measured the segmenter's boundaries as
displaced from the frozen labels: starts early, ends late. A displacement between
two annotations says nothing on its own about which one moved. This asks the
question the pair cannot: **is the labeler the outlier, or is the segmenter?**

Three annotations of the same frames exist and only one of them is a model.

1. this project's frozen label set, 200 rally boundaries
2. TTHQ's 24 boundaries past the head clips, annotated by someone else entirely
   and loaded with `origin = 'external'`
3. the segmenter's produced spans, 476 boundaries inside the examined extents

Comparing all three pairwise separates a fact about the labeler from a fact about
the model. If two human annotations agree with each other and the model differs
from both, the model is the outlier. If the model and one human agree and the
other human differs from both, that human's protocol is the different one.

**This is not `scripts/tthq_agreement.py` and does not replace it.** That script
is the Phase 3 check on the labeler, ours against TTHQ, with no model involved,
and it produced the published Phase 3 agreement figures. This is a Phase 4
analysis, because two of the three annotations here are the segmenter's output.

**The window is deliberately wide and the medians are what to read.** Pairing is
nearest first and one to one, the same rule Phase 4 uses, but at a window far
looser than the seeded 0.6 s so that the offset distribution is **uncensored**.
That matters: a median computed only over pairs inside 0.6 s is clipped by the
tolerance and pulled toward zero, which understates a real displacement. The cost
is that on a source where the segmenter merges rallies, a wide window pairs
boundaries that are not the same event at all, and the **ranges become
meaningless** even though the medians stay informative. Video 03 is that source.
Read the medians; treat any range past a hundred frames as the window talking.

**This writes nothing.** 24 external boundaries is far below the seeded gate of
100 and no rate belongs here. It is a check on an interpretation, not a
measurement.
"""

from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path
from typing import Optional, Sequence

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import psycopg  # noqa: E402

from src.db import require_database_url  # noqa: E402
from src.eval.harness import Boundary, match_boundaries  # noqa: E402
from src.eval.phase4 import EXAMINED_EXTENTS, load_inputs  # noqa: E402

# Wide enough that the seeded 0.6 s tolerance is not silently inherited here.
# See the module docstring: this is an uncensored description, not a gate.
DEFAULT_WINDOW = 250


def load_external_boundaries(conn) -> tuple[Boundary, ...]:
    """TTHQ's rally boundaries, or whatever external set is loaded.

    Refuses on more than one external set rather than picking. Two external
    annotations would be two different answers to "who else marked this", and
    silently choosing one makes the comparison unreproducible.
    """
    with conn.cursor() as cur:
        cur.execute(
            "select id, name from label_sets "
            "where origin = 'external' and target = 'rally_boundary'"
        )
        found = cur.fetchall()
        if len(found) != 1:
            raise RuntimeError(
                f"{len(found)} external rally_boundary label sets exist; this "
                "compares against exactly one. Load TTHQ's with "
                "scripts/load_tthq_boundaries.py"
            )
        set_id, name = found[0]

        cur.execute(
            """
            select v.source_ref, l.frame_idx, l.payload->>'kind'
              from labels l join videos v on v.id = l.video_id
             where l.label_set_id = %s and l.frame_idx is not null
             order by v.source_ref, l.frame_idx
            """,
            (set_id,),
        )
        rows = cur.fetchall()

    boundaries = tuple(
        Boundary(source_ref, frame_idx, kind)
        for source_ref, frame_idx, kind in rows
        if source_ref in EXAMINED_EXTENTS
    )
    if not boundaries:
        raise RuntimeError(f"external label set {name!r} has no usable boundaries")
    return boundaries


def offsets_between(
    reference: Sequence[Boundary],
    other: Sequence[Boundary],
    window: int,
    kind: str,
    source_ref: Optional[str] = None,
) -> list[int]:
    """Signed offsets, `other` minus `reference`, for one kind.

    Same pairing rule as Phase 4 and a different window. Positive means `other`
    is later. Returns an empty list when either side has nothing here, which is
    the honest answer for a source TTHQ never annotated.
    """
    def keep(b: Boundary) -> bool:
        return b.kind == kind and (source_ref is None or b.source_ref == source_ref)

    left = [b for b in reference if keep(b)]
    right = [b for b in other if keep(b)]
    if not left or not right:
        return []

    sources = {b.source_ref for b in left} | {b.source_ref for b in right}
    matching = match_boundaries(left, right, {s: window for s in sources})
    return [m.offset_frames for m in matching.matches]


def _line(label: str, values: Sequence[int], fps: Optional[float] = None) -> None:
    if not values:
        print(f"  {label:<32} no overlap")
        return
    ordered = sorted(values)
    median = statistics.median(ordered)
    ms = f"{median / fps * 1000:>8.0f} ms" if fps else ""
    suspect = " <- range is the window, not the data" if (
        max(abs(ordered[0]), abs(ordered[-1])) > 100
    ) else ""
    print(
        f"  {label:<32} n={len(ordered):<4} median {median:>7.1f} fr"
        f"   range {ordered[0]:>5} to {ordered[-1]:<5}{ms}{suspect}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--window", type=int, default=DEFAULT_WINDOW,
        help=f"frames within which two boundaries of the same kind are treated "
             f"as the same event. Wide on purpose, so the offsets are "
             f"uncensored (default {DEFAULT_WINDOW})",
    )
    args = parser.parse_args()

    with psycopg.connect(require_database_url()) as conn:
        inputs = load_inputs(conn)
        external = load_external_boundaries(conn)

    ours = list(inputs.labeled)
    produced = list(inputs.produced)
    covered = sorted({b.source_ref for b in external})

    print(f"ours     : {len(ours)} rally boundaries, frozen "
          f"{inputs.label_set_frozen_at}")
    print(f"external : {len(external)} boundaries, covering {covered}")
    print(f"segmenter: {len(produced)} boundaries inside the examined extents")
    print(f"window   : {args.window} frames, uncensored on purpose\n")

    for kind in ("start", "end"):
        print(f"=== {kind.upper()}S, other minus ours unless stated ===")

        print(" A. external minus ours. Two humans, no model. This is the row")
        print("    that says whether the labeler is the outlier.")
        _line("pooled", offsets_between(ours, external, args.window, kind))
        for ref in covered:
            _line(f"  {ref}", offsets_between(ours, external, args.window, kind, ref),
                  inputs.videos[ref].fps)

        print(" B. segmenter minus ours.")
        _line("pooled", offsets_between(ours, produced, args.window, kind))
        for ref in sorted(EXAMINED_EXTENTS):
            _line(f"  {ref}", offsets_between(ours, produced, args.window, kind, ref),
                  inputs.videos[ref].fps)

        print(" C. segmenter minus external. Neither side is ours, so this is")
        print("    the comparison our protocol cannot influence.")
        _line("pooled", offsets_between(external, produced, args.window, kind))
        for ref in covered:
            _line(f"  {ref}",
                  offsets_between(external, produced, args.window, kind, ref),
                  inputs.videos[ref].fps)
        print()

    print("""Reading it. Row A is the control: both human protocols mark a start at the
racket contact, so a start median near zero there means the labeler applied the
protocol the way an independent team did. Row C is the one row our own protocol
cannot move. If A is near zero and B and C are both far from zero and agree with
each other, the segmenter is the outlier. If C is near zero while A and B are
not, our protocol is the different one and the model agrees with the other human.

No eval_runs row is written and none should be.""")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
