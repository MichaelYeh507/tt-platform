"""Fetch only the footage the TTHQ ball detection test split needs.

This is not the Phase 1 corpus fetcher. It downloads three of the twenty
`video_list.txt` entries, and only the opening seconds of each, because the test
split lives entirely in videos 01, 03 and 10 and its highest frame index in each
is known before anything is downloaded.

Alignment note. `video_list.txt` cuts all three of these with `-ss 00:00:00`, so
frame k of `NN_cut.mp4` is frame k of the source. This script therefore requests
a section that also starts at 00:00:00, which is a keyframe, and indexes frames
from zero. `repro_balldetection.py` re-checks that alignment against the
annotations rather than trusting it.

Nothing downloaded here is committed. Set TTHQ_VIDEO_DIR to a directory outside
the repository.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# From video_list.txt. `seconds` covers the highest frame index the test split
# needs in that video, plus a margin, computed as max_frame / fps.
#   01  frame 7573 at 50 fps = 151.5 s
#   03  frame  693 at 30 fps =  23.1 s
#   10  frame 6038 at 50 fps = 120.8 s
ENTRIES = [
    {"local": "01", "id": "e6jIpGHI1Eo", "fmt": "299", "fps": 50, "seconds": 165},
    {"local": "03", "id": "p8jOT2-k_Co", "fmt": "137", "fps": 30, "seconds": 40},
    {"local": "10", "id": "heviBtSlwbE", "fmt": "299", "fps": 50, "seconds": 135},
]


def video_dir() -> Path:
    raw = os.environ.get("TTHQ_VIDEO_DIR")
    if not raw:
        raise RuntimeError("set TTHQ_VIDEO_DIR to a directory outside the repo")
    path = Path(raw)
    path.mkdir(parents=True, exist_ok=True)
    return path


def fetch(entry: dict, out_dir: Path) -> Path:
    target = out_dir / f"{entry['local']}_head.mp4"
    if target.exists():
        print(f"{target.name} already present, skipping")
        return target

    url = f"https://www.youtube.com/watch?v={entry['id']}"
    # Invoked as a module so it resolves from this interpreter's environment
    # rather than from PATH, which does not carry the venv Scripts directory
    # when the venv interpreter is called by absolute path.
    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "-f",
        entry["fmt"],
        "--download-sections",
        f"*0-{entry['seconds']}",
        "-o",
        str(target),
        url,
    ]
    ffmpeg_dir = os.environ.get("FFMPEG_DIR")
    if ffmpeg_dir:
        cmd[-1:-1] = ["--ffmpeg-location", ffmpeg_dir]
    print(" ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)
    return target


def main() -> int:
    out_dir = video_dir()
    for entry in ENTRIES:
        path = fetch(entry, out_dir)
        size_mb = path.stat().st_size / 1024**2
        print(f"{path.name}: {size_mb:.1f} MiB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
