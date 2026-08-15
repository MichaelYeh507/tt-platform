"""The pose interface, and the keypoint convention the stroke classifier reads.

**No model is loaded here and none is chosen yet.** Spec section 12 test 10 asks
for the stroke classifier to be tested "on synthetic keypoint sequences", which
means the classifier is specified independently of whatever produces the
keypoints. This module is that boundary: a shape, a convention, and nothing that
needs installing.

**Why the model choice is deferred rather than made.** `stroke_side_accuracy` is
gated at 200 labeled strokes and has zero, so no pose model produces anything a
visitor can see until a labeling session follows it. The choice is also better
made later: with labels in hand a candidate can be measured, and without them it
is a guess. Recorded 2026-08-14.

**What was ruled out and why**, so the next person does not re-derive it:

  ViTPose        banned by CLAUDE.md. It is one of the four variants upstream's
                 torch.hub exposes, and loading it pulls in mmcv. Phase 0 made
                 "torch.hub loads without mmcv" an exit criterion and it passed
                 with mmcv never installed. The ban is about the install, not
                 about the model.
  ultralytics    AGPL-3.0. This repository is meant to be public, and a viral
                 licence on an inference dependency is a constraint on the whole
                 project rather than a tradeoff inside it.

**What is available without installing anything.** torchvision 0.21.0 is already
a dependency and ships `keypointrcnn_resnet50_fpn`, BSD licensed, multi person,
emitting the COCO 17 below. It is the likely default when a model is needed: its
weaknesses, two stage and therefore slow, and trained on COCO people rather than
on sport, are measurable rather than blocking.

A future engine implements `PoseEngine.keypoints_for` and nothing else changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol, Sequence

# COCO 17, in the order torchvision's keypointrcnn emits them. Named rather than
# indexed at the call site, because an off by one in this list is a left/right
# swap that reads as a plausible classification rather than as an error.
NOSE = 0
LEFT_EYE, RIGHT_EYE = 1, 2
LEFT_EAR, RIGHT_EAR = 3, 4
LEFT_SHOULDER, RIGHT_SHOULDER = 5, 6
LEFT_ELBOW, RIGHT_ELBOW = 7, 8
LEFT_WRIST, RIGHT_WRIST = 9, 10
LEFT_HIP, RIGHT_HIP = 11, 12
LEFT_KNEE, RIGHT_KNEE = 13, 14
LEFT_ANKLE, RIGHT_ANKLE = 15, 16

KEYPOINT_NAMES = (
    "nose", "left_eye", "right_eye", "left_ear", "right_ear",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_hip", "right_hip",
    "left_knee", "right_knee", "left_ankle", "right_ankle",
)

N_KEYPOINTS = len(KEYPOINT_NAMES)


@dataclass(frozen=True)
class Keypoint:
    """One joint in image pixels, with the detector's confidence in it.

    `score` is kept rather than thresholded here. A classifier that needs to
    know a wrist was barely seen cannot recover that after a filter has dropped
    it, and "the wrist was not visible" and "the wrist was at the origin" are
    different facts that must not collapse into one.
    """

    x: float
    y: float
    score: float


@dataclass(frozen=True)
class Pose:
    """One person in one frame. Always `N_KEYPOINTS` entries, in COCO order."""

    frame_idx: int
    keypoints: tuple[Keypoint, ...]
    # The detector's confidence that this is a person at all, distinct from its
    # confidence in any single joint.
    score: float

    def __post_init__(self) -> None:
        if len(self.keypoints) != N_KEYPOINTS:
            raise ValueError(
                f"expected {N_KEYPOINTS} keypoints in COCO order, "
                f"got {len(self.keypoints)}"
            )

    def at(self, index: int) -> Keypoint:
        return self.keypoints[index]


class PoseEngine(Protocol):
    """What a pose model has to provide. Deliberately one method.

    Mirrors `engines/ball_detector.py` and `engines/uplifter.py`: our
    preprocessing, their model, their weights, swappable by config.
    """

    def keypoints_for(
        self, frames: Sequence, frame_indices: Sequence[int]
    ) -> list[list[Pose]]:
        """One list of poses per frame. Empty when nobody was found."""
        ...


def visible(pose: Pose, index: int, min_score: float = 0.3) -> Optional[Keypoint]:
    """A keypoint, or None when the detector did not really see it.

    The threshold is a parameter and not a constant, because the right value
    depends on the model that has not been chosen yet. Callers state what they
    used so a later measurement can vary it.
    """
    point = pose.at(index)
    return point if point.score >= min_score else None
