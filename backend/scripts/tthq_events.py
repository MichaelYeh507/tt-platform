"""Count rally events in the TTHQ annotations, and pair them.

Three numbers in `docs/PROJECT-STATE.md` come from here: how many `Begin` and
`End` events the annotated corpus holds, how many of them pair into a rally
span, and which videos the unpaired ones are in. They are reported per video as
well as in total, because a total hides that the shortfall is concentrated.

Two things this does that a `grep -c` does not.

  * It excludes `old_*_events.csv`. The annotation directory carries
    `old_10_cut_events.csv`, a superseded copy of video 10. Globbing
    `*_events.csv` counts it, which invents one rally and double counts another.

  * It matches the event name exactly. `Begin SloMo` and `Begin Cut` are
    separate event types marking replay and camera cut boundaries, not rally
    boundaries, and a prefix match silently folds 39 of them in.

The file format is semicolon separated with a `frame;event` header and a leading
`#` comment line. Frames are per video and are not globally unique.

Usage:
    python scripts/tthq_events.py                  # reads TTHQ_ANN_DIR
    python scripts/tthq_events.py --dir <path>
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
from pathlib import Path

BEGIN, END = "Begin", "End"

# balldetection/dataset.py line 311, `val_test_vids = [1, 3, 10]`. Every other
# annotated video is ball detector training data, so hard rule 5 excludes it
# from evaluation and from anything computed on top of its detections.
HOLDOUT = {"01", "03", "10"}


def read_events(path: Path) -> list[tuple[int, str]]:
    """Every (frame, event) in one file, in frame order."""
    rows: list[tuple[int, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line == "frame;event":
            continue
        frame, _, event = line.partition(";")
        rows.append((int(frame), event))
    rows.sort(key=lambda r: r[0])
    return rows


def pair_rallies(events: list[tuple[int, str]]) -> tuple[list[tuple[int, int]], int, int]:
    """Close each `Begin` on the next `End`.

    Returns (spans, begins_with_no_end, ends_with_no_begin). A second `Begin`
    before any `End` abandons the first rather than nesting, because rallies do
    not nest and the alternative silently invents a span across two of them.
    """
    spans: list[tuple[int, int]] = []
    open_at: int | None = None
    orphan_begin = orphan_end = 0
    for frame, event in events:
        if event == BEGIN:
            if open_at is not None:
                orphan_begin += 1
            open_at = frame
        elif event == END:
            if open_at is None:
                orphan_end += 1
            else:
                spans.append((open_at, frame))
                open_at = None
    if open_at is not None:
        orphan_begin += 1
    return spans, orphan_begin, orphan_end


def summarise(label: str, gaps: list[int], durations: list[int],
              rally_frames: int, span_frames: int, fps: float = 50.0) -> None:
    """Print the sizing figures, with the spread that decides which to use.

    The median gap and the mean gap differ by more than a factor of two, because
    rallies arrive in bursts separated by timeouts and replays. Footage required
    is a sum over gaps and tracks the mean. Both are printed so the median is
    never picked up as a planning figure by accident.
    """
    print(f"\n--- {label} ---")
    if gaps:
        ordered = sorted(gaps)
        print(f"begin to begin gap   n={len(gaps):<4} median {statistics.median(gaps):.0f}"
              f"  mean {statistics.mean(gaps):.0f}"
              f"  p90 {ordered[int(0.9 * len(ordered))]:.0f}  max {max(gaps)}")
    if durations:
        ordered = sorted(durations)
        print(f"rally duration       n={len(durations):<4} "
              f"median {statistics.median(durations):.0f}"
              f"  mean {statistics.mean(durations):.0f}"
              f"  p90 {ordered[int(0.9 * len(ordered))]:.0f}  max {max(durations)}")
        long = [d for d in durations if d > 500]
        if long:
            print(f"  {len(long)} span(s) over 500 frames, longest {max(long)}: "
                  f"a begin closed on a later end after its own end was missed")
    if span_frames:
        print(f"annotated footage    {span_frames} frames, "
              f"{span_frames / fps / 60:.1f} min at {fps:g} fps")
        print(f"rally frames         {rally_frames}, "
              f"{rally_frames / span_frames * 100:.1f} % duty cycle, "
              f"{span_frames / rally_frames:.1f}x saving from rally only detection")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default=os.environ.get("TTHQ_ANN_DIR"))
    args = parser.parse_args()
    if not args.dir:
        print("set TTHQ_ANN_DIR or pass --dir", file=sys.stderr)
        return 2

    directory = Path(args.dir)
    files = sorted(
        p for p in directory.glob("*_events.csv") if not p.name.startswith("old_")
    )
    skipped = sorted(p.name for p in directory.glob("old_*_events.csv"))
    if not files:
        print(f"no *_events.csv in {directory}", file=sys.stderr)
        return 2

    print(f"{'video':<8}{'begin':>6}{'end':>5}{'spans':>7}{'B no E':>8}{'E no B':>8}"
          f"{'split':>10}")
    totals = dict.fromkeys(("begin", "end", "spans", "ob", "oe"), 0)
    pools: dict[str, dict[str, list | int]] = {
        "all 19 annotated videos": {"gaps": [], "dur": [], "rally": 0, "span": 0,
                                    "begin": 0},
        "videos 01, 03, 10 (not detector training data)":
            {"gaps": [], "dur": [], "rally": 0, "span": 0, "begin": 0},
    }
    for path in files:
        name = path.name.replace("_cut_events.csv", "")
        events = read_events(path)
        rally = [(f, e) for f, e in events if e in (BEGIN, END)]
        begins = [f for f, e in rally if e == BEGIN]
        ends = sum(1 for _, e in rally if e == END)
        spans, ob, oe = pair_rallies(rally)
        totals["begin"] += len(begins)
        totals["end"] += ends
        totals["spans"] += len(spans)
        totals["ob"] += ob
        totals["oe"] += oe

        keys = ["all 19 annotated videos"]
        if name in HOLDOUT:
            keys.append("videos 01, 03, 10 (not detector training data)")
        for key in keys:
            pool = pools[key]
            pool["gaps"] += [b - a for a, b in zip(begins, begins[1:])]
            pool["dur"] += [b - a for a, b in spans]
            pool["rally"] += sum(b - a for a, b in spans)
            pool["begin"] += len(begins)
            if rally:
                pool["span"] += max(f for f, _ in rally) - min(f for f, _ in rally)

        print(f"{name:<8}{len(begins):>6}{ends:>5}{len(spans):>7}{ob:>8}{oe:>8}"
              f"{'holdout' if name in HOLDOUT else 'train':>10}")

    print(f"{'TOTAL':<8}{totals['begin']:>6}{totals['end']:>5}"
          f"{totals['spans']:>7}{totals['ob']:>8}{totals['oe']:>8}")
    print()
    print(f"videos read        {len(files)}")
    print(f"skipped as stale   {', '.join(skipped) if skipped else 'none'}")
    print(f"boundary events    {totals['begin'] + totals['end']}  "
          f"(if a boundary is a start or an end)")
    print(f"rally starts       {totals['begin']}  (if a boundary is a rally)")
    print(f"usable spans       {totals['spans']}  (both ends annotated)")

    for label, pool in pools.items():
        summarise(label, pool["gaps"], pool["dur"], pool["rally"], pool["span"])
        if pool["begin"]:
            print(f"frames per rally     {pool['span'] / pool['begin']:.0f}  "
                  f"<- the figure to size footage with, not the median gap")
    return 0


if __name__ == "__main__":
    sys.exit(main())
