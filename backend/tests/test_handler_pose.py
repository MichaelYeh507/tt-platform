"""The `pose` handler: the insert shape, the frame walk, and the stride.

The engine is faked, per the test priorities: the borrowed model is measured by
reproduction, not unit tested. What is ours and therefore tested here is the
path from decoded frames through the engine protocol to `poses` rows, which is
where a column mismatch or an off by one in the stride fails at runtime on a
GPU box and nowhere else.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

pytest.importorskip("cv2", reason="opencv is not installed")
import cv2  # noqa: E402

from src.engines.pose import Keypoint, N_KEYPOINTS, Pose  # noqa: E402
from src.worker import handlers  # noqa: E402

pytestmark = pytest.mark.skipif(
    "TEST_DATABASE_URL" not in __import__("os").environ,
    reason="needs the scratch database",
)

from conftest import make_user, make_video  # noqa: E402


@pytest.fixture(autouse=True)
def handlers_use_the_scratch_database(monkeypatch, db_url):
    """Same reason as test_handlers_2a: handlers build their own connections
    from DATABASE_URL, which is main. Without this a test writes poses there."""
    monkeypatch.setenv("DATABASE_URL", db_url)


@pytest.fixture
def video(conn):
    return make_video(conn, make_user(conn), "10")


def enqueue(conn, video_id, kind, config=None):
    with conn.cursor() as cur:
        cur.execute(
            "insert into jobs (video_id, kind, config, status) "
            "values (%s, %s, %s, 'running') returning id",
            (video_id, kind, json.dumps(config or {})),
        )
        return cur.fetchone()[0]


def _pose(frame_idx: int, base: float, score: float = 0.9) -> Pose:
    return Pose(
        frame_idx=frame_idx,
        keypoints=tuple(
            Keypoint(x=base + j, y=base + 2 * j, score=base + j / 10)
            for j in range(N_KEYPOINTS)
        ),
        score=score,
    )


class FakeEngine:
    """One pose per frame, at coordinates derived from the frame index, so an
    alignment slip changes an assertion rather than passing by symmetry."""

    def __init__(self, **kwargs):
        self.person_score = kwargs.get("person_score", 0.5)
        self.calls: list[list[int]] = []

    def keypoints_for(self, frames, frame_indices):
        self.calls.append(list(frame_indices))
        return [[_pose(i, float(i * 100))] for i in frame_indices]


@pytest.fixture
def tiny_video(tmp_path):
    """Twelve black frames on disk, so the handler's real decode loop runs."""
    path = tmp_path / "10.mp4"
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), 50, (64, 48)
    )
    assert writer.isOpened(), "cv2 cannot write mp4v on this machine"
    for _ in range(12):
        writer.write(np.zeros((48, 64, 3), dtype=np.uint8))
    writer.release()
    return path


@pytest.fixture
def fake_engine(monkeypatch, tiny_video):
    """Swap in the fake engine and point media resolution at the tiny file."""
    engine = FakeEngine()
    monkeypatch.setattr(
        "src.engines.pose_torchvision.TorchvisionPoseEngine",
        lambda **kwargs: engine,
    )
    monkeypatch.setattr(
        "src.api.services.media.resolve_source",
        lambda ref, root: tiny_video,
    )
    monkeypatch.setenv("TTHQ_VIDEO_DIR", str(tiny_video.parent))
    return engine


# ------------------------------------------------------------ the insert

def test_write_poses_inserts_the_declared_columns(conn, video):
    """The insert shape, checked without running anything. A new column in the
    executemany is exactly the edit that fails only at runtime on a GPU box."""
    job_id = enqueue(conn, video, "pose")
    conn.commit()

    keypoints = json.dumps([[1.0, 2.0, 0.5]] * N_KEYPOINTS)
    written = handlers._write_poses([
        (job_id, 7, 0, 0.91, keypoints),
        (job_id, 7, 1, 0.62, keypoints),
    ])
    assert written == 2

    with conn.cursor() as cur:
        cur.execute(
            "select frame_idx, person_idx, score from poses "
            "where job_id = %s order by person_idx",
            (job_id,),
        )
        rows = cur.fetchall()
    assert [(r[0], r[1], float(r[2])) for r in rows] == [(7, 0, 0.91), (7, 1, 0.62)]


def test_write_poses_writes_nothing_for_no_rows(conn):
    assert handlers._write_poses([]) == 0


# ------------------------------------------------------------ the handler

def test_pose_writes_one_row_per_person_with_coco_keypoints(
    conn, video, fake_engine
):
    job_id = enqueue(conn, video, "pose", {"end_frame": 5})
    conn.commit()

    result = handlers.pose({"id": job_id, "config": {"end_frame": 5}})

    assert result["poses_written"] == 6
    assert result["frames_processed"] == 6
    assert result["people_found"] == 6

    with conn.cursor() as cur:
        cur.execute(
            "select frame_idx, person_idx, keypoints from poses "
            "where job_id = %s order by frame_idx",
            (job_id,),
        )
        rows = cur.fetchall()
    assert [r[0] for r in rows] == [0, 1, 2, 3, 4, 5]
    # The keypoints survive the JSON round trip in COCO order: frame 3's fake
    # pose puts joint j at (300 + j, 300 + 2j).
    joints = rows[3][2]
    assert len(joints) == N_KEYPOINTS
    assert joints[0] == [300.0, 300.0, 300.0]
    assert joints[10] == [310.0, 320.0, 301.0]


def test_pose_stride_processes_every_nth_frame(conn, video, fake_engine):
    job_id = enqueue(conn, video, "pose", {"end_frame": 9, "frame_stride": 3})
    conn.commit()

    result = handlers.pose(
        {"id": job_id, "config": {"end_frame": 9, "frame_stride": 3}}
    )

    # Frames 0, 3, 6, 9. A skipped frame gets no row, never an interpolated one.
    assert result["frames_processed"] == 4
    processed = [i for call in fake_engine.calls for i in call]
    assert processed == [0, 3, 6, 9]


def test_pose_refuses_a_stride_below_one(conn, video, fake_engine):
    job_id = enqueue(conn, video, "pose", {"frame_stride": 0})
    conn.commit()
    with pytest.raises(RuntimeError, match="frame_stride"):
        handlers.pose({"id": job_id, "config": {"frame_stride": 0}})


def test_pose_reports_compute_as_a_distribution(conn, video, fake_engine):
    """Migration 0003's shape: a distribution or nothing, never a bare sum."""
    job_id = enqueue(conn, video, "pose", {"end_frame": 5})
    conn.commit()

    result = handlers.pose({"id": job_id, "config": {"end_frame": 5}})

    assert result["compute_n"] == len(fake_engine.calls)
    assert result["compute_p50_ms"] is not None
    assert result["compute_max_ms"] >= result["compute_p95_ms"] >= result["compute_p50_ms"]
