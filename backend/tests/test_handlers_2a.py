"""The Phase 2a handlers, against a real database.

These are the three that turn segmentation into rows: `rally`, then `uplift`,
then `bounce`. The order is the schema's, not a preference, and the first test
here is the one that proves it: `trajectories.rally_id` is `not null`, so an
uplift job on a video with no rally has nothing it can legally write.

The detections these read are synthetic and are built by projecting a ball
through the same pinhole camera `tests/test_calibration.py` uses. That keeps
the handler tests independent of the detector: a change in what the model
outputs should not turn a test about database writes red, and a handler that
wrote nothing would otherwise be indistinguishable from a clip with no rallies.

`uplift` needs the torch.hub checkpoint and is marked `needs_hub`. `rally` and
`bounce` need neither, so they run wherever a database does.

Skips entirely without TEST_DATABASE_URL. See conftest.py.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from src.api.services import calibration as cal
from src.worker import handlers
from tests.conftest import make_user, make_video, requires_db
from tests.test_calibration import Camera

pytestmark = requires_db

FPS = 50.0


@pytest.fixture(autouse=True)
def handlers_use_the_scratch_database(monkeypatch, db_url):
    """Point the handlers at the database the fixtures write to.

    `handlers` builds its own connections from `DATABASE_URL`, which is the main
    project holding every measurement this project has made. Without this, a
    test that thinks it is writing rallies writes them there.
    """
    monkeypatch.setenv("DATABASE_URL", db_url)


@pytest.fixture
def camera():
    return Camera()


@pytest.fixture
def keypoints(camera):
    return camera.project(cal.KEYPOINTS_3D).tolist()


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


def rally_track(camera, count: int, first_frame: int = 0):
    """A ball crossing the table at a constant height, as pixels.

    Not a rally in any physical sense beyond the one the segmenter tests for: it
    moves, it is over the table and it never teleports. Its purpose is to make
    the handler produce exactly one span so the assertions are about rows.
    """
    x = np.linspace(-1.2, 1.2, count)
    y = np.linspace(-0.4, 0.4, count)
    z = np.full(count, cal.TABLE_HEIGHT + 0.25)
    pixels = camera.project(np.stack([x, y, z], axis=1))
    frames = np.arange(first_frame, first_frame + count)
    return frames, pixels


def dead_track(camera, count: int, first_frame: int):
    """The ball sitting on the table, which is what between points looks like."""
    pixel = camera.project([[0.4, 0.2, cal.TABLE_HEIGHT]])[0]
    return np.arange(first_frame, first_frame + count), np.tile(pixel, (count, 1))


def write_detections(conn, video_id, tracks) -> str:
    """A succeeded detect job carrying the given (frames, pixels) tracks."""
    job_id = enqueue(conn, video_id, "detect")
    with conn.cursor() as cur:
        cur.execute("update jobs set status = 'succeeded', finished_at = now() "
                    "where id = %s", (job_id,))
        for frames, pixels in tracks:
            cur.executemany(
                "insert into detections (job_id, frame_idx, x_px, y_px, visible) "
                "values (%s, %s, %s, %s, true)",
                [(job_id, int(f), float(p[0]), float(p[1]))
                 for f, p in zip(frames, pixels)],
            )
    conn.commit()
    return job_id


# ------------------------------------------------------- what detect writes

def test_detect_writes_the_peak_activation_as_confidence(conn, video):
    """The insert shape, checked without running the model.

    `detect` gained a column on 2026-08-12: the peak heatmap activation goes to
    `confidence`, because upstream's visibility flag is true for every input and
    carries no information. That change is a new tuple element and a new column
    name in one `executemany`, which is exactly the kind of edit that fails at
    runtime on a GPU box and nowhere else. This exercises the write itself.
    """
    job_id = enqueue(conn, video, "detect")
    conn.commit()
    written = handlers._write([(job_id, 7, 100.0, 200.0, True, 0.83),
                               (job_id, 8, 101.0, 201.0, False, 0.04)])
    assert written == 2

    with conn.cursor() as cur:
        cur.execute("select frame_idx, visible, confidence from detections "
                    "where job_id = %s order by frame_idx", (job_id,))
        rows = cur.fetchall()
    assert [(r[0], r[1], float(r[2])) for r in rows] == [
        (7, True, 0.83), (8, False, 0.04),
    ]


def test_detect_resolves_media_through_the_media_service(tmp_path):
    """A range fetched `source_ref` must resolve, and `corpus.resolve` cannot.

    Found on 2026-08-14 when Phase 2b's detect job for `301@1200-1800` failed
    with `KeyError: '301@1200-1800' is not in the manifest`, after 301's own
    2 hour detect job had succeeded. A `--range` fetch names its own file and has
    no manifest entry, so the manifest-only resolver raises on it, and **no range
    fetched source could be detected through the queue at all**. Two of Phase 4's
    five examined extents are range fetches.

    CLAUDE.md already required this route: anything mapping footage to a path
    goes through `src/api/services/media.py`. The handler did not, and nothing
    tested it, because every earlier detect job ran on a plain manifest key.
    """
    from src.api.services.media import resolve_source

    (tmp_path / "301_r1200-1800.mp4").write_bytes(b"not really an mp4")
    assert resolve_source("301@1200-1800", tmp_path) == \
        tmp_path / "301_r1200-1800.mp4"

    # And the manifest-only resolver still raises on it, so this test is
    # describing a real difference rather than two names for one function.
    from src.corpus import resolve

    with pytest.raises(KeyError):
        resolve("301@1200-1800", tmp_path)


def test_detect_does_not_use_the_manifest_only_resolver():
    """Structural, because the behavioural test above cannot see which one runs.

    Calling `detect` for real needs torch, a GPU and a decodable video. This
    reads the handler's own source instead, which is the same technique
    `scripts/profile_throughput.py` uses to prove its copy of the loop has not
    drifted.
    """
    import inspect

    source = inspect.getsource(handlers.detect)
    assert "from src.api.services.media import resolve_source" in source
    assert "from src.corpus import resolve" not in source


# ---------------------------------------------------------------- ordering

def test_uplift_refuses_a_video_with_no_rally(conn, video, keypoints):
    """The ordering the schema enforces, as an error a caller can read.

    `trajectories.rally_id` is `not null`, so there is no trajectory row an
    uplift job could write here. Refusing with a message that names the missing
    step is the whole reason this check exists rather than letting the insert
    fail on a foreign key.
    """
    write_detections(conn, video, [rally_track(Camera(), 60)])
    job_id = enqueue(conn, video, "uplift", {"keypoints": keypoints})
    with pytest.raises(RuntimeError, match="no rally"):
        handlers.uplift({"id": job_id, "config": {"keypoints": keypoints}})


def test_bounce_refuses_a_video_with_no_trajectory(conn, video):
    job_id = enqueue(conn, video, "bounce")
    with pytest.raises(RuntimeError, match="no trajectory"):
        handlers.bounce({"id": job_id, "config": {}})


# ------------------------------------------------------------------ rally

def test_rally_writes_rallies_and_the_calibration_it_used(conn, video, camera,
                                                          keypoints):
    frames, pixels = rally_track(camera, 120, first_frame=40)
    write_detections(conn, video, [(frames, pixels)])
    job_id = enqueue(conn, video, "rally")

    result = handlers.rally({"id": job_id, "config": {
        "keypoints": keypoints, "keypoint_source": "test fixture", "fps": FPS,
    }})

    assert result["rallies_written"] == 1
    with conn.cursor() as cur:
        cur.execute("select start_frame, end_frame, source, job_id from rallies "
                    "where video_id = %s", (video,))
        rows = cur.fetchall()
        cur.execute("select frame_idx, keypoints from calibrations where job_id = %s",
                    (job_id,))
        calibration = cur.fetchall()

    assert len(rows) == 1
    start, end, source, wrote = rows[0]
    # Frame 40 is the first detection and has nothing behind it to difference
    # against, so it carries no motion and no evidence. The span starts at 41.
    # That is the same "silence is not evidence" rule as everywhere else and it
    # costs exactly one frame at the start of a clip.
    assert (start, end) == (41, 159)
    assert source == "model"
    assert wrote == job_id
    # The calibration the spans were computed from is a row, not a config entry
    # that outlives its job.
    assert len(calibration) == 1
    assert np.allclose(np.asarray(calibration[0][1], dtype=float), keypoints)


def test_rally_separates_two_rallies_with_dead_time_between_them(conn, video,
                                                                 camera, keypoints):
    """The dead time is the ball sitting on the table, which is what a segmenter
    has to reject and what a detector happily reports a position for."""
    first = rally_track(camera, 100, first_frame=0)
    dead = dead_track(camera, 120, first_frame=100)
    second = rally_track(camera, 100, first_frame=220)
    write_detections(conn, video, [first, dead, second])
    job_id = enqueue(conn, video, "rally")

    result = handlers.rally({"id": job_id, "config": {"keypoints": keypoints,
                                                      "fps": FPS}})

    assert result["rallies_written"] == 2
    with conn.cursor() as cur:
        cur.execute("select start_frame, end_frame from rallies where video_id = %s "
                    "order by start_frame", (video,))
        spans = cur.fetchall()
    assert all(end > start for start, end in spans)
    assert spans[0][1] < spans[1][0]

    # **The window's smear, asserted rather than hoped for.** Motion is measured
    # over a trailing window, so for up to `MOTION_WINDOW_FRAMES - 1` frames
    # after the ball stops the window still contains the frames where it was
    # moving, and those frames still read as in play. The first span therefore
    # ends after the last moving frame, by no more than the window. A span that
    # ran further than that would mean the dead track was being accepted on its
    # own account, which is the failure this fixture exists to catch.
    from src.api.services.rally import MOTION_WINDOW_FRAMES
    assert 99 <= spans[0][1] < 99 + MOTION_WINDOW_FRAMES
    assert 220 < spans[1][0] < 220 + MOTION_WINDOW_FRAMES


def test_rally_writes_nothing_when_nothing_moves(conn, video, camera, keypoints):
    """A clip of the ball resting on the table produces no rally and does not
    fail. Zero rows is the right answer and a job that raised on it would make
    an empty stretch of footage look like a broken pipeline."""
    write_detections(conn, video, [dead_track(camera, 300, first_frame=0)])
    job_id = enqueue(conn, video, "rally")

    result = handlers.rally({"id": job_id, "config": {"keypoints": keypoints,
                                                      "fps": FPS}})

    assert result["rallies_written"] == 0
    with conn.cursor() as cur:
        cur.execute("select count(*) from rallies where video_id = %s", (video,))
        assert cur.fetchone()[0] == 0


def test_rally_refuses_a_range_with_no_detections(conn, video, camera, keypoints):
    frames, pixels = rally_track(camera, 60)
    write_detections(conn, video, [(frames, pixels)])
    job_id = enqueue(conn, video, "rally")
    with pytest.raises(RuntimeError, match="no detections"):
        handlers.rally({"id": job_id, "config": {
            "keypoints": keypoints, "start_frame": 5000, "end_frame": 6000,
        }})


def test_rally_reads_one_detect_job_and_says_which(conn, video, camera, keypoints):
    """Two detect runs over the same frames are two opinions. The handler takes
    the most recent succeeded one and reports its id, so a rally can be traced
    to the detections behind it rather than to a union of everything."""
    frames, pixels = rally_track(camera, 120)
    write_detections(conn, video, [(frames, pixels)])
    newest = write_detections(conn, video, [(frames, pixels)])
    job_id = enqueue(conn, video, "rally")

    result = handlers.rally({"id": job_id, "config": {"keypoints": keypoints,
                                                      "fps": FPS}})

    assert result["detect_job_id"] == str(newest)
    assert result["detections_read"] == 120


def test_rally_refuses_keypoints_of_the_wrong_shape(conn, video, camera, keypoints):
    write_detections(conn, video, [rally_track(camera, 60)])
    job_id = enqueue(conn, video, "rally")
    with pytest.raises(RuntimeError, match="13 by 2"):
        handlers.rally({"id": job_id, "config": {"keypoints": keypoints[:5]}})


# ----------------------------------------------------------------- bounce

def parabolic_trajectory(contacts: int = 2, fps: float = FPS):
    """A ball bouncing on the table, in surface frame metres.

    Written here rather than taken from `src.eval.synthetic` because what this
    file tests is the handler's reading and writing, and the trajectory only has
    to be something `find_bounces` can find contacts in.
    """
    g = 9.80665
    frames, points = [], []
    frame = 0
    for index in range(contacts):
        flight = 0.5  # seconds between this contact and the next
        speed = g * flight / 2
        steps = int(flight * fps)
        for step in range(steps):
            t = step / fps
            frames.append(frame)
            points.append({
                "frame": frame,
                "t": round(frame / fps, 6),
                "x": round(-1.0 + 0.9 * index + 1.8 * t, 6),
                "y": 0.1,
                "z": round(speed * t - 0.5 * g * t * t, 6),
            })
            frame += 1
    return points


def write_trajectory(conn, video_id, points, start=0, end=None):
    with conn.cursor() as cur:
        cur.execute(
            "insert into rallies (video_id, start_frame, end_frame, source) "
            "values (%s, %s, %s, 'model') returning id",
            (video_id, start, end if end is not None else len(points) + start),
        )
        rally_id = cur.fetchone()[0]
        cur.execute(
            "insert into trajectories (rally_id, points) values (%s, %s)",
            (rally_id, json.dumps(points)),
        )
    conn.commit()
    return rally_id


def test_bounce_writes_contacts_in_table_metres(conn, video):
    rally_id = write_trajectory(conn, video, parabolic_trajectory(contacts=3))
    job_id = enqueue(conn, video, "bounce")

    result = handlers.bounce({"id": job_id, "config": {"fps": FPS}})

    assert result["bounces_written"] >= 1
    with conn.cursor() as cur:
        cur.execute("select frame_idx, x_m, y_m, side, source from bounces "
                    "where rally_id = %s order by frame_idx", (rally_id,))
        rows = cur.fetchall()
    assert len(rows) == result["bounces_written"]
    for frame_idx, x_m, y_m, side, source in rows:
        assert isinstance(frame_idx, int)
        # Table centred metres, which is what migration 0004's column comments
        # say and what the trajectory is written in. Off the table would be a
        # null side rather than a clamped coordinate.
        assert abs(float(x_m)) < cal.TABLE_LENGTH
        assert abs(float(y_m)) < cal.TABLE_WIDTH
        assert side in ("near", "far")
        assert source == "model"


def test_bounce_leaves_a_rally_alone_once_it_has_bounces(conn, video):
    """Re-running is not a way to double the count. The handler takes only
    trajectories whose rally has no bounces yet, so a requeued attempt after a
    partial failure cannot write a second copy of what the first one wrote."""
    write_trajectory(conn, video, parabolic_trajectory(contacts=3))
    first = handlers.bounce({"id": enqueue(conn, video, "bounce"),
                             "config": {"fps": FPS}})
    with pytest.raises(RuntimeError, match="no trajectory"):
        handlers.bounce({"id": enqueue(conn, video, "bounce"),
                         "config": {"fps": FPS}})

    with conn.cursor() as cur:
        cur.execute("select count(*) from bounces")
        assert cur.fetchone()[0] == first["bounces_written"]


def test_bounce_reports_the_contact_height_it_found_each_one_at(conn, video):
    """`contact_height_m` is the read on how far a trajectory's heights drift,
    and `CONTACT_TOLERANCE_M` refuses at one ball diameter. Reporting it per
    rally is what makes a loss of contacts visible instead of silent."""
    write_trajectory(conn, video, parabolic_trajectory(contacts=3))
    result = handlers.bounce({"id": enqueue(conn, video, "bounce"),
                              "config": {"fps": FPS}})
    heights = result["per_rally"][0]["contact_height_m"]
    assert len(heights) == result["bounces_written"]
    assert all(abs(h) <= 2 * cal.BALL_RADIUS for h in heights)


# ----------------------------------------------------------------- uplift

@pytest.mark.needs_hub
def test_uplift_writes_one_trajectory_per_rally(conn, video, camera, keypoints):
    pytest.importorskip("torch", reason="the uplift checkpoint needs torch")
    from pathlib import Path

    import torch
    if not (Path(torch.hub.get_dir()) / "KieDani_UpliftingTableTennis_main").is_dir():
        pytest.skip("torch.hub cache not found")

    frames, pixels = rally_track(camera, 60, first_frame=10)
    write_detections(conn, video, [(frames, pixels)])
    with conn.cursor() as cur:
        cur.execute(
            "insert into rallies (video_id, start_frame, end_frame, source) "
            "values (%s, 10, 69, 'model') returning id", (video,),
        )
        rally_id = cur.fetchone()[0]
    conn.commit()

    result = handlers.uplift({"id": enqueue(conn, video, "uplift"),
                              "config": {"keypoints": keypoints, "fps": FPS}})

    assert result["trajectories_written"] == 1
    with conn.cursor() as cur:
        cur.execute("select points from trajectories where rally_id = %s", (rally_id,))
        points = cur.fetchone()[0]
    assert len(points) > 1
    # Surface frame metres, which is `find_bounces`'s contract. The floor frame
    # the model emits would put every z about 0.76 higher.
    assert all(abs(p["z"]) < 2.0 for p in points)
    assert [p["frame"] for p in points] == sorted(p["frame"] for p in points)
