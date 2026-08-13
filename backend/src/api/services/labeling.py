"""Which frames Phase 3 is allowed to label, and why some are not.

Rally segmentation's thresholds that are not physical were chosen by looking at
the head clips of videos 01, 03 and 10. `PROJECT-STATE.md` states it plainly:
the exit gap of 25 frames was fitted to dropouts measured on those clips, the
support rule of half a span was added after seeing spans held up by a third of
their frames, and `MIN_SPAN_FRAMES` was left at 10 specifically because the
argument for raising it came from looking at which spans it removed.

So those frames are a development set. A Phase 4 measurement drawn from them
would report a rule on the data that produced it, and would be optimistic by an
amount nothing can estimate afterwards. The remedy costs nothing, because Phase 3
needs footage past the heads anyway: there are only 15,023 head frames against a
target that needs upwards of 155,000.

**This is enforced here rather than left to the labeling UI.** A convention in a
frontend is one refactor away from being untrue, and the cost of it silently
lapsing is a frozen label set that looks exactly like a good one. The check is in
the write path, so a label inside a development range is refused whatever asked
for it.

The frame counts are what the head clips actually decode to, recorded in
`PROJECT-STATE.md` and not the nominal `head_seconds` of the fetch.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

# Frames [0, n) of each manifest key were spent as rally segmentation's
# development set. Measured from the head clips on disk, not computed from fps.
DEVELOPMENT_HEAD_FRAMES: dict[str, int] = {
    "01": 7851,
    "03": 871,
    "10": 6301,
}

_DEVELOPMENT_REASON = (
    "frames 0 to {last} of source {key} are the head clip rally segmentation's "
    "thresholds were chosen on, so a label here would be Phase 4 reporting on "
    "its own development data"
)

# `01@600-end` is a range fetch of manifest key 01. Its own frame 0 is a long
# way into the source, so nothing in it is a development frame.
_RANGE_REF = re.compile(r"^(?P<key>[^@]+)@(?P<token>.+)$")


@dataclass(frozen=True)
class LabelWindow:
    """Where labeling may start in one video, and why not earlier."""

    source_ref: str
    first_labelable_frame: int
    reason: Optional[str]

    def allows(self, frame_idx: int) -> bool:
        return frame_idx >= self.first_labelable_frame


def manifest_key_of(source_ref: str) -> str:
    """The manifest entry a `source_ref` belongs to.

    A cut and a head share the manifest key as their ref. A range fetch carries
    `key@start-end`, because its frame 0 is not the cut's frame 0.
    """
    match = _RANGE_REF.match(source_ref)
    return match.group("key") if match else source_ref


def is_range_ref(source_ref: str) -> bool:
    return _RANGE_REF.match(source_ref) is not None


def label_window(source_ref: str) -> LabelWindow:
    """Where labeling may begin in this video.

    A range fetch is unrestricted even when its manifest key has a development
    head, because the range starts past the section the head is the front of and
    its own frame numbering starts at its own first frame. Treating `01@600-end`
    as though its frame 0 were video 01's frame 0 would throw away 7,851 frames
    of perfectly good footage for a reason that does not apply to it.
    """
    if is_range_ref(source_ref):
        return LabelWindow(source_ref, 0, None)

    key = manifest_key_of(source_ref)
    head = DEVELOPMENT_HEAD_FRAMES.get(key)
    if head is None:
        return LabelWindow(source_ref, 0, None)
    return LabelWindow(
        source_ref,
        head,
        _DEVELOPMENT_REASON.format(last=head - 1, key=key),
    )


class DevelopmentFrameError(ValueError):
    """A label was aimed at footage a threshold was chosen on."""


def check_labelable(source_ref: str, frame_idx: int) -> None:
    """Raise if this frame is inside a development range."""
    window = label_window(source_ref)
    if window.allows(frame_idx):
        return
    raise DevelopmentFrameError(
        f"frame {frame_idx} of {source_ref} is not labelable: {window.reason}. "
        f"Labeling starts at frame {window.first_labelable_frame}."
    )
