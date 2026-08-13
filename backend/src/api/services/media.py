"""The labeling copy of a video, and why it is a different file.

A labeler steps frame by frame with J and L, which in a browser means setting
`currentTime` backwards and forwards by a fiftieth of a second. A backward seek
costs a decode from the previous keyframe, and broadcast footage from YouTube
carries keyframes seconds apart, so a single step back can decode hundreds of
frames. That is the difference between stepping feeling instant and feeling
broken, and Phase 3 has a throughput target that a broken stepper would decide.

So the labeling copy is re-encoded with a keyframe every `GOP_FRAMES` frames.

**It differs from the source in exactly one way.** No scaling, no frame rate
change, no trimming. That is a deliberate constraint rather than laziness: the
measurement Phase 4 makes is a boundary offset in frames, so anything that
changes which frame is which, or changes what a labeler can see when deciding, is
a change to the measurement. Keeping the difference to the keyframe interval
means the labeling copy and the source are the same footage, and the only claim
that has to be checked is that the frame count survived.

`-fps_mode passthrough` and `-sc_threshold 0` are the two flags carrying that
constraint. The first stops ffmpeg inserting or dropping frames to hit a target
rate, which is the usual way a re-encode silently renumbers everything after it.
The second stops scene change detection adding keyframes of its own, which does
not break frame identity but makes the interval irregular and the seek cost
unpredictable exactly at a cut, which is where a rally boundary tends to be.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.corpus import entries

# Measured 2026-08-12 by `scripts/measure_frame_identity.py`, in Chromium, over
# 120 backward single frame steps per interval, with the seek cost read from the
# browser and the size read from a 60 s slice of video 03:
#
#   gop    seek p50   seek p95   size vs source   frames exact
#     5      4.0 ms     5.5 ms                -        120/120
#    10      5.1 ms     7.3 ms            3.15x        120/120
#    25      8.3 ms    12.8 ms            1.90x        120/120
#    50     15.1 ms    21.9 ms            1.48x        120/120
#   125     23.4 ms    48.0 ms            1.25x        120/120
#   250     53.0 ms    76.0 ms                -        120/120
#
# Two things that measurement settled. **The keyframe interval does not affect
# frame identity at all**, 720 of 720 exact across every interval, so it buys
# nothing but seek speed and the only question is what a step costs against what
# the file costs. And one frame at 50 fps is 20 ms, so 25 is the largest interval
# whose p95 step still lands inside a frame time, which is the point past which a
# labeler could perceive it.
#
# This value was 10 before the measurement, chosen by reasoning about decode
# depth. That was not wrong about seek cost, it was 7.3 ms, but it paid 66 percent
# more disk than 25 for a difference of five milliseconds nobody can feel.
GOP_FRAMES = 25

# Suffix for the labeling copy. It sits beside the source rather than in a
# separate tree so that deleting a video's footage takes its labeling copy too,
# and so `--verify` reports on the original rather than on a derived file.
LABELING_SUFFIX = "_label.mp4"


class MediaError(RuntimeError):
    pass


def _environment() -> None:
    """Make `backend/.env` visible before reading a variable out of it.

    `fetch.py` had this exact defect and its comment records the symptom: the
    script read `os.environ` directly, so every variable living only in the
    dotenv file was invisible and the failure looked like an unset variable
    rather than an unread file. Both entry points into this module, the API
    process and the prepare script, reach it through here.
    """
    from src.db import _load_dotenv_once

    _load_dotenv_once()


def video_dir() -> Path:
    _environment()
    raw = os.environ.get("TTHQ_VIDEO_DIR")
    if not raw:
        raise MediaError(
            "TTHQ_VIDEO_DIR is not set, so there is nowhere to look for footage."
        )
    return Path(raw)


def ffmpeg_binary() -> str:
    _environment()
    configured = os.environ.get("FFMPEG_DIR")
    if configured:
        for name in ("ffmpeg.exe", "ffmpeg"):
            candidate = Path(configured) / name
            if candidate.exists():
                return str(candidate)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise MediaError(
        "ffmpeg was not found on PATH and FFMPEG_DIR does not contain it."
    )


def source_media_name(source_ref: str) -> Optional[str]:
    """The file a `source_ref` names, before re-encoding.

    A range fetch carries its range in the ref and has its own file. A plain key
    is the manifest cut, with the head as the fallback, which is the same
    preference `corpus.resolve` applies and for the same reason: the cut is a
    superset of the head.
    """
    if "@" in source_ref:
        key, _, token = source_ref.partition("@")
        return f"{key}_r{token}.mp4"
    manifest = entries()
    if source_ref not in manifest:
        return None
    return manifest[source_ref].cut_name()


def resolve_source(source_ref: str, directory: Optional[Path] = None) -> Optional[Path]:
    directory = directory or video_dir()
    name = source_media_name(source_ref)
    if name is None:
        return None
    candidate = directory / name
    if candidate.exists():
        return candidate
    if "@" not in source_ref:
        head = directory / f"{source_ref}_head.mp4"
        if head.exists():
            return head
    return None


def labeling_media_path(source_ref: str, directory: Optional[Path] = None) -> Path:
    directory = directory or video_dir()
    if "@" in source_ref:
        key, _, token = source_ref.partition("@")
        return directory / f"{key}_r{token}{LABELING_SUFFIX}"
    return directory / f"{source_ref}{LABELING_SUFFIX}"


def resolve_labeling_media(
    source_ref: str, directory: Optional[Path] = None
) -> Optional[Path]:
    """The labeling copy, or None. Never falls back to the source.

    The fallback is refused on purpose. Serving the original when the labeling
    copy is missing would work, slowly, and the throughput figure Phase 3 has to
    measure would then depend on which file happened to be on disk. A missing
    copy should be an error with a command in it, not a silent change of subject.
    """
    path = labeling_media_path(source_ref, directory)
    return path if path.exists() else None


@dataclass(frozen=True)
class Encode:
    source: Path
    destination: Path
    gop: int = GOP_FRAMES

    def command(self, ffmpeg: str) -> list[str]:
        return [
            ffmpeg,
            "-nostdin",
            "-y",
            "-i", str(self.source),
            # Frame identity. Neither of these is optional.
            "-fps_mode", "passthrough",
            "-sc_threshold", "0",
            # The keyframe interval, forced both ways so ffmpeg cannot choose a
            # longer one when the content is easy to predict.
            "-g", str(self.gop),
            "-keyint_min", str(self.gop),
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            # Format 299 is a video only DASH stream, so there is no audio to
            # keep. Stated rather than assumed: `-an` on a stream that did carry
            # audio would be discarding something a labeler might use.
            "-an",
            # Lets a browser start playing before the whole file is buffered.
            "-movflags", "+faststart",
            str(self.destination),
        ]


def frame_count(path: Path) -> Optional[int]:
    import cv2

    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        return None
    count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    capture.release()
    return count


def prepare(
    source_ref: str,
    directory: Optional[Path] = None,
    gop: int = GOP_FRAMES,
    force: bool = False,
) -> Path:
    """Write the labeling copy, and refuse to keep one that renumbered frames.

    The frame count check is the whole safety property. A re-encode that drops or
    duplicates a single frame shifts every label after it by one, silently, and
    the only symptom would be a boundary offset in Phase 4 that nobody could
    explain. If the counts disagree the output is deleted rather than left for
    someone to find later.
    """
    directory = directory or video_dir()
    source = resolve_source(source_ref, directory)
    if source is None:
        raise MediaError(
            f"no source media for {source_ref} under {directory}. Run fetch.py first."
        )

    destination = labeling_media_path(source_ref, directory)
    if destination.exists() and not force:
        # Present is not the same as complete. An encode that was interrupted
        # leaves a short file behind, and skipping on existence alone would
        # trust it forever: the labeler would reach the end of a clip early and
        # simply never see the rest of the footage, with nothing reporting why.
        # Same failure class as a truncated download, and the same answer.
        existing = frame_count(destination)
        if existing is not None and existing == frame_count(source):
            return destination
        destination.unlink(missing_ok=True)

    encode = Encode(source=source, destination=destination, gop=gop)
    subprocess.run(encode.command(ffmpeg_binary()), check=True)

    before, after = frame_count(source), frame_count(destination)
    if before is None or after is None:
        destination.unlink(missing_ok=True)
        raise MediaError(f"could not count frames for {source_ref} after encoding")
    if before != after:
        destination.unlink(missing_ok=True)
        raise MediaError(
            f"the labeling copy of {source_ref} has {after} frames where the "
            f"source has {before}. Every label after the first difference would "
            "be off by the same amount, so the copy has been deleted rather "
            "than kept."
        )
    return destination
