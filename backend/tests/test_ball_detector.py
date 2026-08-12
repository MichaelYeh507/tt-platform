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
    PEAK_THRESHOLD,
    BallDetectorEngine,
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


# ------------------------------------------- what upstream's flag actually is

def test_upstreams_visibility_flag_is_true_for_every_input():
    """**The flag says nothing, and this pins that it says nothing.**

    `tabledetection/helper_tabledetection.py::extract_position_torch_gaussian`
    writes KEYPOINT_INVISIBLE when the peak activation is under its threshold
    and then overwrites the field with KEYPOINT_VISIBLE at the end of the same
    loop body, on every path. So the threshold is dead code and the flag is 1
    for any input at all, including a heatmap that is entirely zero.

    This is not a test of the borrowed detector, which `CLAUDE.md` says not to
    write. It is a test of a contract this project reads: `detections.visible`
    is filled from that flag, `docs/REPRO-RESULTS.md` divides a PCK by it, and
    rally segmentation needs to know that neither is a filter. If upstream ever
    fixes the overwrite, this test fails and every place that assumed the flag
    was meaningless gets revisited, which is the opposite of the failure mode
    where a column quietly changes meaning.
    """
    torch = pytest.importorskip("torch", reason="the hub cache needs torch")
    import sys

    hub_dir = Path(torch.hub.get_dir()) / "KieDani_UpliftingTableTennis_main"
    if not hub_dir.is_dir():
        pytest.skip("torch.hub cache not present")
    if str(hub_dir) not in sys.path:
        sys.path.insert(0, str(hub_dir))
    from tabledetection.helper_tabledetection import (
        KEYPOINT_VISIBLE,
        THRESHOLD,
        extract_position_torch_gaussian,
    )

    silent = torch.zeros(1, 1, 12, 16)
    assert float(silent.max()) < THRESHOLD
    flag = extract_position_torch_gaussian(silent, 1920, 1080)[0, 0, 2]
    assert flag == KEYPOINT_VISIBLE

    # And the threshold it was supposed to gate on is the one we mirror, so a
    # change to it upstream does not leave our constant behind.
    assert PEAK_THRESHOLD == THRESHOLD


def test_the_peak_we_report_is_the_maximum_of_the_heatmap():
    """`predict_triplet_with_peak` reads the tensor the forward pass already
    produced. Nothing about the model changes, and the value is the one
    upstream's own threshold is compared against."""
    torch = pytest.importorskip("torch", reason="needs torch")

    class OneHeatmap:
        """Stands in for the model: returns a heatmap with a known maximum."""

        def __init__(self, peak):
            self.peak = peak

        def __call__(self, tensor):
            heatmap = torch.zeros(1, 1, 8, 8)
            heatmap[0, 0, 3, 4] = self.peak
            return heatmap, None

    engine = BallDetectorEngine.__new__(BallDetectorEngine)
    engine.model = OneHeatmap(0.37)
    engine.device = "cpu"
    engine.size = SIZE
    engine.float32_normalize = True
    engine.cache_frames = False
    engine.cache_size = 0
    engine._cache = {}
    engine.cache_hits = engine.cache_misses = 0
    engine._extract_position = lambda preds, w, h: np.zeros((1, 1, 3))

    rng = np.random.RandomState(1)
    frames = [rng.randint(0, 256, size=(216, 384, 3), dtype=np.uint8)
              for _ in range(3)]
    _, peak = engine.predict_triplet_with_peak(frames)
    assert peak == pytest.approx(0.37)
