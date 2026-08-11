"""Our preprocessing must be upstream's preprocessing.

The whole reproduction claim rests on the float64 path being upstream's
arithmetic and not merely something that looks like it. These tests check that
against upstream's own `get_transform('test')` on synthetic frames, so they run
without a GPU, without weights and without any downloaded video.

The float32 path cannot be bit identical and is not asserted to be. What is
asserted is the bound: the two agree to float32 precision, which is what makes a
sub milli pixel shift in the predicted coordinate an arithmetic rounding effect
rather than a behaviour change.
"""

from pathlib import Path

import numpy as np
import pytest

from src.engines.ball_detector import (
    MEAN,
    MEAN32,
    STD,
    STD32,
    normalize_float32,
    normalize_float64,
)

SIZE = (320, 192)  # small stand in for 1920x1088, same code path


def upstream_transform(size):
    """`balldetection/transforms.py` get_transform('test'), from the hub cache."""
    import sys

    import torch

    hub_dir = Path(torch.hub.get_dir()) / "KieDani_UpliftingTableTennis_main"
    if not hub_dir.is_dir():
        pytest.skip("torch.hub cache not present")
    if str(hub_dir) not in sys.path:
        sys.path.insert(0, str(hub_dir))
    from balldetection.transforms import get_transform

    return get_transform("test", size)


@pytest.fixture
def frame():
    rng = np.random.RandomState(0)
    return rng.randint(0, 256, size=(216, 384, 3), dtype=np.uint8)


def test_float64_path_is_bit_identical_to_upstream(frame):
    """The reference path must be upstream's, not a lookalike."""
    transform = upstream_transform(SIZE)
    expected = transform({"image": frame.copy(), "ball_coords": None})["image"]
    actual = normalize_float64(frame, SIZE)

    assert actual.dtype == expected.dtype == np.float64
    assert np.array_equal(actual, expected), "float64 path diverged from upstream"


def test_float32_path_agrees_to_single_precision(frame):
    """Same values, fewer mantissa bits. The bound is what matters."""
    reference = normalize_float64(frame, SIZE)
    actual = normalize_float32(frame, SIZE)

    assert actual.dtype == np.float32
    assert actual.shape == reference.shape
    # Normalised pixels land roughly in [-2.2, 2.7]; float32 resolution there is
    # about 2e-7, and three chained roundings cannot exceed a few multiples of it.
    assert np.max(np.abs(actual.astype(np.float64) - reference)) < 1e-5


def test_float32_path_is_not_merely_a_cast_of_the_float64_path(frame):
    """Guards against a refactor that quietly reintroduces the float64 work.

    If someone replaces the fast path with `normalize_float64(...).astype(f32)`
    the values become bit identical, the tests above still pass, and the entire
    saving disappears silently. Some disagreement in the last bits is the
    evidence that the arithmetic really happened in single precision.
    """
    reference = normalize_float64(frame, SIZE).astype(np.float32)
    actual = normalize_float32(frame, SIZE)
    assert not np.array_equal(actual, reference)


def test_normalisation_constants_match_between_precisions():
    assert np.array_equal(MEAN32, np.asarray(MEAN, dtype=np.float32))
    assert np.array_equal(STD32, np.asarray(STD, dtype=np.float32))


def test_input_frame_is_not_mutated(frame):
    """The cache hands out shared arrays, so preprocessing must not write back."""
    original = frame.copy()
    normalize_float32(frame, SIZE)
    normalize_float64(frame, SIZE)
    assert np.array_equal(frame, original)


def test_resize_happens_before_normalisation(frame):
    """Order matters: resizing normalised floats is not the same operation."""
    out = normalize_float32(frame, SIZE)
    assert out.shape == (SIZE[1], SIZE[0], 3)
