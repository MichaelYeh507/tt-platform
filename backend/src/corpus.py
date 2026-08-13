"""The corpus manifest: what the footage is, and where a rebuilt copy lives.

`corpus/manifest.json` is committed and the media never is. Everything needed to
reproduce a file is in the manifest: source URL, format code, the cut range, the
expected resolution and frame rate. `fetch.py` reads this module; so does the
reproduction harness, so both agree on where a video is without either of them
hardcoding a filename.

Two shapes of local file, because two shapes of fetch are useful:

    {key}_cut.mp4    the whole range video_list.txt specifies
    {key}_head.mp4   only the opening seconds, enough for a known frame range

The head form is what makes evaluating the ball detection test split cost 185 MiB
instead of several gigabytes: the highest frame index the split needs in each
video is known before anything is downloaded. `resolve` prefers the full cut when
both are present, because it is a superset.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
MANIFEST_PATH = BACKEND_DIR / "corpus" / "manifest.json"

# video_list.txt numbers its 20 entries 01 through 206. A key at or above this
# is footage this project chose itself, for Phase 3 labeling, and TTHQ has no
# relationship to it at all: no annotations, no split membership, and nothing
# for `annotated` or `tthq_role` to describe. Keeping the two populations
# separable matters because the manifest is the contamination guard's first
# line, and "is this TTHQ" and "did the detector train on this" are different
# questions that happen to coincide for every entry below 300.
FIRST_PROJECT_KEY = 300


@dataclass(frozen=True)
class Entry:
    key: str
    title: str
    event: str
    source_group: str
    youtube_id: str
    url: str
    format: str
    width: int
    height: int
    fps: float
    cut: Optional[dict]
    duration_s: Optional[float]
    expected_frames: Optional[int]
    output: str
    annotated: bool
    in_tthq_split: str
    tthq_role: str
    frame_alignment_verified: bool
    note: Optional[str] = None

    @property
    def video_number(self) -> int:
        """The integer the TTHQ loader uses for this entry."""
        return int(self.key)

    @property
    def from_video_list(self) -> bool:
        """Whether this entry is one of TTHQ's, rather than this project's.

        False means TTHQ never saw this footage, so `annotated`, `tthq_role`
        and `in_tthq_split` describe an absent relationship rather than a
        train/holdout decision.
        """
        return self.video_number < FIRST_PROJECT_KEY

    def head_name(self) -> str:
        return f"{self.key}_head.mp4"

    def cut_name(self) -> str:
        return self.output

    def head_seconds(self, max_frame: int, margin_s: float = 5.0) -> int:
        """Seconds of footage needed to reach `max_frame`, plus a margin.

        The margin covers the container reporting a slightly different frame rate
        than the manifest, which costs a few megabytes and avoids a re-download.
        """
        import math

        return int(math.ceil(max_frame / self.fps + margin_s))


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def entries(path: Path = MANIFEST_PATH) -> dict[str, Entry]:
    raw = load_manifest(path)
    result: dict[str, Entry] = {}
    for item in raw["entries"]:
        result[item["key"]] = Entry(
            key=item["key"],
            title=item["title"],
            event=item.get("event", "none"),
            source_group=item["source_group"],
            youtube_id=item["youtube_id"],
            url=item["url"],
            format=item["format"],
            width=item["width"],
            height=item["height"],
            fps=float(item["fps"]),
            cut=item.get("cut"),
            duration_s=item.get("duration_s"),
            expected_frames=item.get("expected_frames"),
            output=item["output"],
            annotated=item["annotated"],
            in_tthq_split=item["in_tthq_split"],
            tthq_role=item["tthq_role"],
            frame_alignment_verified=item["frame_alignment_verified"],
            note=item.get("note"),
        )
    return result


def entry_for_video(number: int, path: Path = MANIFEST_PATH) -> Entry:
    """Look up by the integer id the TTHQ loader uses, e.g. 1 -> entry '01'."""
    for entry in entries(path).values():
        if entry.video_number == number:
            return entry
    raise KeyError(f"no manifest entry for video {number}")


def resolve(key: str, video_dir: Path) -> Optional[Path]:
    """The local file for this entry, full cut preferred, or None."""
    manifest_entries = entries()
    if key not in manifest_entries:
        raise KeyError(f"{key!r} is not in the manifest")
    entry = manifest_entries[key]
    for name in (entry.cut_name(), entry.head_name()):
        candidate = video_dir / name
        if candidate.exists():
            return candidate
    return None


def resolve_video_number(number: int, video_dir: Path) -> Optional[Path]:
    return resolve(entry_for_video(number).key, video_dir)
