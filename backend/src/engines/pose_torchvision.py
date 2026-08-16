"""The first pose engine: torchvision's Keypoint R-CNN behind `PoseEngine`.

Chosen 2026-08-15 by the project owner, from the shortlist `pose.py` recorded
when the choice was deferred: `keypointrcnn_resnet50_fpn` is BSD, already
installed with torchvision, multi person, emits the COCO 17 in exactly the
order `pose.py` names, and pulls in no mmcv and no AGPL. Its weaknesses stand
as recorded there: two stage and therefore slow, and trained on COCO people
rather than on sport. Both are measurable rather than blocking.

The split follows `ball_detector.py`: our preprocessing, their model, their
weights, swappable by config. The model is not modified and is loaded through
the documented torchvision entry point.

**What the scores are, stated so nobody reads them as probabilities.**

  `Pose.score`      torchvision's person detection score, in [0, 1].
  `Keypoint.score`  the raw keypoint heatmap value, **unbounded and not a
                    probability**. Typical values on confident joints run into
                    the double digits and uncertain joints can go negative.

The heatmap values are passed through untransformed. Squashing them through a
sigmoid would produce something that looks like a calibrated confidence and is
not, which is the exact substitution this project exists to avoid. It follows
that `pose.visible()`'s default `min_score=0.3`, written for a hypothetical
calibrated model, is **not meaningful against this engine**; a caller has to
choose a threshold for this model and state it, and no such threshold has been
measured yet. `stroke_side_accuracy` is gated at 200 labeled strokes with zero
behind it, so nothing derived from these joints reaches a surface as a number.

**Input convention.** Frames arrive as BGR uint8 HxWx3 arrays, which is what
cv2 decodes and what the detect handler already passes around. The RGB
conversion happens here, once, because a silently double-converted frame does
not error; it produces slightly worse keypoints on every input.
"""

from __future__ import annotations

from typing import Optional, Sequence

import numpy as np

from src.engines.pose import Keypoint, N_KEYPOINTS, Pose

# Below this person score, torchvision's detection is background clutter more
# often than a player. This is a reasoned default, not a measured one, and it
# is a constructor parameter so a measurement can move it per call site. It
# filters *people*, never joints: joint scores pass through unfiltered for the
# reason `pose.Keypoint` documents.
DEFAULT_PERSON_SCORE = 0.5

# Two frames per forward pass. Keypoint R-CNN holds activations for every
# proposal, so batch size is a memory knob rather than a throughput one on an
# 8 GiB card.
BATCH_SIZE = 2

# Loaded weights per device, shared across engine instances in one process.
# See `_load` for why.
_MODEL_CACHE: dict = {}


class TorchvisionPoseEngine:
    """`PoseEngine` over `keypointrcnn_resnet50_fpn`.

    `model` is injectable so the conversion from torchvision's output tensors
    to `Pose` objects is testable without downloading weights. The borrowed
    model itself is deliberately untested here, per the test priorities:
    reproduction fidelity is what measures a borrowed model, not unit tests.
    """

    def __init__(
        self,
        person_score: float = DEFAULT_PERSON_SCORE,
        device: Optional[str] = None,
        model=None,
    ) -> None:
        self.person_score = person_score
        self._device = device
        self._model = model

    def _load(self):
        """Lazy, so importing this module costs nothing and tests never load
        weights. Mirrors the handler pattern: torch enters at use, not import.

        Cached at module level per device, because the worker runs one job per
        rally span and an engine is constructed per job: without the cache a
        240 job run reloads identical weights 240 times, which is about half
        an hour of pure model loading. The cache holds the model, not the
        engine, so per job configuration like `person_score` still applies.
        """
        if self._model is not None:
            return self._model

        import torch
        from torchvision.models.detection import (
            KeypointRCNN_ResNet50_FPN_Weights,
            keypointrcnn_resnet50_fpn,
        )

        if self._device is None:
            self._device = "cuda" if torch.cuda.is_available() else "cpu"
        cached = _MODEL_CACHE.get(self._device)
        if cached is None:
            cached = keypointrcnn_resnet50_fpn(
                weights=KeypointRCNN_ResNet50_FPN_Weights.COCO_V1
            )
            cached.eval()
            cached.to(self._device)
            _MODEL_CACHE[self._device] = cached
        self._model = cached
        return cached

    def keypoints_for(
        self, frames: Sequence, frame_indices: Sequence[int]
    ) -> list[list[Pose]]:
        if len(frames) != len(frame_indices):
            raise ValueError(
                f"{len(frames)} frames against {len(frame_indices)} indices"
            )
        if not frames:
            return []

        import torch

        model = self._load()
        device = self._device or "cpu"

        out: list[list[Pose]] = []
        with torch.inference_mode():
            for start in range(0, len(frames), BATCH_SIZE):
                batch = frames[start : start + BATCH_SIZE]
                indices = frame_indices[start : start + BATCH_SIZE]
                tensors = [
                    torch.from_numpy(
                        np.ascontiguousarray(frame[:, :, ::-1])  # BGR -> RGB
                    )
                    .permute(2, 0, 1)
                    .to(device=device, dtype=torch.float32)
                    .div_(255.0)
                    for frame in batch
                ]
                predictions = model(tensors)
                for frame_idx, prediction in zip(indices, predictions):
                    out.append(self._to_poses(frame_idx, prediction))
        return out

    def _to_poses(self, frame_idx: int, prediction: dict) -> list[Pose]:
        """torchvision's output tensors into the `pose.py` convention.

        This is the part with room for an off by one, so it is the part the
        tests cover: COCO order is preserved as emitted, the person filter
        keeps order (torchvision returns descending by score), and a frame
        with nobody in it is an empty list rather than an absent entry.
        """
        scores = prediction["scores"].detach().cpu().numpy()
        keypoints = prediction["keypoints"].detach().cpu().numpy()
        keypoint_scores = prediction["keypoints_scores"].detach().cpu().numpy()

        poses: list[Pose] = []
        for person, person_score in enumerate(scores):
            if person_score < self.person_score:
                continue
            joints = tuple(
                Keypoint(
                    x=float(keypoints[person, joint, 0]),
                    y=float(keypoints[person, joint, 1]),
                    score=float(keypoint_scores[person, joint]),
                )
                for joint in range(N_KEYPOINTS)
            )
            poses.append(
                Pose(frame_idx=frame_idx, keypoints=joints, score=float(person_score))
            )
        return poses
