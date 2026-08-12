"""Ball detection engine. Our preprocessing, their model, their weights.

The upstream package is not modified. This wrapper loads the model through the
documented `torch.hub` entry point and then owns the path from a decoded frame to
a device tensor, which is where `docs/REPRO-RESULTS.md` measured 72 percent of the
wall clock going. A fresh clone of KieDani/UpliftingTableTennis still behaves
exactly as published.

Two independent costs were measured, and each is a flag here so they can be
turned on separately and together:

  float32_normalize   `NormalizeImage` divides a uint8 array by the Python float
                      255.0, which numpy promotes to float64. A 1920x1088x3
                      frame becomes 50 MiB of doubles, three passes run over it,
                      and `astype(np.float32)` then discards half. 151.8 ms per
                      triplet in the normalise alone. Doing the same arithmetic
                      in float32 halves the memory traffic.

  cache_frames        `BallDetector.predict` transforms all three frames on every
                      call and keeps no state, so sliding triplets preprocess
                      each frame about three times. Measured redundancy 2.95x.

`float32_normalize=False, cache_frames=False` reproduces upstream's arithmetic
operation for operation and is expected to be bit for bit identical to
`BallDetector.predict`. That is the reference the other three configurations are
checked against.

Correctness note on float32. Upstream computes in double precision and rounds
once at the end; the float32 path rounds at each step, so results can differ in
the last bits of the mantissa. That is not free to assume harmless, so
`scripts/repro_balldetection.py` compares every predicted coordinate against the
reference and the PCK table has to come out identical.
"""

from __future__ import annotations

import sys
from collections import OrderedDict
from pathlib import Path

import cv2
import einops as eo
import numpy as np
import torch

REPO = "KieDani/UpliftingTableTennis"

# balldetection/transforms.py get_transform('test'). Upstream passes these as
# Python lists, so numpy promotes to float64. Kept in both precisions because
# the float64 pair has to stay bit identical to upstream.
MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]
MEAN32 = np.array(MEAN, dtype=np.float32)
STD32 = np.array(STD, dtype=np.float32)

# helper_balldetection.py line 12. Metrics are computed at the original frame
# size, not at the model's input size.
EVAL_WIDTH, EVAL_HEIGHT = 1920, 1080

# `tabledetection/helper_tabledetection.py::THRESHOLD`. The peak activation
# upstream intended to gate visibility on, and does not: see
# `BallDetectorEngine.predict_triplet_with_peak`. Mirrored rather than imported
# so nothing here needs the hub cache at import time.
PEAK_THRESHOLD = 0.1


def _upstream_extract_position():
    """The subpixel extractor `interface.py` uses, imported from the hub cache.

    `inference/utils.py` line 20 aliases the tabledetection implementation, not
    the balldetection one, and the two differ: this one thresholds at 0.1 and the
    other does not threshold at all. Importing the same symbol avoids reproducing
    that subtlety by hand and getting it wrong.
    """
    hub_dir = Path(torch.hub.get_dir()) / "KieDani_UpliftingTableTennis_main"
    if not hub_dir.is_dir():
        raise RuntimeError(f"torch.hub cache not found at {hub_dir}")
    if str(hub_dir) not in sys.path:
        sys.path.insert(0, str(hub_dir))
    from tabledetection.helper_tabledetection import extract_position_torch_gaussian

    return extract_position_torch_gaussian


def normalize_float64(frame: np.ndarray, size) -> np.ndarray:
    """Upstream's arithmetic, operation for operation.

    `Resize` then `NormalizeImage` from `balldetection/transforms.py`. The
    division promotes uint8 to float64 and nothing casts back down. Kept verbatim
    so this path stays bit identical to `BallDetector.predict`, which
    `tests/test_ball_detector.py` asserts against upstream's own transform.
    """
    image = cv2.resize(frame, size)
    image = image / 255.0
    return (image - MEAN) / STD


def normalize_float32(frame: np.ndarray, size) -> np.ndarray:
    """The same three operations in single precision, in place.

    Same order, same operations, half the bytes moved. `astype` allocates once
    and the rest is in place, so this makes one pass over 25 MiB instead of
    three passes over 50 MiB plus temporaries.

    Not bit identical to the float64 path, and cannot be: upstream computes in
    double precision and rounds once at the end, this rounds at every step. The
    resulting shift in predicted coordinates is measured in
    `docs/REPRO-RESULTS.md` rather than assumed harmless.
    """
    image = cv2.resize(frame, size).astype(np.float32)
    image /= np.float32(255.0)
    image -= MEAN32
    image /= STD32
    return image


