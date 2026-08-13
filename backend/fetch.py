"""Rebuild the corpus from an empty directory.

    python fetch.py --split test        the three videos the ball detection
                                        test split needs, heads only, 185 MiB
    python fetch.py --only 01,03,10     named entries, whole cut
    python fetch.py                     all 20 entries, whole cut, tens of GiB
    python fetch.py --verify            probe what is on disk against the manifest
    python fetch.py --register          write videos rows, needs DATABASE_URL
    python fetch.py --only 01 --range 00:10:00-end
                                        footage past the manifest section

Nothing this downloads is ever committed. Hard rule 4: the repository holds
provenance and this script, and the bytes live outside it, under TTHQ_VIDEO_DIR.

Three things are worth knowing before trusting the output.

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

Third, `--range` fetches footage the manifest does not describe, and what it
produces is a **different video** rather than more of an existing one. The
manifest fixes one ffmpeg range per entry and TTHQ's frame indices are relative
to the start of that range, so a clip beginning at 00:10:00 has its own frame 0
and its frame 100 is not video 01's frame 100. Recording it under the same
`source_ref` would make two label rows say the same thing and mean different
frames. So a range fetch gets its own `source_ref`, `01@600-1182`, its own file,
and a `.fetch.json` sidecar carrying the range it actually used, because the
committed manifest is provenance and a fetch must not rewrite it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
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


# HH:MM:SS, MM:SS or SS, with optional fractional seconds on the last field.
_TIMECODE = re.compile(r"^(?:(?:(\d+):)?(\d+):)?(\d+(?:\.\d+)?)$")


def parse_timecode(text: str) -> float:
    """Seconds from a timecode. Accepts HH:MM:SS, MM:SS and SS."""
    match = _TIMECODE.match(text.strip())
    if not match:
        raise SystemExit(
            f"cannot read {text!r} as a timecode. Use HH:MM:SS, MM:SS or seconds."
        )
    hours, minutes, seconds = match.groups()
    return float(seconds) + 60 * int(minutes or 0) + 3600 * int(hours or 0)


def _compact(seconds: float) -> str:
    """Seconds as a token safe to put in a source_ref and a filename.

    Deliberately not a timecode. `frame_sets` digests one line per frame as
    "source_ref:frame_idx", so a colon inside a source_ref puts a second
    separator into a canonical form whose whole job is to be unambiguous.
    """
    return f"{seconds:.3f}".rstrip("0").rstrip(".")


@dataclass(frozen=True)
class Range:
    """An ffmpeg range that overrides the manifest's.

    `end_s` is None for "to the end of the source", which is the common case
    when taking everything past an annotated section. The length is then not
    known until the file is probed, so `expected_frames` returns None rather
    than guessing.
    """

    start_s: float
    end_s: Optional[float]
    raw: str

    def __post_init__(self) -> None:
        if self.start_s < 0:
            raise SystemExit(f"range start is negative: {self.raw!r}")
        if self.end_s is not None and self.end_s <= self.start_s:
            raise SystemExit(
                f"range {self.raw!r} ends at or before it starts, so it selects "
                "no footage"
            )

    @property
    def token(self) -> str:
        end = _compact(self.end_s) if self.end_s is not None else "end"
        return f"{_compact(self.start_s)}-{end}"

    def source_ref(self, key: str) -> str:
        return f"{key}@{self.token}"

    def file_name(self, key: str) -> str:
        return f"{key}_r{self.token}.mp4"

    def section(self) -> str:
        """The --download-sections argument. yt-dlp spells open ended `inf`."""
        end = _compact(self.end_s) if self.end_s is not None else "inf"
        return f"*{_compact(self.start_s)}-{end}"

    def expected_frames(self, fps: float) -> Optional[int]:
        if self.end_s is None:
            return None
        return round((self.end_s - self.start_s) * fps)


def parse_range(text: str) -> Range:
    """`START-END`, where END may be `end` or `inf` for the rest of the source.

    Split on the last hyphen rather than the first, so a timecode is never
    mistaken for a separator. Timecodes here carry no sign.
    """
    raw = text.strip()
    if "-" not in raw:
        raise SystemExit(
            f"--range {raw!r} needs a start and an end, e.g. 00:10:00-00:19:42 "
            "or 00:10:00-end"
        )
    start_text, _, end_text = raw.rpartition("-")
    if not start_text:
        raise SystemExit(f"--range {raw!r} has no start")
    end_text = end_text.strip().lower()
    end_s = None if end_text in ("end", "inf", "") else parse_timecode(end_text)
    return Range(start_s=parse_timecode(start_text), end_s=end_s, raw=raw)


@dataclass(frozen=True)
class Target:
    """One thing to fetch, in one of the three shapes this script produces.

    Exactly one of `max_frame` and `rng` is ever set. A tuple carried these
    while there were two shapes; a third is where that stops reading clearly.
    """

    entry: Entry
    max_frame: Optional[int] = None  # a head, this many frames of it
    rng: Optional[Range] = None      # a range the manifest does not describe

    @property
    def shape(self) -> str:
        if self.rng is not None:
            return "range"
        return "head" if self.max_frame is not None else "cut"

    @property
    def source_ref(self) -> str:
        """What `videos.source_ref` and the frame set digest call this footage.

        A head is a prefix of the cut, so the same frame index means the same
        frame in both and they share a ref. A range does not start where the cut
        starts, so it does not.
        """
        if self.rng is not None:
            return self.rng.source_ref(self.entry.key)
        return self.entry.key

    @property
    def file_name(self) -> str:
        if self.rng is not None:
            return self.rng.file_name(self.entry.key)
        if self.max_frame is not None:
            return self.entry.head_name()
        return self.entry.cut_name()

    def archive_name(self) -> str:
        """The whole source, downloaded once so ranges can be cut locally."""
        return f"{self.entry.key}_full.mp4"

    def describe(self) -> str:
        if self.rng is not None:
            end = (
                f"{self.rng.end_s:g} s" if self.rng.end_s is not None
                else "end of source"
            )
            return f"range, {self.rng.start_s:g} s to {end}"
        if self.max_frame is not None:
            return f"head, {self.entry.head_seconds(self.max_frame)} s"
        return "whole cut"


def split_frame_bounds(mode: str) -> dict[int, int]:
    """Highest frame index each video needs for a TTHQ ball detection split.

    Reads the annotation archive, not the video, so this is known before a byte
    is downloaded. Requires TTHQ_ANN_DIR.
    """
    from tthq_split import build_split, frames_needed

    samples = build_split(mode, use_invisible=False)
    return {video: max(frames) for video, frames in frames_needed(samples).items()}


def select(args, all_entries: dict[str, Entry]) -> list[Target]:
    """What to fetch, as Targets."""
    if args.range:
        # One range against one entry. Applying a single range to several
        # entries would mean different footage in each, since the sources are
        # different lengths, so the argument would not say what it looks like
        # it says.
        if not args.only:
            raise SystemExit("--range needs --only with one manifest key")
        keys = [k.strip() for k in args.only.split(",") if k.strip()]
        if len(keys) != 1:
            raise SystemExit(
                f"--range takes exactly one key, got {len(keys)}: {', '.join(keys)}. "
                "A single range against several sources means different footage "
                "in each."
            )
        if keys[0] not in all_entries:
            raise SystemExit(f"not in the manifest: {keys[0]}")
        return [Target(entry=all_entries[keys[0]], rng=parse_range(args.range))]

    if args.split:
        bounds = split_frame_bounds(args.split)
        chosen = []
        for number, max_frame in sorted(bounds.items()):
            match = [e for e in all_entries.values() if e.video_number == number]
            if not match:
                raise SystemExit(f"split needs video {number}, absent from the manifest")
            chosen.append(Target(entry=match[0], max_frame=max_frame))
        return chosen

    if args.only:
        keys = [k.strip() for k in args.only.split(",") if k.strip()]
        missing = [k for k in keys if k not in all_entries]
        if missing:
            raise SystemExit(f"not in the manifest: {', '.join(missing)}")
        return [Target(entry=all_entries[k]) for k in keys]

    return [Target(entry=entry) for entry in all_entries.values()]


def sidecar_path(video_path: Path) -> Path:
    return video_path.with_suffix(".fetch.json")


def write_sidecar(
    target: Target, video_path: Path, actual_frames: Optional[int] = None
) -> Path:
    """Record the range this fetch used, beside the bytes it produced.

    The manifest is committed provenance and describes one fixed range per
    entry, so a fetch that used a different one has nowhere in it to say so.
    Writing the range next to the file keeps the two together even for someone
    who never opens the database.
    """
    entry = target.entry
    rng = target.rng
    payload = {
        "manifest_key": entry.key,
        "source_ref": target.source_ref,
        "shape": target.shape,
        "youtube_id": entry.youtube_id,
        "url": entry.url,
        "format": entry.format,
        "fps": entry.fps,
        "in_tthq_split": entry.in_tthq_split,
        "manifest_cut": entry.cut,
        "range": None if rng is None else {
            "raw": rng.raw,
            "start_s": rng.start_s,
            "end_s": rng.end_s,
            "section": rng.section(),
            "expected_frames": rng.expected_frames(entry.fps),
        },
        # What the fetch actually produced, which is not the same as what was
        # asked for and is the number a refetch has to reproduce. See the note.
        "actual_frames": actual_frames,
        "note": (
            "Frame indices in this file are relative to its own first frame, "
            "not to the manifest cut. That is why it carries its own source_ref."
        ),
        "reproducibility": (
            "A range with a nonzero start cannot begin mid GOP, so ffmpeg seeks "
            "to the keyframe at or before it and the file starts slightly early. "
            "Measured 2026-08-12: 81 frames early on one ten minute range. That "
            "means actual_frames is the fetch's own answer rather than a "
            "property of the request, and a refetch landing on a different "
            "keyframe would shift every frame index in this file. Labels are "
            "written against these indices, so a refetch that does not reproduce "
            "actual_frames invalidates them. Check this number before reusing "
            "labels against re-fetched media."
        ),
    }
    path = sidecar_path(video_path)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def expected_frames_for(target: Target) -> Optional[int]:
    """How many frames this fetch should produce, or None when unknowable.

    A head is deliberately short and an open ended range has no declared length,
    so neither has an expectation to check against.
    """
    if target.shape == "cut":
        return target.entry.expected_frames
    if target.shape == "range":
        return target.rng.expected_frames(target.entry.fps)
    return None


def frames_on_disk(path: Path) -> Optional[int]:
    info = probe(path)
    return None if "error" in info else info["frames"]


# Too few frames and too many are opposite problems, so they get opposite
# tolerances.
#
# **Too few is truncation and is dangerous**, because a short file looks like
# usable footage and fails at inference rather than here. One second, matching
# `verify`.
#
# **Too many is a keyframe boundary and is harmless.** A range starting at a
# nonzero offset cannot begin mid GOP, so ffmpeg seeks to the keyframe at or
# before the requested time and the file starts slightly early. Measured
# 2026-08-12 on `10 --range 00:05:00-00:15:00`: 30,081 frames for a requested
# 30,000, which is 1.6 s of overshoot. Broadcast keyframe intervals reach several
# seconds, so the bound is generous. The extra frames are real footage and the
# only thing they cost is that the range's frame 0 is not exactly its nominal
# start time.
UNDERSHOOT_TOLERANCE_S = 1.0
KEYFRAME_OVERSHOOT_TOLERANCE_S = 15.0


def is_complete(target: Target, path: Path) -> tuple[bool, str]:
    """Whether a fetched file holds the footage that was asked for.

    This exists because a truncated download is silent. Observed 2026-08-12 on
    entry 301: ffmpeg lost its HTTPS connection mid stream, logged
    `IO error: Error number -10054`, wrote 60 seconds of a 30 minute request and
    **exited 0**. yt-dlp reported success and this script accepted it. The
    `--retries` and `--fragment-retries` flags did not help, because they govern
    yt-dlp's own downloader and a `--download-sections` fetch is remuxed by
    ffmpeg, which has its own connection and its own failure.
    """
    expected = expected_frames_for(target)
    if expected is None:
        return True, "no declared frame count to check against"
    actual = frames_on_disk(path)
    if actual is None:
        return False, "could not be opened by the decoder"

    fps = target.entry.fps
    short_by = expected - actual
    if short_by > UNDERSHOOT_TOLERANCE_S * fps:
        return False, f"{actual} frames, expected {expected}, short by {short_by}"

    # A cut starts at 00:00:00 and has no keyframe to seek back to, so it is
    # held to the tight bound in both directions.
    over_bound = (
        KEYFRAME_OVERSHOOT_TOLERANCE_S if target.shape == "range"
        else UNDERSHOOT_TOLERANCE_S
    )
    over_by = actual - expected
    if over_by > over_bound * fps:
        return False, f"{actual} frames, expected {expected}, over by {over_by}"

    if over_by > 0:
        return True, (
            f"{actual} frames, expected {expected}, {over_by} extra from the "
            "keyframe the range starts on"
        )
    return True, f"{actual} frames, expected {expected}"


def download_whole(entry: Entry, out_dir: Path, dry_run: bool) -> Path:
    """The entire source, with no `--download-sections`.

    This exists because ranges could not be fetched reliably. Measured
    2026-08-12 on this network: five of six ten minute range requests failed all
    three attempts, with truncations at 17,360 and 25,079 frames of a requested
    30,000 and 403s in between.

    The cause is structural rather than bad luck. `--download-sections` hands
    the job to ffmpeg, which opens **one** HTTPS connection for the whole range
    and has no notion of a fragment to retry, so any reset loses everything
    after it. Without that flag yt-dlp uses its own fragmented downloader, where
    `--retries` and `--fragment-retries` are the flags that already exist and
    already work. So the network is touched once per source rather than once per
    range, and the cutting happens locally where nothing can time out.
    """
    path = out_dir / f"{entry.key}_full.mp4"
    if path.exists():
        print(f"  {path.name} already present, skipping")
        return path

    cmd = [sys.executable, "-m", "yt_dlp", "-f", entry.format]
    cmd += ["--retries", "20", "--fragment-retries", "20", "--no-continue"]
    located = ffmpeg_dir()
    if located:
        cmd += ["--ffmpeg-location", located]
    cmd += ["-o", str(path), entry.url]

    print("  " + " ".join(cmd), flush=True)
    if dry_run:
        return path
    subprocess.run(cmd, check=True)
    return path


def cut_locally(target: Target, archive: Path, out_dir: Path) -> Path:
    """Cut a range out of an already downloaded source, with ffmpeg.

    Re-encodes rather than stream copying. A stream copy can only cut on a
    keyframe, so it would move the start of the range by up to a whole GOP and
    the file's frame 0 would not be where it was asked to be. Re-encoding costs
    time and produces exactly the requested frames.
    """
    rng = target.rng
    path = out_dir / target.file_name
    ffmpeg = ffmpeg_dir()
    binary = str(Path(ffmpeg) / "ffmpeg.exe") if ffmpeg else "ffmpeg"

    cmd = [binary, "-nostdin", "-y", "-ss", _compact(rng.start_s)]
    if rng.end_s is not None:
        cmd += ["-to", _compact(rng.end_s)]
    cmd += [
        "-i", str(archive),
        # Same two flags the labeling re-encode uses, and for the same reason:
        # nothing may insert or drop a frame.
        "-fps_mode", "passthrough",
        "-sc_threshold", "0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-an",
        str(path),
    ]
    print("  cutting locally from " + archive.name, flush=True)
    subprocess.run(cmd, check=True, capture_output=True)
    return path


def download(
    target: Target, out_dir: Path, dry_run: bool,
    attempts: int = 3, backoff_s: float = 5.0,
) -> Path:
    entry = target.entry
    path = out_dir / target.file_name

    # A range is cut from the local archive whenever there is one, because
    # asking the server for a range is the thing that does not work. See
    # `download_whole`.
    if target.rng is not None and not path.exists():
        archive = out_dir / target.archive_name()
        if archive.exists():
            if dry_run:
                print(f"  would cut {path.name} from {archive.name}")
                return path
            cut_locally(target, archive, out_dir)
            complete, detail = is_complete(target, path)
            if not complete:
                path.unlink(missing_ok=True)
                raise SystemExit(f"local cut of {path.name} is wrong: {detail}")
            print(f"  {detail}")
            print(f"  wrote {write_sidecar(target, path, frames_on_disk(path)).name}")
            return path

    if target.rng is not None:
        section = target.rng.section()
    elif target.max_frame is not None:
        section = f"*0-{entry.head_seconds(target.max_frame)}"
    elif entry.cut:
        section = f"*{entry.cut['start']}-{entry.cut['end']}"
    else:
        section = None  # whole video, the manifest specifies no cut

    if path.exists():
        print(f"  {path.name} already present, skipping")
        if target.rng is not None and not sidecar_path(path).exists():
            # The bytes survived a run that predates the sidecar, or one that
            # was interrupted after the download. Provenance is the whole point
            # of a range fetch, so restore it rather than leaving the file
            # indistinguishable from a cut.
            write_sidecar(target, path, frames_on_disk(path))
            print(f"  wrote missing {sidecar_path(path).name}")
        return path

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
    cmd += ["-o", str(path), entry.url]

    print("  " + " ".join(cmd), flush=True)
    if dry_run:
        return path

    # Two failure modes, both observed on 2026-08-12 and both transient, so both
    # are retried by the same loop.
    #
    # A hard failure: yt-dlp exits non zero. Seen as `HTTP error 403 Forbidden`
    # on the googlevideo URL, which is signed, client specific and short lived,
    # so a long section fetch can outlive the URL that started it.
    #
    # A silent failure: yt-dlp exits zero and the file is short, because
    # `--download-sections` is remuxed by ffmpeg, ffmpeg lost the connection mid
    # stream, and it wrote what it had. `--retries` does not cover this, because
    # that flag governs yt-dlp's downloader rather than ffmpeg's.
    #
    # Only the second is dangerous, because only the second produces footage
    # that looks usable. The first is retried because not retrying it would mean
    # a whole corpus rebuild falls over on one expired URL.
    for attempt in range(1, attempts + 1):
        last: str
        try:
            subprocess.run(cmd, check=True)
        except subprocess.CalledProcessError as exc:
            last = f"yt-dlp exited {exc.returncode}"
            complete = False
        else:
            complete, last = is_complete(target, path)

        if complete:
            if attempt > 1:
                print(f"  attempt {attempt} produced a complete file: {last}")
            break

        # A partial file is worse than a slow one, and it fails at inference
        # rather than here. Remove it so a retry cannot skip it as "already
        # present" and so a run that gives up leaves nothing to mistake for
        # good footage.
        print(f"  INCOMPLETE on attempt {attempt} of {attempts}: {last}")
        path.unlink(missing_ok=True)
        if attempt == attempts:
            raise SystemExit(
                f"{path.name} could not be fetched completely in {attempts} "
                f"attempts. Last result: {last}. Both known causes are "
                "transient: a mid stream connection reset, which ffmpeg reports "
                "without a non zero exit code, and an expired signed URL, which "
                "arrives as a 403. Re-running is the first thing to try."
            )
        # A fresh extraction on the next attempt needs the old signed URL to
        # have been given up on, and a moment also backs off a rate limit.
        time.sleep(backoff_s * attempt)

    if target.rng is not None:
        written = write_sidecar(target, path, frames_on_disk(path))
        print(f"  wrote {written.name}")
    return path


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


def verify(target: Target, path: Path) -> tuple[bool, list[str]]:
    """Check a fetched file against what was asked for. Returns (ok, problems)."""
    entry = target.entry
    info = probe(path)
    problems: list[str] = []
    if "error" in info:
        return False, [info["error"]]

    if (info["width"], info["height"]) != (entry.width, entry.height):
        problems.append(
            f"resolution {info['width']}x{info['height']}, "
            f"manifest says {entry.width}x{entry.height}"
        )
    # Frame rate is the field that silently breaks frame indexing, so it is
    # compared tightly. 0.01 covers 30000/1001 style rationals.
    if abs(info["fps"] - entry.fps) > 0.01:
        problems.append(f"fps {info['fps']}, manifest says {entry.fps}")

    # What the frame count is checked against depends on what was asked for. A
    # head is short by design and a range is not described by the manifest at
    # all, so only a cut can be held to the manifest's expected_frames.
    if target.shape == "cut" and entry.expected_frames:
        # A whole cut should land within a second of the specified duration.
        drift = abs(info["frames"] - entry.expected_frames)
        if drift > entry.fps:
            problems.append(
                f"{info['frames']} frames, manifest expects "
                f"{entry.expected_frames} (drift {drift})"
            )
    elif target.shape == "range":
        # One implementation of the frame count rule, not two. `is_complete`
        # allows keyframe overshoot and refuses truncation, and duplicating that
        # asymmetry here is how the two would come to disagree.
        complete, detail = is_complete(target, path)
        if not complete:
            problems.append(f"the requested range {target.rng.raw}: {detail}")
        if not sidecar_path(path).exists():
            problems.append(
                f"{sidecar_path(path).name} is missing, so the range this file "
                "was cut with is recorded nowhere"
            )

    return not problems, problems


def resolve_owner(requested: Optional[str]) -> Optional[str]:
    """The profile to record as `videos.created_by`, or None.

    This matters more than it looks. `owns_video` in `0002_rls.sql` is
    `created_by = auth.uid()`, and every policy on the pipeline tables reaches an
    owner through it, so **a video row with a null `created_by` is invisible to
    every signed in user**. Registering without an owner produces rows that exist
    and that the labeling tool cannot see, which reads as a broken fetch rather
    than as a missing column.

    With no `--owner` given, the single profile in the database is used when
    there is exactly one, because that is the case on this machine and guessing
    wrongly is impossible. Two or more, and it asks rather than picking.
    """
    from src.db import connect

    if requested:
        return requested

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("select id, display_name from profiles order by created_at")
            profiles = cur.fetchall()

    if not profiles:
        print(
            "  no profiles exist, so created_by will be null and the rows will "
            "be invisible to row level security. Sign in through the labeling "
            "tool once to create a profile, then re-run with --register."
        )
        return None
    if len(profiles) == 1:
        print(f"  owner: the only profile, {profiles[0][1]}")
        return profiles[0][0]

    raise SystemExit(
        "several profiles exist, so --owner is required. Rows written without "
        "one are invisible to row level security. Profiles:\n  "
        + "\n  ".join(f"{pid}  {name}" for pid, name in profiles)
    )


def register(rows: list[dict], owner: Optional[str]) -> None:
    """Write videos rows. Idempotent through the (source_kind, source_ref) index."""
    from src.db import connect

    with connect() as conn:
        for row in rows:
            conn.execute(
                """
                insert into videos (source_kind, source_ref, manifest_key, source_url,
                                    fps, width, height, duration_s, frame_count,
                                    in_tthq_split, fetch_params, created_by)
                values ('tthq', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (source_kind, source_ref) do update
                   set fps = excluded.fps,
                       width = excluded.width,
                       height = excluded.height,
                       duration_s = excluded.duration_s,
                       frame_count = excluded.frame_count,
                       in_tthq_split = excluded.in_tthq_split,
                       fetch_params = excluded.fetch_params,
                       -- Never clear an existing owner: a re-register after a
                       -- re-fetch must not make rows disappear from the tool.
                       created_by = coalesce(excluded.created_by, videos.created_by)
                """,
                (
                    # source_ref identifies the footage and differs from the
                    # manifest key for a range fetch; manifest_key stays the key
                    # so a range row can still be traced back to its entry.
                    row["source_ref"], row["key"], row["url"], row["fps"],
                    row["width"], row["height"], row["duration_s"],
                    row["frame_count"], row["in_tthq_split"],
                    json.dumps(row["fetch_params"]), owner,
                ),
            )
        conn.commit()
    print(f"registered {len(rows)} videos rows")
    if owner is None:
        print(
            "  WARNING: created_by is null on any new row, so the labeling tool "
            "will not see it. Re-run with --owner once a profile exists."
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("test", "val"),
                        help="fetch only what a TTHQ ball detection split needs, heads only")
    parser.add_argument("--only", help="comma separated manifest keys, e.g. 01,03,10")
    parser.add_argument(
        "--range", metavar="START-END",
        help="override the manifest range, e.g. 00:10:00-00:19:42 or 00:10:00-end. "
             "Needs --only with one key. The result is a separate video with its "
             "own source_ref, because its frame 0 is not the cut's frame 0",
    )
    parser.add_argument("--verify", action="store_true",
                        help="probe what is on disk and compare against the manifest")
    parser.add_argument("--verify-only", action="store_true",
                        help="verify without downloading anything")
    parser.add_argument("--register", action="store_true",
                        help="write videos rows, needs DATABASE_URL")
    parser.add_argument(
        "--owner",
        help="profile uuid to record as videos.created_by. Row level security "
             "reaches an owner through this column, so a row without one is "
             "invisible to every signed in user. Defaults to the only profile "
             "when there is exactly one",
    )
    parser.add_argument(
        "--whole", action="store_true",
        help="download the entire source once, with no --download-sections, so "
             "ranges can be cut from it locally. Far more reliable: yt-dlp's own "
             "fragmented downloader honours --retries, while a sectioned fetch "
             "is remuxed by ffmpeg over one connection with no fragment retry",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    out_dir = video_dir()
    all_entries = entries()
    chosen = select(args, all_entries)

    print(f"corpus dir: {out_dir}")
    print(f"{len(chosen)} of {len(all_entries)} manifest entries selected\n")

    rows: list[dict] = []
    failures = 0

    if args.whole:
        for target in chosen:
            entry = target.entry
            print(f"{entry.key}  {entry.title}  (whole source)")
            archive = download_whole(entry, out_dir, args.dry_run)
            if not args.dry_run:
                info = probe(archive)
                print(f"  {archive.name}: {info}")
        print("\ndone")
        return 0

    for target in chosen:
        entry = target.entry
        print(f"{entry.key}  {entry.title}  ({target.describe()})")

        if args.verify_only:
            # A range names one exact file; the cut/head preference `resolve`
            # applies would silently verify different footage.
            if target.rng is not None:
                candidate = out_dir / target.file_name
                path = candidate if candidate.exists() else None
            else:
                path = resolve(entry.key, out_dir)
            if path is None:
                print("  absent")
                failures += 1
                continue
        else:
            path = download(target, out_dir, args.dry_run)
            if args.dry_run:
                continue

        if args.verify or args.verify_only:
            ok, problems = verify(target, path)
            info = probe(path)
            print(f"  {path.name}: {info}")
            if ok:
                print("  matches the manifest" if target.shape != "range"
                      else "  matches the requested range")
            else:
                failures += 1
                for problem in problems:
                    print(f"  MISMATCH: {problem}")
            rows.append({
                "key": entry.key,
                "source_ref": target.source_ref,
                "url": entry.url, "fps": info.get("fps"),
                "width": info.get("width"), "height": info.get("height"),
                "duration_s": (info["frames"] / info["fps"]) if info.get("fps") else None,
                "frame_count": info.get("frames"),
                "in_tthq_split": entry.in_tthq_split,
                "fetch_params": {
                    "format": entry.format, "cut": entry.cut,
                    "shape": target.shape,
                    "frame_alignment_verified": (
                        # A range does not start where the annotations start, so
                        # whatever was verified about the cut says nothing about
                        # it. Nothing has checked this footage against a frame
                        # index, and there is no annotation to check it with.
                        False if target.rng is not None
                        else entry.frame_alignment_verified
                    ),
                    "range": None if target.rng is None else {
                        "raw": target.rng.raw,
                        "start_s": target.rng.start_s,
                        "end_s": target.rng.end_s,
                    },
                },
            })
        else:
            print(f"  {path.name}: {path.stat().st_size / 1024**2:.1f} MiB")

    if args.register:
        if not rows:
            print("\nnothing to register; --register needs --verify to probe the files")
            return 1
        register(rows, resolve_owner(args.owner))

    if failures:
        print(f"\n{failures} entries did not match the manifest")
        return 1
    print("\ndone")
    return 0


if __name__ == "__main__":
    sys.exit(main())
