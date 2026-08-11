"""Frame sets: the exact frames a number was computed over.

The problem this solves. `videos.in_tthq_split` holds one value per video, but
TTHQ divides the annotated frames of videos 01, 03 and 10 between val and test
with a seeded shuffle. A per video column can say "this video is held out of
training". It cannot say "these 743 frames are the test set", and reproduction
fidelity is a claim about exactly those 743 frames.

Why membership and not ranges. Measured on the real split, the 743 test frames
form 410 maximal contiguous runs, mean length 1.81 frames, and 761 of the 1484
adjacent annotated frame pairs flip between test and val. There is no range
structure to compress, because a shuffle is what produced it.

The digest is the part that matters. A foreign key says a set exists; a digest
says the set is the one that was measured. It is computed from `source_ref`
rather than from a database uuid, so the same membership has the same digest in
any database, including one rebuilt from scratch by a stranger in Phase 6.

`digest_of` here and `frame_set_digest` in migration 0001 must produce identical
output. `tests/test_frame_set.py` asserts it against fixed vectors, and
`tests/test_schema.py` asserts it against the database when one is reachable.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class Member:
    """One frame of a frame set, identified the way the digest identifies it."""

    source_ref: str  # videos.source_ref, e.g. the video_list.txt key "01"
    frame_idx: int

    def line(self) -> str:
        return f"{self.source_ref}:{self.frame_idx}"


def _sort_key(member: Member) -> tuple[bytes, int]:
    # C collation in the SQL function is byte ordering, so sort on the encoded
    # bytes rather than on the str. For the ASCII refs in use these agree, but
    # they stop agreeing the moment a source_ref carries a non-ASCII character,
    # and a digest that depends on the database's locale is not a digest.
    return (member.source_ref.encode("utf-8"), member.frame_idx)


def canonical_text(members: Iterable[Member]) -> str:
    """The exact bytes the digest is taken over.

    One line per frame, sorted, newline terminated including the last line. The
    trailing newline is not decoration: without it, the sets {"01:1", "01:12"}
    and {"01:11", "01:2"} are harder to keep distinct under concatenation.
    """
    ordered = sorted(set(members), key=_sort_key)
    return "".join(f"{m.line()}\n" for m in ordered)


def digest_of(members: Iterable[Member]) -> str:
    """sha256 of the canonical membership text, lowercase hex."""
    return hashlib.sha256(canonical_text(members).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class FrameSet:
    """A frame set as it will be written to the database.

    `frame_count` and `digest` are derived, never passed in, for the same reason
    the SQL computes them inside `freeze_frame_set`: a count someone typed is a
    claim, and a count taken from the rows is a fact.
    """

    name: str
    purpose: str
    ground_truth: str
    recipe: dict
    members: tuple[Member, ...]

    PURPOSES = ("evaluation", "labeling", "reproduction")

    def __post_init__(self) -> None:
        if self.purpose not in self.PURPOSES:
            raise ValueError(
                f"purpose must be one of {self.PURPOSES}, got {self.purpose!r}"
            )
        if not self.members:
            raise ValueError(
                f"frame set {self.name!r} has no members, so it names nothing"
            )
        if not self.ground_truth:
            raise ValueError(
                f"frame set {self.name!r} must say where its ground truth comes from"
            )

    @property
    def frame_count(self) -> int:
        return len(set(self.members))

    @property
    def digest(self) -> str:
        return digest_of(self.members)

    def videos(self) -> tuple[str, ...]:
        return tuple(sorted({m.source_ref for m in self.members}))
