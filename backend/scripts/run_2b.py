"""Phase 2b: the pipeline across the five examined extents, through the real queue.

    python scripts/run_2b.py --plan            # what it would do, no GPU
    python scripts/run_2b.py                   # the whole thing
    python scripts/run_2b.py --only 03 --kinds detect rally

**What 2b covers, and why it is not what the plan said.** The saving that put 2b
after Phase 3 was detection restricted to labeled rally spans, 9.3x. That does
not apply to the footage Phase 4 measures: `rally_boundary_precision`'s
denominator is what the segmenter produced inside footage a human examined, so
the segmenter has to run over the whole examined extent or the denominator is
empty by construction and recall is measured on input that was told where to
look. So detection covers 78,948 frames, about 5.86 GPU hours on AC, rather than
9,108 frames and 0.68. The saving is real and still applies to corpus footage
that is not being evaluated.

**Uplift and bounce need no restriction.** Both read produced `rallies` rows and
skip anything already carrying a trajectory, so they are inside rally spans by
construction rather than by configuration.

**One detect job per extent, never chunked.** `handlers._detections` defaults to
the most recent succeeded detect job for a video, so two detect jobs over halves
of one extent would leave `rally` silently reading half the detections and
producing boundaries for half the footage. Chunking would need that contract
changed, and a contract that decides what a measurement is denominated over is
not something to change in a run script.

**Two passes, and the order is the point.** Every extent gets `detect` and
`rally` before any extent gets `uplift` and `bounce`. Those first two are the
Phase 4 critical path: they produce the boundaries both seeded rally gates are
computed from. If the machine stalls out overnight halfway through, the run that
front loads them leaves two measurable numbers rather than a complete pipeline on
two of five sources.

**It refuses to start on battery.** `PROJECT-STATE.md` measures the same work at
0.701 s/frame unplugged against 0.267 on AC, a uniform 2.8x, and records that
nothing in a job row says which it was. A `power_source` column was proposed and
declined, leaving the control a habit; this is that habit made mechanical for the
one run big enough for it to matter. `--allow-battery` overrides it and says so
in the output.

**Resumable at the level of one job, and the two passes resume on different
questions.** `detect` and `rally` are skipped when a succeeded job covers the
same video and the same frame range, so nothing is recomputed to get back to
where a crash left off, which matters when the unit of loss is a 134 minute
detect job. `uplift` and `bounce` are skipped only when **no work remains**,
asked with the same query the handler itself selects on. Matching those two on
job history instead skipped source 10 entirely on 2026-08-14, because it carried
Phase 2a jobs from three days before its 2b rallies existed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from src.api.services.table_keypoints import (  # noqa: E402
    camera_is_ambiguous,
    keypoints_for_range,
    resolve_for_video,
)
from src.db import connect, require_database_url  # noqa: E402
from src.worker import runner  # noqa: E402

MANUAL_KEYPOINTS = BACKEND_DIR / "corpus" / "keypoints"

# The five examined extents, from `PROJECT-STATE.md`. These are a record of what
# a human actually watched, reported by the labeler on 2026-08-13, and they are
# not derivable from the labels: four sources were labeled to the end, and
# 301@1200-1800 stopped at frame 9,971 of 30,000 the moment the 200th boundary
# landed. Precision's denominator is the footage inside these bounds and nothing
# outside them, so changing a number here changes what a Phase 4 rate means.
EXTENTS: dict[str, tuple[int, int]] = {
    "01": (7851, 30000),
    "03": (871, 9000),
    "10": (6301, 15000),
    "301": (0, 30000),
    "301@1200-1800": (0, 9971),
}

# Detection is the cost. 0.267 s/frame on AC, reproduced four times on 2026-08-12
# and recorded in PROJECT-STATE. Used for the plan only; nothing measures itself
# against it.
S_PER_FRAME = 0.267

PASS_ONE = ("detect", "rally")      # the Phase 4 critical path
PASS_TWO = ("uplift", "bounce")

# Read back after every job. `status` must stay first. There is no `result`
# column on `jobs`, which this script asserted there was until 2026-08-14 and
# crashed on after a 38 minute detect job had already succeeded. A test now
# executes this list against the real schema.
REPORT_COLUMNS = ("status", "wall_clock_s", "compute_s", "compute_n",
                  "compute_p50_ms", "compute_p95_ms", "compute_max_ms", "error")


def on_battery() -> bool | None:
    """True on battery, False on AC, None when it cannot be determined.

    Windows only, through WMI. None rather than False when the answer is not
    available, so an unknown state is never reported as a safe one.
    """
    if os.name != "nt":
        return None
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "(Get-WmiObject Win32_Battery).BatteryStatus"],
            capture_output=True, text=True, timeout=30,
        ).stdout.strip().splitlines()
    except (OSError, subprocess.SubprocessError):
        return None
    codes = [line.strip() for line in out if line.strip().isdigit()]
    if not codes:
        return None          # a desktop has no battery device
    # 1 is discharging. 2 is on AC. Everything else is a charging or full state
    # reached while plugged in.
    return codes[0] == "1"


def video_row(source_ref: str) -> dict:
    with connect() as conn:
        row = conn.execute(
            "select id, fps, frame_count, in_tthq_split from videos "
            "where source_ref = %s", (source_ref,)
        ).fetchone()
    if row is None:
        raise SystemExit(
            f"no video row for {source_ref!r}. Run `python fetch.py` first."
        )
    return {"id": row[0], "fps": row[1], "frame_count": row[2],
            "in_tthq_split": row[3]}


# What each pass two handler selects on. Skipping is decided by asking the same
# question the handler asks, so the two cannot drift apart.
REMAINING_SQL = {
    "uplift": (
        "select count(*) from rallies r where r.video_id = %s and not exists ("
        "  select 1 from trajectories t where t.rally_id = r.id)"
    ),
    "bounce": (
        "select count(*) from trajectories t join rallies r on r.id = t.rally_id "
        "where r.video_id = %s and not exists ("
        "  select 1 from bounces b where b.rally_id = t.rally_id)"
    ),
}


def already_done(video_id: str, kind: str, start: int, end: int) -> str | None:
    """Why this kind can be skipped for this video, or None if it must run.

    **`detect` and `rally` are matched on the config's own frame range**, so a
    job over a different range does not count as covering this one. A 300 frame
    smoke test must never satisfy a 22,149 frame extent.

    **`uplift` and `bounce` are matched on work remaining, not on job history.**
    They carry no frame range and follow the rallies, and the first version of
    this function therefore counted any succeeded job for the video. That is
    wrong, and it was wrong in production on 2026-08-14: video 10 carried uplift
    and bounce jobs from Phase 2a on 2026-08-12, so pass two skipped it entirely
    and left 16 of its 20 rallies with no trajectory. A job that ran before the
    rallies existed cannot have processed them. Both handlers select on what is
    left to do and raise when there is nothing, so this asks the same question.
    """
    if kind in REMAINING_SQL:
        with connect() as conn:
            remaining = conn.execute(REMAINING_SQL[kind], (video_id,)).fetchone()[0]
        return None if remaining else f"nothing left for {kind}"

    with connect() as conn:
        rows = conn.execute(
            "select id, config from jobs where video_id = %s and kind = %s "
            "and status = 'succeeded' order by finished_at desc nulls last",
            (video_id, kind),
        ).fetchall()
    for job_id, config in rows:
        config = config or {}
        if (config.get("start_frame") == start
                and config.get("end_frame") == end):
            return str(job_id)
    return None


def enqueue(video_id: str, kind: str, config: dict) -> str:
    with connect() as conn:
        row = conn.execute(
            "insert into jobs (video_id, kind, config) values (%s, %s, %s) "
            "returning id",
            (video_id, kind, json.dumps(config)),
        ).fetchone()
        conn.commit()
    return row[0]


def report(job_id: str) -> tuple[str, dict]:
    with connect() as conn:
        row = conn.execute(
            f"select {', '.join(REPORT_COLUMNS)} from jobs where id = %s",
            (job_id,),
        ).fetchone()
    return row[0], dict(zip(REPORT_COLUMNS, row))


def describe(info: dict) -> str:
    """A line that makes a stall and a throttle look different.

    `compute_s` alone cannot tell 299 triplets at 265 ms from 298 at 265 ms and
    one at 94 seconds, which is how a 2.2x gap was manufactured on this project
    once. A max far above the median is a stall; the whole distribution moved is
    a throttle, and a p50 near 780 ms on this machine is an unplugged run.
    """
    p50, p95 = info.get("compute_p50_ms"), info.get("compute_p95_ms")
    mx, n = info.get("compute_max_ms"), info.get("compute_n")
    if p50 is None:
        return f"wall_clock_s {info['wall_clock_s']}"
    note = ""
    if mx and p50 and mx > 3 * p50:
        # The ratio alone does not separate a 1.5 s hiccup from the 128 s stall
        # this machine has produced, and those mean different things. The excess
        # the slowest call carries over the median is what says which, so it is
        # printed beside the ratio rather than instead of it.
        note = (f"   STALL: max is {mx / p50:.0f}x the median, "
                f"{(mx - p50) / 1000:.1f} s over it")
    elif p50 and p50 > 600:
        note = "   SLOW: p50 over 600 ms, check the power adapter"
    return (f"wall {info['wall_clock_s']}s  compute {info['compute_s']}s  "
            f"n {n}  p50 {p50} ms  p95 {p95} ms  max {mx} ms{note}")


def plan_rows(only: list[str] | None) -> list[tuple[str, int, int, int]]:
    rows = []
    for ref, (lo, hi) in EXTENTS.items():
        if only and ref not in only:
            continue
        rows.append((ref, lo, hi, hi - lo))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", nargs="+", help="source_refs, defaults to all five")
    ap.add_argument("--kinds", nargs="+",
                    default=list(PASS_ONE) + list(PASS_TWO))
    ap.add_argument("--plan", action="store_true",
                    help="print what would run and stop. Touches no GPU")
    ap.add_argument("--allow-battery", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="re-run kinds that already have a succeeded job")
    args = ap.parse_args()

    rows = plan_rows(args.only)
    if not rows:
        raise SystemExit(f"--only matched nothing. Known: {list(EXTENTS)}")

    total_frames = sum(n for _, _, _, n in rows)
    print("Phase 2b plan")
    print(f"{'source':<16}{'extent':>18}{'frames':>10}{'detect est':>13}")
    for ref, lo, hi, n in rows:
        print(f"{ref:<16}{f'{lo}-{hi}':>18}{n:>10,}"
              f"{n * S_PER_FRAME / 3600:>11.2f} h")
    print(f"{'TOTAL':<16}{'':>18}{total_frames:>10,}"
          f"{total_frames * S_PER_FRAME / 3600:>11.2f} h")
    print("\nDetection only. uplift and bounce follow produced rallies and are "
          "not estimated here.")

    require_database_url()

    # Contamination guard, hard rule 5. Cheap to assert and catastrophic to skip.
    for ref, _, _, _ in rows:
        video = video_row(ref)
        if video["in_tthq_split"] == "train":
            raise SystemExit(
                f"{ref} is in_tthq_split='train' and must never be evaluated on. "
                "Hard rule 5."
            )

    prepared = []
    for ref, lo, hi, _n in rows:
        video = video_row(ref)
        sets, origin = resolve_for_video(
            ref, os.environ.get("TTHQ_ANN_DIR"), MANUAL_KEYPOINTS)
        if camera_is_ambiguous(sets):
            raise SystemExit(
                f"{ref} has two cameras annotated equally often, so which one "
                "the rallies are on cannot be decided from the annotation"
            )
        keypoints, keypoint_frame = keypoints_for_range(sets, lo, hi)
        prepared.append({
            "ref": ref, "lo": lo, "hi": hi, "video": video,
            "keypoints": keypoints,
            "keypoint_source": f"{origin} frame {keypoint_frame}",
        })
        print(f"  {ref:<16} keypoints: {origin} frame {keypoint_frame}")

    if args.plan:
        print("\n--plan, so nothing ran.")
        return 0

    battery = on_battery()
    if battery is True and not args.allow_battery:
        raise SystemExit(
            "\nRUNNING ON BATTERY. The same work is 2.8x slower unplugged, "
            "uniformly and entirely in the GPU, and nothing in a job row records "
            "which it was. Plug in, or pass --allow-battery and expect a "
            "compute_p50_ms near 780 ms that must not be read as a result."
        )
    print(f"\npower: {'battery, overridden' if battery else 'AC' if battery is False else 'unknown'}")

    from src.worker import handlers  # noqa: F401  registers the handlers

    worker = runner.worker_identity()
    started = time.time()
    failures = []

    for pass_name, pass_kinds in (("critical path", PASS_ONE),
                                  ("reconstruction", PASS_TWO)):
        kinds = [k for k in pass_kinds if k in args.kinds]
        if not kinds:
            continue
        print(f"\n=== pass: {pass_name} ({', '.join(kinds)}) ===")
        for item in prepared:
            ref, lo, hi = item["ref"], item["lo"], item["hi"]
            shared = {"keypoints": item["keypoints"],
                      "keypoint_source": item["keypoint_source"]}
            configs = {
                "detect": {"start_frame": lo, "end_frame": hi},
                "rally": {**shared, "start_frame": lo, "end_frame": hi},
                "uplift": shared,
                "bounce": {},
            }
            for kind in kinds:
                existing = None if args.force else already_done(
                    item["video"]["id"], kind, lo, hi)
                if existing:
                    print(f"  {ref:<16} {kind:<7} already succeeded, {existing}")
                    continue
                job_id = enqueue(item["video"]["id"], kind, configs[kind])
                print(f"  {ref:<16} {kind:<7} {job_id} ...", flush=True)
                try:
                    with connect() as conn:
                        ran = runner.run_one(conn, worker, kinds=[kind])
                except Exception as exc:                       # noqa: BLE001
                    print(f"    the runner itself raised: {exc}")
                    failures.append((ref, kind, str(exc)))
                    continue
                if not ran:
                    failures.append((ref, kind, "nothing claimed"))
                    print("    nothing claimed, which should not happen")
                    continue
                status, info = report(job_id)
                print(f"    {status}  {describe(info)}")
                if status != "succeeded":
                    failures.append((ref, kind, (info["error"] or "")[:400]))
                    print(f"    {(info['error'] or '')[:400]}")

    print(f"\ntotal wall clock {(time.time() - started) / 3600:.2f} h")
    if failures:
        print(f"\n{len(failures)} failed:")
        for ref, kind, why in failures:
            print(f"  {ref:<16} {kind:<7} {why}")
        print("\nRe-running skips everything that succeeded.")
        return 1
    print("\nAll jobs succeeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
