"""Rebuild the corpus from an empty directory.

    python fetch.py --split test        the three videos the ball detection
                                        test split needs, heads only, 185 MiB
    python fetch.py --only 01,03,10     named entries, whole cut
    python fetch.py                     all 20 entries, whole cut, tens of GiB
    python fetch.py --verify            probe what is on disk against the manifest
    python fetch.py --register          write videos rows, needs DATABASE_URL

Nothing this downloads is ever committed. Hard rule 4: the repository holds
provenance and this script, and the bytes live outside it, under TTHQ_VIDEO_DIR.

Two things are worth knowing before trusting the output.

First, this is not byte identical to what the paper's authors produced.
`video_list.txt` downloads each video whole and re-encodes the range with
h264_nvenc. This asks the server for the range directly, which is far cheaper.
Frame indices are what matter, not bytes, and they were verified against the
annotations for the three entries the test split uses. Entries whose cut starts
at a nonzero offset carry frame_alignment_verified: false in the manifest and
must be checked before any frame indexed work uses them.

Second, `--split test` fetches heads rather than whole cuts. That is legitimate
because the highest frame index the split needs in each video is known from the
annotations before anything is downloaded, and it is the difference between four
minutes and an afternoon. `--verify` reports a head as a head, never as a cut.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

from src.corpus import Entry, entries, resolve  # noqa: E402
from src.db import _load_dotenv_once  # noqa: E402

# backend/.env is where SETUP-GUIDE says configuration lives, and this script
# read os.environ directly, so every variable in that file was invisible to it.
# The failure looked like an unset variable rather than an unread file.
_load_dotenv_once()


def video_dir() -> Path:
    raw = os.environ.get("TTHQ_VIDEO_DIR")
    if not raw:
        raise SystemExit(
            "set TTHQ_VIDEO_DIR to a directory outside the repository.\n"
            "  PowerShell: $env:TTHQ_VIDEO_DIR = 'C:\\dev\\tt-platform-data\\videos'"
        )
    path = Path(raw)
    path.mkdir(parents=True, exist_ok=True)
    return path


def ffmpeg_dir() -> Optional[str]:
    """Where ffmpeg lives, or None if it is on PATH.

    yt-dlp needs it for any partial download, and its own error for a missing
    ffmpeg arrives after the metadata fetch and reads like a network problem.
    Checking first turns that into one line saying what to set.
    """
    import shutil

    configured = os.environ.get("FFMPEG_DIR")
    if configured:
        if not (Path(configured) / "ffmpeg.exe").exists() and not (
            Path(configured) / "ffmpeg"
        ).exists():
            raise SystemExit(f"FFMPEG_DIR is set to {configured}, but no ffmpeg is there")
        return configured
    if shutil.which("ffmpeg"):
        return None
    raise SystemExit(
        "ffmpeg was not found on PATH and FFMPEG_DIR is not set.\n"
        "yt-dlp needs it to download a section of a video rather than the whole thing.\n"
        "  PowerShell: $env:FFMPEG_DIR = '<directory containing ffmpeg.exe>'"
    )


def split_frame_bounds(mode: str) -> dict[int, int]:
    """Highest frame index each video needs for a TTHQ ball detection split.

    Reads the annotation archive, not the video, so this is known before a byte
    is downloaded. Requires TTHQ_ANN_DIR.
    """
    from tthq_split import build_split, frames_needed

    samples = build_split(mode, use_invisible=False)
    return {video: max(frames) for video, frames in frames_needed(samples).items()}


def select(args, all_entries: dict[str, Entry]) -> list[tuple[Entry, Optional[int]]]:
    """Return (entry, max_frame_or_None). max_frame set means fetch a head."""
    if args.split:
        bounds = split_frame_bounds(args.split)
        chosen = []
        for number, max_frame in sorted(bounds.items()):
            match = [e for e in all_entries.values() if e.video_number == number]
            if not match:
                raise SystemExit(f"split needs video {number}, absent from the manifest")
            chosen.append((match[0], max_frame))
        return chosen

    if args.only:
        keys = [k.strip() for k in args.only.split(",") if k.strip()]
        missing = [k for k in keys if k not in all_entries]
        if missing:
            raise SystemExit(f"not in the manifest: {', '.join(missing)}")
        return [(all_entries[k], None) for k in keys]

    return [(entry, None) for entry in all_entries.values()]


def download(entry: Entry, out_dir: Path, max_frame: Optional[int], dry_run: bool) -> Path:
    if max_frame is None:
        target = out_dir / entry.cut_name()
        if entry.cut:
            section = f"*{entry.cut['start']}-{entry.cut['end']}"
        else:
            section = None  # whole video, the manifest specifies no cut
    else:
        target = out_dir / entry.head_name()
        section = f"*0-{entry.head_seconds(max_frame)}"

    if target.exists():
        print(f"  {target.name} already present, skipping")
        return target

    # Invoked as a module so it resolves from this interpreter's environment
    # rather than from PATH, which does not carry the venv Scripts directory
    # when the venv interpreter is called by absolute path.
    cmd = [sys.executable, "-m", "yt_dlp", "-f", entry.format]
    if section:
        cmd += ["--download-sections", section]
    # Broadcast fetches fail intermittently and a partial file is worse than a
    # slow one: an earlier run of this project produced a truncated video 01 that
    # decoded to 5158 frames instead of 8251 and failed only at inference.
    cmd += ["--retries", "10", "--fragment-retries", "10", "--no-continue"]
    located = ffmpeg_dir()
    if located:
        cmd += ["--ffmpeg-location", located]
    cmd += ["-o", str(target), entry.url]

    print("  " + " ".join(cmd), flush=True)
    if dry_run:
        return target
    subprocess.run(cmd, check=True)
    return target


def probe(path: Path) -> dict:
    """Frame count, frame rate and resolution as the decoder sees them."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return {"error": "could not open"}
    info = {
        "frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
        "fps": round(float(cap.get(cv2.CAP_PROP_FPS)), 3),
        "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        "size_mib": round(path.stat().st_size / 1024**2, 1),
    }
    cap.release()
    return info


