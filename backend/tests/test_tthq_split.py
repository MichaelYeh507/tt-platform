"""The reconstructed TTHQ split must not drift.

Every number in `docs/REPRO-RESULTS.md` rests on these 743 frames being the same
743 frames the paper evaluated on. A silent change in row order, in the seed, or
in the visibility filter would move the split without moving anything that looks
like a bug, so the composition is pinned here.

Skipped when TTHQ_ANN_DIR is unset. The annotation archive is third party data
and is never committed, per hard rule 4.
"""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

pytestmark = pytest.mark.skipif(
    not os.environ.get("TTHQ_ANN_DIR"),
    reason="TTHQ_ANN_DIR not set, annotation archive unavailable",
)

# Recovered in Phase 0.5 from balldetection/dataset.py, cross checked against
# the 9,092 visible ball count that the paper quotes for TTHQ.
EXPECTED_TEST_BY_VIDEO = {1: 461, 3: 85, 10: 197}
EXPECTED_TEST_N = 743
EXPECTED_VAL_N = 742


@pytest.fixture(scope="module")
def split_module():
    import tthq_split

    return tthq_split


def test_test_split_size_and_composition(split_module):
    from collections import Counter

    test = split_module.build_split("test", use_invisible=False)
    assert len(test) == EXPECTED_TEST_N
    assert dict(Counter(s.video for s in test)) == EXPECTED_TEST_BY_VIDEO


def test_val_and_test_do_not_overlap(split_module):
    """Val and test come from the same three videos, split at frame level."""
    test = {(s.video, s.frame) for s in split_module.build_split("test", use_invisible=False)}
    val = {(s.video, s.frame) for s in split_module.build_split("val", use_invisible=False)}
    assert len(val) == EXPECTED_VAL_N
    assert test & val == set()


def test_train_shares_no_video_with_the_held_out_split(split_module):
    """Contamination guard at the video level, which is where it is enforceable."""
    train = split_module.build_split("train", use_invisible=False)
    assert train, "train split is empty, the annotation archive is probably wrong"
    assert not {s.video for s in train} & set(split_module.VAL_TEST_VIDS)


def test_use_invisible_changes_the_size(split_module):
    """The flag is part of the protocol, not a detail.

    Training defaults to True and evaluation sets False. Reporting a number
    without saying which was used makes the denominator ambiguous.
    """
    strict = split_module.build_split("test", use_invisible=False)
    loose = split_module.build_split("test", use_invisible=True)
    assert len(strict) == EXPECTED_TEST_N
    assert len(loose) == 778
    assert len(loose) > len(strict)


def test_split_is_deterministic(split_module):
    """Fixed seed, fixed row order, so two calls must agree exactly."""
    first = split_module.build_split("test", use_invisible=False)
    second = split_module.build_split("test", use_invisible=False)
    assert [(s.video, s.frame) for s in first] == [(s.video, s.frame) for s in second]


def test_every_sample_needs_its_two_neighbours(split_module):
    """in_frames=3 means the model consumes frame-1, frame and frame+1."""
    test = split_module.build_split("test", use_invisible=False)
    needed = split_module.frames_needed(test)
    for sample in test:
        assert all(f in needed[sample.video] for f in sample.frames)
    # Sliding annotated frames share neighbours, so the unique count is well
    # below three per sample. This is the same redundancy the preprocessing
    # profile measures.
    assert sum(len(v) for v in needed.values()) < 3 * len(test)
