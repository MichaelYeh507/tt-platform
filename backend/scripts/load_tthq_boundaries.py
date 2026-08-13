"""Load TTHQ's own rally boundaries as an external label set.

    python scripts/load_tthq_boundaries.py --dry-run
    python scripts/load_tthq_boundaries.py --owner <profile uuid>

**What this is for, and what it is not for.** TTHQ annotates `Begin` and `End`
events on the three clean sources. Counted on 2026-08-12 there are 58 of them
across videos 01, 03 and 10, but only 24 sit past the head clips: the other 34
are inside the footage rally segmentation's thresholds were chosen on, so they
are development data and cannot be Phase 4 ground truth.

24 against a seeded gate of 100 is not a substitute for labeling. It is an
**agreement check on the human labeler**, over the frames where both exist.
Nothing else in Phase 3 checks the labeler at all: throughput is self-reported
and the labels are their own ground truth, so a systematic misreading of the
protocol would be invisible. This gives one independent comparison.

`origin = 'external'` with a citation is what keeps the two apart. It exists in
the schema precisely so ground truth this project did not produce cannot be
mistaken for its own labeling work, and `external_label_sets_cite_their_source`
refuses a row that does not say where it came from.

**It is frozen on load.** These labels are a fixed reading of a published file,
not work in progress, and an open external set invites appending to it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from src.api.services.labeling import DEVELOPMENT_HEAD_FRAMES, label_window  # noqa: E402
from src.db import _load_dotenv_once, connect  # noqa: E402

_load_dotenv_once()

CLEAN_SOURCES = ("01", "03", "10")

CITATION = (
    "TTHQ event annotations, {key}_cut_events.csv, from tthq_annotation.zip "
    "(mediastore.rz.uni-augsburg.de, linked from KieDani/UpliftingTableTennis). "
    "Kienzle, Ludwig, Lorenz, Satoh, Lienhart, WACV 2026."
)

PROTOCOL = (
    "TTHQ's own Begin and End events, read verbatim from their published "
    "annotation files. This project did not produce them and did not adjust "
    "them. Restricted to frames past the head clips of videos 01, 03 and 10, "
    "because rally segmentation's non physical thresholds were chosen on those "
    "heads and a boundary inside one is development data. "
    "This set is an agreement check on the human labeler over frames where both "
    "exist. It is NOT the Phase 4 ground truth: it holds far fewer boundaries "
    "than the seeded gate of 100 requires, and every one of them comes from an "
    "annotator whose definition of a rally start may not match this project's "
    "protocol note. A disagreement is a question, not a defect."
)


def annotation_dir() -> Path:
    raw = os.environ.get("TTHQ_ANN_DIR")
    if not raw:
        raise SystemExit(
            "set TTHQ_ANN_DIR to the extracted annotation directory.\n"
            "  PowerShell: $env:TTHQ_ANN_DIR = "
            "'C:\\dev\\tt-platform-data\\tthq_annotations'"
        )
    return Path(raw)


def boundaries(key: str, directory: Path) -> list[tuple[int, str]]:
    """`(frame, 'start' | 'end')` for every Begin and End in one source.

    The files are semicolon separated with a count line at the top, which
    `csv.DictReader` mis-parses into a single column, so they are split by hand.

    `Begin SloMo` and `Begin Cut` are different event types and are deliberately
    not included: a replay is footage of a rally, not a rally starting.
    """
    path = directory / f"{key}_cut_events.csv"
    if not path.exists():
        raise SystemExit(f"no annotation file at {path}")

    found: list[tuple[int, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("frame;"):
            continue
        frame_text, _, name = line.partition(";")
        if name == "Begin":
            found.append((int(frame_text), "start"))
        elif name == "End":
            found.append((int(frame_text), "end"))
    return sorted(found)


def usable(key: str, events: list[tuple[int, str]]) -> list[tuple[int, str]]:
    window = label_window(key)
    return [(frame, kind) for frame, kind in events if window.allows(frame)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", help="profile uuid to record as created_by")
    parser.add_argument("--name", default="TTHQ rally boundaries, past the heads")
    parser.add_argument("--dry-run", action="store_true",
                        help="count what would be loaded and write nothing")
    args = parser.parse_args()

    directory = annotation_dir()

    per_source: dict[str, list[tuple[int, str]]] = {}
    print(f"{'source':<8}{'head':>7}{'events':>8}{'past head':>11}{'dropped':>9}")
    for key in CLEAN_SOURCES:
        events = boundaries(key, directory)
        keep = usable(key, events)
        per_source[key] = keep
        print(
            f"{key:<8}{DEVELOPMENT_HEAD_FRAMES.get(key, 0):>7}{len(events):>8}"
            f"{len(keep):>11}{len(events) - len(keep):>9}"
        )

    total = sum(len(v) for v in per_source.values())
    dropped = sum(len(boundaries(k, directory)) for k in CLEAN_SOURCES) - total
    print(f"\n{total} boundaries usable, {dropped} dropped as development data")
    print("Seeded gate for rally_boundary_recall is 100. This is an agreement")
    print("check on the labeler, not the ground truth Phase 4 measures against.")

    if args.dry_run:
        print("\ndry run, nothing written")
        return 0

    with connect() as conn:
        with conn.cursor() as cur:
            # Videos are matched by source_ref, which is what names footage.
            cur.execute(
                "select source_ref, id from videos where source_ref = any(%s)",
                (list(CLEAN_SOURCES),),
            )
            video_ids = {ref: vid for ref, vid in cur.fetchall()}
            missing = [k for k in CLEAN_SOURCES if k not in video_ids]
            if missing:
                raise SystemExit(
                    f"no videos row for {', '.join(missing)}. Run "
                    "`python fetch.py --only 01,03,10 --verify --register` first."
                )

            cur.execute(
                """
                insert into label_sets
                    (name, target, protocol_note, origin, source_ref, created_by)
                values (%s, 'rally_boundary', %s, 'external', %s, %s)
                returning id
                """,
                (
                    args.name,
                    PROTOCOL,
                    "; ".join(CITATION.format(key=k) for k in CLEAN_SOURCES),
                    args.owner,
                ),
            )
            label_set_id = cur.fetchone()[0]

            rows = [
                (
                    label_set_id, video_ids[key], frame,
                    json.dumps({"kind": kind, "source": "tthq_events"}),
                )
                for key in CLEAN_SOURCES
                for frame, kind in per_source[key]
            ]
            # `labeled_by` is left null on purpose: nobody here labeled these.
            cur.executemany(
                "insert into labels (label_set_id, video_id, frame_idx, payload) "
                "values (%s, %s, %s, %s)",
                rows,
            )

            # Frozen on load. A fixed reading of a published file is not work in
            # progress, and an open external set invites appending to it.
            cur.execute(
                "update label_sets set frozen_at = now() where id = %s "
                "returning frozen_at",
                (label_set_id,),
            )
            frozen_at = cur.fetchone()[0]
        conn.commit()

    print(f"\nlabel set {label_set_id}")
    print(f"  {len(rows)} labels, origin external, frozen at {frozen_at}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