def verify(entry: Entry, path: Path) -> tuple[bool, list[str]]:
    """Check a fetched file against the manifest. Returns (ok, problems)."""
    info = probe(path)
    problems: list[str] = []
    if "error" in info:
        return False, [info["error"]]

    is_head = path.name == entry.head_name()

    if (info["width"], info["height"]) != (entry.width, entry.height):
        problems.append(
            f"resolution {info['width']}x{info['height']}, "
            f"manifest says {entry.width}x{entry.height}"
        )
    # Frame rate is the field that silently breaks frame indexing, so it is
    # compared tightly. 0.01 covers 30000/1001 style rationals.
    if abs(info["fps"] - entry.fps) > 0.01:
        problems.append(f"fps {info['fps']}, manifest says {entry.fps}")

    if not is_head and entry.expected_frames:
        # A whole cut should land within a second of the specified duration.
        drift = abs(info["frames"] - entry.expected_frames)
        if drift > entry.fps:
            problems.append(
                f"{info['frames']} frames, manifest expects "
                f"{entry.expected_frames} (drift {drift})"
            )

    return not problems, problems


def register(rows: list[dict]) -> None:
    """Write videos rows. Idempotent through the (source_kind, source_ref) index."""
    from src.db import connect

    with connect() as conn:
        for row in rows:
            conn.execute(
                """
                insert into videos (source_kind, source_ref, manifest_key, source_url,
                                    fps, width, height, duration_s, frame_count,
                                    in_tthq_split, fetch_params)
                values ('tthq', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (source_kind, source_ref) do update
                   set fps = excluded.fps,
                       width = excluded.width,
                       height = excluded.height,
                       duration_s = excluded.duration_s,
                       frame_count = excluded.frame_count,
                       in_tthq_split = excluded.in_tthq_split,
                       fetch_params = excluded.fetch_params
                """,
                (
                    row["key"], row["key"], row["url"], row["fps"], row["width"],
                    row["height"], row["duration_s"], row["frame_count"],
                    row["in_tthq_split"], json.dumps(row["fetch_params"]),
                ),
            )
        conn.commit()
    print(f"registered {len(rows)} videos rows")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("test", "val"),
                        help="fetch only what a TTHQ ball detection split needs, heads only")
    parser.add_argument("--only", help="comma separated manifest keys, e.g. 01,03,10")
    parser.add_argument("--verify", action="store_true",
                        help="probe what is on disk and compare against the manifest")
    parser.add_argument("--verify-only", action="store_true",
                        help="verify without downloading anything")
    parser.add_argument("--register", action="store_true",
                        help="write videos rows, needs DATABASE_URL")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    out_dir = video_dir()
    all_entries = entries()
    chosen = select(args, all_entries)

    print(f"corpus dir: {out_dir}")
    print(f"{len(chosen)} of {len(all_entries)} manifest entries selected\n")

    rows: list[dict] = []
    failures = 0

    for entry, max_frame in chosen:
        shape = f"head, {entry.head_seconds(max_frame)} s" if max_frame else "whole cut"
        print(f"{entry.key}  {entry.title}  ({shape})")

        if args.verify_only:
            path = resolve(entry.key, out_dir)
            if path is None:
                print("  absent")
                failures += 1
                continue
        else:
            path = download(entry, out_dir, max_frame, args.dry_run)
            if args.dry_run:
                continue

        if args.verify or args.verify_only:
            ok, problems = verify(entry, path)
            info = probe(path)
            print(f"  {path.name}: {info}")
            if ok:
                print("  matches the manifest")
            else:
                failures += 1
                for problem in problems:
                    print(f"  MISMATCH: {problem}")
            rows.append({
                "key": entry.key, "url": entry.url, "fps": info.get("fps"),
                "width": info.get("width"), "height": info.get("height"),
                "duration_s": (info["frames"] / info["fps"]) if info.get("fps") else None,
                "frame_count": info.get("frames"),
                "in_tthq_split": entry.in_tthq_split,
                "fetch_params": {
                    "format": entry.format, "cut": entry.cut,
                    "shape": "head" if max_frame else "cut",
                    "frame_alignment_verified": entry.frame_alignment_verified,
                },
            })
        else:
            print(f"  {path.name}: {path.stat().st_size / 1024**2:.1f} MiB")

    if args.register:
        if not rows:
            print("\nnothing to register; --register needs --verify to probe the files")
            return 1
        register(rows)

    if failures:
        print(f"\n{failures} entries did not match the manifest")
        return 1
    print("\ndone")
    return 0


if __name__ == "__main__":
    sys.exit(main())
