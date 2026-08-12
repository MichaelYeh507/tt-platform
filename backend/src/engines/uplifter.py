"""Uplift engine. Our plumbing, their model, their weights.

The upstream repository is named for this component: uplifting a 2D ball track
to a 3D trajectory is Kienzle et al's contribution, not a side feature, and
`torch.hub` exposes it through `full_pipeline()`. Building our own before
measuring theirs would repeat the mistake Phase 0.5 was inserted to avoid, so
this wraps `interface.UpliftingModel` exactly as `ball_detector.py` wraps
`interface.BallDetector`.

`full_pipeline()` is deliberately **not** the entry point used here. It
constructs four detectors, two of which exist only to feed the two detector
trajectory filter that `docs/PROJECT-STATE.md` records as an undecided question,
and it also runs table detection we do not need: the TTHQ annotations carry
ground truth table keypoints, and `calibration.py` already turns those into a
pose. Loading the uplift model alone keeps the undecided question undecided.

What this file owns, and why each piece is here rather than upstream's.

  Normalisation. `inference/utils.py::_uplifting_transform` divides pixels by
  the **detection** resolution, 1920x1080, while `uplifting/transformations.py`
  divides by the **uplift** resolution, 2560x1440. Both reach [0, 1] and the two
  agree only because both are 16:9. `UpliftingModel.predict` applies the second
  and `TableTennisPipeline` applies the first, so handing 1920x1080 pixels to
  `predict` scales them by 0.75 and is silently wrong. This calls
  `predict_without_normalization` and does the division itself.

  The window length. See `MAX_WINDOW`.

  The coordinate frame. See `to_surface_frame`.

Nothing here modifies the upstream package. A fresh clone of
KieDani/UpliftingTableTennis still behaves exactly as published.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

# The resolution ball detections are reported in. `ball_detector.py` scales
# every prediction to this, so it is the frame this module normalises against,
# matching `_uplifting_transform` rather than the uplift transforms.
DETECTION_WIDTH, DETECTION_HEIGHT = 1920, 1080

# The playing surface's height above the origin of the frame the model emits.
# Duplicated from `calibration.TABLE_HEIGHT` rather than imported, because this
# module must not depend on ours for a constant it needs in order to agree with
# theirs; `test_uplift.py` asserts the two are equal and that upstream's
# `uplifting.helper.TABLE_HEIGHT` is equal to both.
TABLE_HEIGHT = 0.76

# The model's padded sequence length. `_uplifting_transform` hard codes 50 and
# the positional encoding is rotary and time based, so this is a property of the
# released checkpoint rather than a configurable.
SEQ_LEN = 50

# The most valid samples one window may carry, which is **49 and not 50**.
#
# `uplifting/model.py` line 540 accepts a mask that is either 0/1 or -1e9/0 and
# raises otherwise. A window holding exactly `SEQ_LEN` valid samples produces an
# all ones mask, whose min and max are both 1, which satisfies neither branch:
#
#     ValueError: wrong format for masks. Should be 0, 1 or -1e9, 0.
#
# This is reachable through upstream's own documented path.
# `_uplifting_transform` builds `torch.ones` for the mask whenever the shot has
# `SEQ_LEN` or more valid detections, so `TableTennisPipeline.predict` raises on
# any shot with 50 or more of them. Reproduced here on 2026-08-12 and asserted
# in `test_uplift.py`, so a future upstream fix shows up as a failing test
# rather than as a silently different code path.
MAX_WINDOW = SEQ_LEN - 1

# Upstream's visibility flag for a table keypoint, from
# `tabledetection/helper_tabledetection.py`. Asserted against the hub cache in
# `test_uplift.py` rather than trusted.
KEYPOINT_VISIBLE = 1.0
KEYPOINT_INVISIBLE = 0.0

REPO = "KieDani/UpliftingTableTennis"


class UpliftError(RuntimeError):
    """Raised rather than returning a trajectory nothing downstream can trust."""


def _hub_dir() -> Path:
    import torch

    hub_dir = Path(torch.hub.get_dir()) / "KieDani_UpliftingTableTennis_main"
    if not hub_dir.is_dir():
        raise UpliftError(
            f"torch.hub cache not found at {hub_dir}. Run the ball detector once, "
            "or torch.hub.load(REPO, 'ball_detection'), to populate it."
        )
    return hub_dir


def to_surface_frame(points_floor) -> np.ndarray:
    """Convert the model's world frame to the frame the rest of this code uses.

    **The two differ by 0.76 m and nothing raises if the conversion is skipped.**
    `uplifting/helper.py` sets `TABLE_HEIGHT = 0.76` and places every table
    keypoint at that z, so the model's origin is on the **floor** under the
    centre of the table and the playing surface is the plane z = 0.76.
    `bounce.py` and `calibration.CameraPose` measure z from the **playing
    surface**, so a resting ball is at z = BALL_RADIUS = 0.02.

    Skipping this leaves every height 0.76 m too large. Bounce detection would
    then look for contacts at z = 0.02 in a trajectory whose minimum is 0.78 and
    find nothing at all, which is the loud failure. The quiet one is a height
    threshold applied to the wrong frame.

    Measured rather than assumed, in `scripts/repro_uplift.py`: scored against
    floor frame truth the model's error on a synthetic arc is 29.8 cm, and
    against the same trajectory in the surface frame it is 97.9 cm. The gap is
    the table height and it settles the question empirically.

    x and y are untouched. Both frames put the origin at the centre of the
    table, x along the length and y across the width positive to the left, which
    is the convention `calibration.py` documents and migration 0004 records in
    the column comments.
    """
    points = np.array(points_floor, dtype=np.float64, copy=True)
    if points.ndim != 2 or points.shape[1] != 3:
        raise UpliftError(f"expected (N, 3) positions, got {points.shape}")
    points[:, 2] -= TABLE_HEIGHT
    return points


class UpliftEngine:
    """Swappable uplift engine, per the layout in CLAUDE.md.

    Args:
        checkpoint: which released checkpoint to load. `ours` is the one
            `interface.UpliftingModel` loads and the one the paper's headline
            numbers describe. `kienzleetal` and `mixed` are the ablations
            shipped beside it and are accepted here so a comparison does not
            need this file edited.
        device: forced device, or None to take the model's own choice.

    **Contamination.** The released checkpoints are trained on the synthetic
    MuJoCo corpus, `uplifting/data.py::TableTennisDataset`, which
    `uplifting/train.py` line 63 is the only training set for. The real data
    classes are evaluation only: `RealInferenceDataset` asserts
    `mode in ('val', 'test')` and `TT3DDataset` reads an evaluation directory.
    **TTHQ is not in the uplift training set at all**, so hard rule 5 does not
    tighten here. It does not loosen either: this consumes ball detections from
    a detector whose split is `val_test_vids = [1, 3, 10]`, so the clean corpus
    is still videos 01, 03 and 10 and for the same reason as before.
    """

    def __init__(self, checkpoint: str = "ours", device=None) -> None:
        if checkpoint not in ("ours", "kienzleetal", "mixed"):
            raise UpliftError(
                f"unknown checkpoint {checkpoint!r}; the released set is "
                "'ours', 'kienzleetal', 'mixed'"
            )

        import torch

        hub_dir = _hub_dir()
        if str(hub_dir) not in sys.path:
            sys.path.insert(0, str(hub_dir))

        from interface import _get_weights_path
        from inference.inference_uplifting import load_model

        model, _transform, transform_mode = load_model(
            model_path=_get_weights_path(f"inference_uplifting/{checkpoint}/model.pt")
        )
        # `_transform` is discarded on purpose. It normalises against the uplift
        # resolution and this module normalises against the detection one; see
        # the module docstring.
        self.device = torch.device(device) if device is not None else torch.device(
            "cuda" if torch.cuda.is_available() else "cpu"
        )
        self.model = model.to(self.device).eval()
        self.checkpoint = checkpoint
        self.transform_mode = transform_mode

    # -- inference --------------------------------------------------------

    def predict_window(self, ball_px, table_px, times_s, visible=None):
        """Uplift one window of at most `MAX_WINDOW` samples.

        Args:
            ball_px: (T, 2) ball centres in 1920x1080 pixels, one per sample.
                Every row must be a real detection; drop the misses before
                calling and keep their times.
            table_px: (13, 2) or (13, 3) table keypoints in the same pixels. A
                third column is read as upstream's visibility flag.
            times_s: (T,) seconds. **Relative to the window**, not to the
                video: `_uplifting_transform` builds them as `t / fps` from the
                first frame of the shot it was handed, and the rotary positional
                encoding reads them directly. Absolute video times would place
                the window somewhere the model never saw during training.
            visible: optional length 13 mask. Keypoints marked invisible are
                passed with upstream's invisible flag rather than dropped,
                because the model has a table token per keypoint and expects 13.

        Returns:
            `(positions, spin)`. `positions` is (T, 3) metres in the **surface
            frame**, already converted by `to_surface_frame`. `spin` is the
            model's 3 vector in its local frame, returned unmodified and
            unclaimed; see the note in `services/uplift.py` about why nothing
            downstream may report it as a measurement.
        """
        import torch

        ball_px = np.asarray(ball_px, dtype=np.float64)
        table_px = np.asarray(table_px, dtype=np.float64)
        times_s = np.asarray(times_s, dtype=np.float64)

        if ball_px.ndim != 2 or ball_px.shape[1] != 2:
            raise UpliftError(f"ball_px must be (T, 2), got {ball_px.shape}")
        count = len(ball_px)
        if count != len(times_s):
            raise UpliftError(f"{count} ball samples against {len(times_s)} times")
        if count < 2:
            raise UpliftError(f"a window needs at least 2 samples, got {count}")
        if count > MAX_WINDOW:
            raise UpliftError(
                f"window of {count} samples exceeds MAX_WINDOW={MAX_WINDOW}. "
                "A full 50 makes the mask all ones, which upstream's own check "
                "rejects; split the span instead of trimming it here, so the "
                "caller decides what is lost"
            )
        if not np.isfinite(ball_px).all():
            raise UpliftError(
                "ball_px holds non-finite values. Missing detections are "
                "dropped by the caller, not passed as NaN: the model has no "
                "per sample validity input beyond the padding mask"
            )
        if table_px.shape not in ((13, 2), (13, 3)):
            raise UpliftError(f"table_px must be (13, 2) or (13, 3), got {table_px.shape}")

        flags = np.full(13, KEYPOINT_VISIBLE)
        if table_px.shape[1] == 3:
            flags = table_px[:, 2].astype(np.float64)
        if visible is not None:
            mask13 = np.asarray(visible, dtype=bool)
            if mask13.shape != (13,):
                raise UpliftError(f"visible must be length 13, got {mask13.shape}")
            flags = np.where(mask13, flags, KEYPOINT_INVISIBLE)
        keypoints = np.array(table_px[:, :2], dtype=np.float64, copy=True)
        # An invisible keypoint's coordinates are not read as a position, but a
        # non-finite value would still poison the embedding, so they are zeroed.
        keypoints[~np.isfinite(keypoints).all(axis=1)] = 0.0

        scale = np.array([DETECTION_WIDTH, DETECTION_HEIGHT], dtype=np.float64)

        ball_in = torch.zeros((1, SEQ_LEN, 2), dtype=torch.float32)
        ball_in[0, :count] = torch.from_numpy((ball_px / scale).astype(np.float32))
        times_in = torch.zeros((1, SEQ_LEN), dtype=torch.float32)
        times_in[0, :count] = torch.from_numpy(times_s.astype(np.float32))
        mask = torch.zeros((1, SEQ_LEN), dtype=torch.float32)
        mask[0, :count] = 1.0
        table_in = torch.zeros((1, 13, 3), dtype=torch.float32)
        table_in[0, :, :2] = torch.from_numpy((keypoints / scale).astype(np.float32))
        table_in[0, :, 2] = torch.from_numpy(flags.astype(np.float32))

        ball_in = ball_in.to(self.device)
        times_in = times_in.to(self.device)
        mask = mask.to(self.device)
        table_in = table_in.to(self.device)

        with torch.no_grad():
            rotation, position = self.model(ball_in, table_in, mask, times_in)
            if self.transform_mode == "global":
                from uplifting.helper import transform_rotationaxes

                rotation = transform_rotationaxes(rotation, position.clone())

        positions = position[0, :count].detach().cpu().numpy().astype(np.float64)
        spin = rotation[0].detach().cpu().numpy().astype(np.float64)
        return to_surface_frame(positions), spin

    def describe(self) -> dict:
        return {
            "checkpoint": self.checkpoint,
            "transform_mode": self.transform_mode,
            "device": str(self.device),
            "max_window": MAX_WINDOW,
            "normalised_against": [DETECTION_WIDTH, DETECTION_HEIGHT],
        }
