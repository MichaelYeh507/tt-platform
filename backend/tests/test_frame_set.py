"""Frame sets, and the digest that makes one permanent.

The digest is the load bearing part. A foreign key says an eval_runs row points
at some set; the digest says it points at the set that was measured. So the
tests that matter are the ones asserting the canonical form is exactly what it
claims to be, byte for byte, because migration 0001 computes the same thing in
SQL and the two must never drift apart.
"""

from __future__ import annotations

import hashlib
import os

import pytest

from src.eval.frame_set import FrameSet, Member, canonical_text, digest_of


def test_canonical_text_is_sorted_newline_terminated_lines():
    members = [Member("03", 7), Member("01", 12), Member("01", 2)]
    assert canonical_text(members) == "01:2\n01:12\n03:7\n"


def test_frame_index_sorts_numerically_not_lexically():
    # "12" < "2" as text. A lexical sort here would give a different digest from
    # the SQL, which orders by an int column.
    assert canonical_text([Member("01", 12), Member("01", 2)]) == "01:2\n01:12\n"


def test_source_ref_sorts_by_bytes():
    # C collation in SQL is byte ordering. Underscore (0x5f) sorts after all
    # digits and uppercase letters, and a locale aware collation would disagree.
    text = canonical_text([Member("b", 1), Member("A", 1), Member("_", 1)])
    assert text == "A:1\n_:1\nb:1\n"


def test_digest_is_sha256_of_the_canonical_text():
    members = [Member("01", 1), Member("01", 2)]
    expected = hashlib.sha256(b"01:1\n01:2\n").hexdigest()
    assert digest_of(members) == expected
    # Stated literally as well, so a change to the canonical form fails here
    # rather than silently agreeing with a recomputed expectation.
    assert digest_of(members) == (
        "7936b32bacd14fdabb03ccd1e748a61c478da2d8cddc50fab754394021f340ac"
    )


def test_order_of_input_does_not_change_the_digest():
    forward = [Member("01", 1), Member("03", 9), Member("10", 4)]
    assert digest_of(forward) == digest_of(list(reversed(forward)))


def test_duplicates_do_not_change_the_digest():
    once = [Member("01", 1), Member("01", 2)]
    twice = once + [Member("01", 1)]
    assert digest_of(once) == digest_of(twice)


def test_adding_one_frame_changes_the_digest():
    base = [Member("01", 1), Member("01", 2)]
    assert digest_of(base) != digest_of(base + [Member("01", 3)])


def test_same_frame_index_in_a_different_video_is_a_different_set():
    assert digest_of([Member("01", 5)]) != digest_of([Member("10", 5)])


def test_frame_count_counts_distinct_frames():
    fs = FrameSet(
        name="t", purpose="evaluation", ground_truth="hand", recipe={},
        members=(Member("01", 1), Member("01", 1), Member("01", 2)),
    )
    assert fs.frame_count == 2


def test_an_empty_frame_set_is_refused():
    with pytest.raises(ValueError, match="names nothing"):
        FrameSet(name="t", purpose="evaluation", ground_truth="hand",
                 recipe={}, members=())


def test_a_frame_set_must_say_where_its_ground_truth_came_from():
    with pytest.raises(ValueError, match="ground truth"):
        FrameSet(name="t", purpose="evaluation", ground_truth="",
                 recipe={}, members=(Member("01", 1),))


def test_unknown_purpose_is_refused():
    with pytest.raises(ValueError, match="purpose"):
        FrameSet(name="t", purpose="whatever", ground_truth="hand",
                 recipe={}, members=(Member("01", 1),))


# ---------------------------------------------------------------- the real split

needs_annotations = pytest.mark.skipif(
    not os.environ.get("TTHQ_ANN_DIR"),
    reason="TTHQ_ANN_DIR is not set, so the annotation archive is unavailable",
)


@needs_annotations
def test_the_tthq_test_split_is_expressible_as_a_frame_set():
    """The requirement Task 0 exists for: name those 743 frames, exactly."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from tthq_split import build_split

    samples = build_split("test", use_invisible=False)
    fs = FrameSet(
        name="tthq_balldetection_test_v1",
        purpose="reproduction",
        ground_truth="TTHQ ball centre annotations, tthq_annotation.zip",
        recipe={
            "loader": "balldetection/dataset.py class TTHQ",
            "val_test_vids": [1, 3, 10],
            "shuffle": "numpy RandomState(0)",
            "half": "second",
            "use_invisible": False,
        },
        members=tuple(
            Member(f"{s.video:02d}", s.frame) for s in samples
        ),
    )

    assert fs.frame_count == 743
    assert fs.videos() == ("01", "03", "10")
    assert len(fs.digest) == 64


@needs_annotations
def test_the_test_and_val_splits_get_different_digests():
    """They draw from the same three videos, so only membership separates them."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from tthq_split import build_split

    def digest(mode):
        return digest_of(
            Member(f"{s.video:02d}", s.frame)
            for s in build_split(mode, use_invisible=False)
        )

    assert digest("test") != digest("val")


@needs_annotations
def test_the_split_has_no_range_structure_to_compress():
    """The measurement behind choosing membership rows over frame ranges.

    If the test frames formed a few long runs, a range table would be the right
    encoding and this decision would be wrong. They do not.
    """
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from tthq_split import build_split

    samples = build_split("test", use_invisible=False)
    by_video: dict[int, list[int]] = {}
    for s in samples:
        by_video.setdefault(s.video, []).append(s.frame)

    runs = 0
    for frames in by_video.values():
        ordered = sorted(frames)
        runs += 1 + sum(1 for a, b in zip(ordered, ordered[1:]) if b != a + 1)

    assert len(samples) == 743
    assert runs == 410
    # Mean run length 1.81 frames. A range encoding would store 410 ranges to
    # express 743 frames, and would still be unable to say which of two adjacent
    # annotated frames is test and which is val.
    assert len(samples) / runs < 2.0
