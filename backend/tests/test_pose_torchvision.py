"""The torchvision pose engine's conversion layer, against a fake model.

What is tested is ours: the path from torchvision's output tensors to the
`pose.py` convention, the person filter, the batching, and the BGR to RGB
conversion. The borrowed model itself is deliberately untested, per the test
priorities: reproduction fidelity measures a borrowed model, unit tests do not.

The fake model matters because the defect class this suite keeps finding is
"nothing executes the thing". A test that mocks `keypoints_for` wholesale would
never execute the tensor indexing where an off by one is a left/right swap that
reads as a plausible classification rather than as an error.
"""

from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from src.engines.pose import (  # noqa: E402
    LEFT_SHOULDER,
    N_KEYPOINTS,
    NOSE,
    RIGHT_WRIST,
)
from src.engines.pose_torchvision import (  # noqa: E402
    BATCH_SIZE,
    TorchvisionPoseEngine,
)


def _prediction(people: list[tuple[float, float]]):
    """One torchvision output dict. `people` is (person_score, base) pairs;
    joint j of a person sits at (base + j, base + 2 * j) with heatmap score
    base + j / 10, so every coordinate is distinct and an index slip anywhere
    changes an assertion rather than passing by symmetry."""
    n = len(people)
    keypoints = torch.zeros((n, N_KEYPOINTS, 3))
    keypoint_scores = torch.zeros((n, N_KEYPOINTS))
    scores = torch.zeros((n,))
    for person, (score, base) in enumerate(people):
        scores[person] = score
        for joint in range(N_KEYPOINTS):
            keypoints[person, joint, 0] = base + joint
            keypoints[person, joint, 1] = base + 2 * joint
            keypoints[person, joint, 2] = 1.0
            keypoint_scores[person, joint] = base + joint / 10
    return {
        "scores": scores,
        "keypoints": keypoints,
        "keypoints_scores": keypoint_scores,
    }


class FakeModel:
    """Returns canned predictions and records every input batch it saw."""

    def __init__(self, predictions):
        self.predictions = list(predictions)
        self.batches: list[list] = []

    def __call__(self, tensors):
        self.batches.append(tensors)
        taken = self.predictions[: len(tensors)]
        del self.predictions[: len(tensors)]
        return taken


def _frame(height=8, width=8, b=0, g=0, r=0):
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :, 0] = b
    frame[:, :, 1] = g
    frame[:, :, 2] = r
    return frame


class TestConversion:
    def test_coordinates_scores_and_coco_order_survive(self):
        model = FakeModel([_prediction([(0.9, 100.0)])])
        engine = TorchvisionPoseEngine(model=model, device="cpu")

        [poses] = engine.keypoints_for([_frame()], [42])
        [pose] = poses

        assert pose.frame_idx == 42
        assert pose.score == pytest.approx(0.9)
        assert len(pose.keypoints) == N_KEYPOINTS
        # Joint j at (100 + j, 100 + 2j): nose is joint 0, right wrist joint 10.
        assert pose.at(NOSE).x == pytest.approx(100.0)
        assert pose.at(NOSE).y == pytest.approx(100.0)
        assert pose.at(RIGHT_WRIST).x == pytest.approx(110.0)
        assert pose.at(RIGHT_WRIST).y == pytest.approx(120.0)
        assert pose.at(LEFT_SHOULDER).score == pytest.approx(100.5)

    def test_joint_scores_pass_through_untransformed(self):
        """Heatmap values are not probabilities and must not arrive squashed
        into [0, 1]. A negative joint score survives as negative."""
        prediction = _prediction([(0.9, 0.0)])
        prediction["keypoints_scores"][0, NOSE] = -3.5
        prediction["keypoints_scores"][0, RIGHT_WRIST] = 14.25
        model = FakeModel([prediction])
        engine = TorchvisionPoseEngine(model=model, device="cpu")

        [[pose]] = engine.keypoints_for([_frame()], [0])
        assert pose.at(NOSE).score == pytest.approx(-3.5)
        assert pose.at(RIGHT_WRIST).score == pytest.approx(14.25)


class TestPersonFilter:
    def test_a_person_below_the_threshold_is_dropped(self):
        model = FakeModel([_prediction([(0.9, 100.0), (0.3, 200.0)])])
        engine = TorchvisionPoseEngine(model=model, device="cpu", person_score=0.5)

        [poses] = engine.keypoints_for([_frame()], [0])
        assert len(poses) == 1
        assert poses[0].score == pytest.approx(0.9)

    def test_nobody_found_is_an_empty_list_not_an_absent_entry(self):
        model = FakeModel([_prediction([])])
        engine = TorchvisionPoseEngine(model=model, device="cpu")

        result = engine.keypoints_for([_frame()], [7])
        assert result == [[]]

    def test_two_kept_people_keep_their_order(self):
        model = FakeModel([_prediction([(0.95, 100.0), (0.8, 200.0)])])
        engine = TorchvisionPoseEngine(model=model, device="cpu")

        [poses] = engine.keypoints_for([_frame()], [0])
        assert [p.score for p in poses] == pytest.approx([0.95, 0.8])
        assert poses[0].at(NOSE).x == pytest.approx(100.0)
        assert poses[1].at(NOSE).x == pytest.approx(200.0)


class TestBatchingAndInput:
    def test_batches_are_bounded_and_outputs_stay_aligned(self):
        predictions = [_prediction([(0.9, float(100 * i))]) for i in range(1, 4)]
        model = FakeModel(predictions)
        engine = TorchvisionPoseEngine(model=model, device="cpu")

        result = engine.keypoints_for(
            [_frame(), _frame(), _frame()], [10, 20, 30]
        )

        assert [len(batch) for batch in model.batches] == [BATCH_SIZE, 1]
        assert [poses[0].frame_idx for poses in result] == [10, 20, 30]
        # Alignment, not just count: frame 30 got the third prediction.
        assert result[2][0].at(NOSE).x == pytest.approx(300.0)

    def test_bgr_input_reaches_the_model_as_rgb_in_unit_range(self):
        """A frame that is pure blue in BGR must arrive with its value in the
        model's channel 2, not channel 0. A double conversion does not error;
        it degrades every keypoint, which is why this is pinned."""
        model = FakeModel([_prediction([])])
        engine = TorchvisionPoseEngine(model=model, device="cpu")

        engine.keypoints_for([_frame(b=255)], [0])

        [tensor] = model.batches[0]
        assert tensor.shape == (3, 8, 8)
        assert tensor[2].max().item() == pytest.approx(1.0)
        assert tensor[0].max().item() == pytest.approx(0.0)
        assert tensor[1].max().item() == pytest.approx(0.0)

    def test_mismatched_lengths_are_refused(self):
        engine = TorchvisionPoseEngine(model=FakeModel([]), device="cpu")
        with pytest.raises(ValueError):
            engine.keypoints_for([_frame()], [0, 1])

    def test_no_frames_is_no_output_and_no_model_call(self):
        model = FakeModel([])
        engine = TorchvisionPoseEngine(model=model, device="cpu")
        assert engine.keypoints_for([], []) == []
        assert model.batches == []