class BallDetectorEngine:
    """Swappable ball detection engine, per the layout in CLAUDE.md.

    Args:
        model_name: `segformerpp_b0`, `segformerpp_b2` or `wasb`. Never vitpose.
        float32_normalize: run the normalise in float32 rather than float64.
        cache_frames: reuse preprocessed frames across overlapping triplets.
        cache_size: maximum preprocessed frames held. Four is enough for a
            sliding window and bounds memory at about 100 MiB in float32, 200
            MiB in float64. A whole video is never held.
    """

    def __init__(
        self,
        model_name: str = "segformerpp_b0",
        float32_normalize: bool = True,
        cache_frames: bool = True,
        cache_size: int = 4,
    ) -> None:
        if cache_size < 3:
            raise ValueError("cache_size must hold a full triplet, so at least 3")

        detector = torch.hub.load(
            REPO, "ball_detection", model_name=model_name, trust_repo=True
        )
        self.model = detector.model
        self.device = detector.device
        # Read from the checkpoint via the loaded transform rather than hard
        # coded, because b2 runs at 1600x896 and b0 at 1920x1088.
        self.size = tuple(detector.transform.transforms[0].size)

        self.model_name = model_name
        self.float32_normalize = float32_normalize
        self.cache_frames = cache_frames
        self.cache_size = cache_size

        self._extract_position = _upstream_extract_position()
        self._cache: OrderedDict[object, np.ndarray] = OrderedDict()
        self.cache_hits = 0
        self.cache_misses = 0

    # -- preprocessing ----------------------------------------------------

    def _preprocess(self, frame: np.ndarray, key=None) -> np.ndarray:
        """Preprocess one frame, reusing a cached result when the key repeats.

        `key` identifies the source frame, normally (video, frame_index). A
        caller that passes None gets no caching, which is what the reference
        configuration needs.
        """
        if self.cache_frames and key is not None:
            cached = self._cache.get(key)
            if cached is not None:
                self.cache_hits += 1
                self._cache.move_to_end(key)
                return cached
            self.cache_misses += 1

        if self.float32_normalize:
            out = normalize_float32(frame, self.size)
        else:
            out = normalize_float64(frame, self.size)

        if self.cache_frames and key is not None:
            self._cache[key] = out
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)  # evict least recently used
        return out

    def _assemble(self, parts: list[np.ndarray]) -> torch.Tensor:
        """Stack prev, current and next into the 9 channel input tensor.

        Mirrors `interface.py` lines 110 to 112. In the float64 path `astype`
        both casts and materialises the transposed view; in the float32 path
        there is nothing to cast, so the contiguous copy is made explicitly and
        the tensor wraps that buffer instead of copying it again.
        """
        element = np.concatenate(parts, axis=2)
        element = eo.rearrange(element, "h w c -> c h w")
        if element.dtype == np.float32:
            return torch.from_numpy(np.ascontiguousarray(element))
        return torch.tensor(element.astype(np.float32))

    # -- inference --------------------------------------------------------

    def predict_triplet(self, frames, keys=None) -> np.ndarray:
        """Detect the ball in the centre frame of one triplet.

        Args:
            frames: [prev, current, next], each an RGB uint8 array. RGB, not
                BGR. `balldetection/dataset.py` line 381 converts before the
                transform and the ImageNet statistics are in RGB order, so RGB
                is what the weights were trained and evaluated on. The upstream
                `predict` docstring says BGR and is wrong; following it costs
                about 5 points of PCK, measured in `docs/REPRO-RESULTS.md`.
            keys: optional [prev_key, current_key, next_key] for the cache.

        Returns:
            (x, y, flag) in 1920x1080 coordinates, exactly as upstream returns
            it. **The flag is always 1.** See `predict_triplet_with_peak`, which
            is what a caller wanting a real confidence should use.
        """
        return self.predict_triplet_with_peak(frames, keys)[0]

    def predict_triplet_with_peak(self, frames, keys=None) -> tuple[np.ndarray, float]:
        """The same detection, plus the peak heatmap activation behind it.

        Same arguments as `predict_triplet`. Returns `(positions, peak)` where
        `positions` is upstream's `(x, y, flag)` untouched and `peak` is the
        maximum activation over the predicted heatmap.

        **The peak is not bounded by 1.** The model regresses a Gaussian rather
        than a distribution and nothing normalises the output, so values above 1
        are ordinary: over 299 frames of video 10 the range is 0.738 to 1.086,
        and over the head clips it reaches 1.128. Upstream compares it against a
        0.1 threshold, which is all it is: a floor, not a probability.

        **Upstream's visibility flag carries no information: it is 1 for every
        input.** `tabledetection/helper_tabledetection.py::extract_position_torch_gaussian`
        writes `KEYPOINT_INVISIBLE` when the peak activation is under its 0.1
        threshold and then, at the end of the same loop body, unconditionally
        overwrites the field with `KEYPOINT_VISIBLE`. An all zero heatmap comes
        back flagged visible; `tests/test_ball_detector.py` pins that. So the
        threshold is dead code and nothing downstream may read the flag as a
        detection gate.

        That matters here rather than being trivia. The detector returns the
        argmax of a heatmap whatever the frame contains, so on a crowd shot it
        still reports a position, and rally segmentation needs a quantity that
        distinguishes those. The peak activation is that quantity and upstream
        computes it and discards it. Nothing about the model changes: this reads
        a tensor the forward pass already produced.
        """
        if len(frames) != 3:
            raise ValueError(f"expected a triplet, got {len(frames)} frames")
        keys = keys if keys is not None else [None, None, None]

        parts = [self._preprocess(f, k) for f, k in zip(frames, keys)]
        tensor = self._assemble(parts).to(self.device)

        with torch.no_grad():
            preds, _ = self.model(tensor.unsqueeze(0))
            peak = float(preds.max().item())
            positions = self._extract_position(preds, EVAL_WIDTH, EVAL_HEIGHT)
        return positions.squeeze(0).squeeze(0), peak

    def reset_cache(self) -> None:
        self._cache.clear()
        self.cache_hits = 0
        self.cache_misses = 0

    def describe(self) -> dict:
        return {
            "model": self.model_name,
            "float32_normalize": self.float32_normalize,
            "cache_frames": self.cache_frames,
            "cache_size": self.cache_size if self.cache_frames else 0,
            "input_size": list(self.size),
        }
