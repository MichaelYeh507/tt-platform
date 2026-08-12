"""Synthetic trajectories and cameras with exact ground truth.

Uplift asks a question no recorded footage can answer: given a 2D track, is the
recovered 3D right. TTHQ annotates the ball in the image and the table
keypoints, and it does not annotate the ball's position in space, so on real
footage there is nothing to compare a depth against. What real footage does
carry is contact *events*, which is a different and weaker check.

So the 3D fidelity of uplift is measured here, where the trajectory is generated
from the physics and projected through a camera whose matrices are known
exactly, and a disagreement is therefore an error rather than a difference of
opinion about ground truth. That is the same argument `tests/test_bounce.py`
makes for generating parabolas rather than recording them, and the same one
`tests/test_calibration.py` makes for a real pinhole projection rather than a 2D
homography applied to 13 points.

Pure numpy. No torch, no database, no footage, so it runs in CI.

**Everything here is in one of two frames and they differ by 0.76 m.**
`rally_arc` returns the **surface** frame, which is what `bounce.py` and
`calibration.CameraPose` use and what z = 0 means the playing surface.
`to_floor_frame` converts to the frame the table keypoints and the uplift model
live in. Projecting a surface frame point without converting it puts the ball
0.76 m underground, so the conversion is a named function rather than an
in place addition somewhere in a caller.
"""

from __future__ import annotations

import numpy as np

TABLE_HEIGHT = 0.76
BALL_RADIUS = 0.020
GRAVITY = 9.80665

DETECTION_WIDTH, DETECTION_HEIGHT = 1920, 1080


def to_floor_frame(points_surface) -> np.ndarray:
    """Surface frame to the floor frame the table keypoints are given in."""
    points = np.array(points_surface, dtype=np.float64, copy=True)
    points[:, 2] += TABLE_HEIGHT
    return points


def look_at(centre, target, up=(0.0, 0.0, 1.0)) -> np.ndarray:
    """World to camera rotation, OpenCV convention: x right, y down, z forward."""
    centre = np.asarray(centre, dtype=np.float64)
    forward = np.asarray(target, dtype=np.float64) - centre
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, np.asarray(up, dtype=np.float64))
    right /= np.linalg.norm(right)
    world_up = np.cross(right, forward)
    return np.vstack([right, -world_up, forward])


class Camera:
    """A pinhole camera. Points in, floor frame, pixels out."""

    def __init__(self, centre, focal=1600.0,
                 target=(0.0, 0.0, TABLE_HEIGHT),
                 size=(DETECTION_WIDTH, DETECTION_HEIGHT)):
        self.centre = np.asarray(centre, dtype=np.float64)
        self.focal = float(focal)
        self.size = tuple(size)
        self.rotation = look_at(self.centre, target)
        self.matrix = np.array([
            [focal, 0.0, size[0] / 2.0],
            [0.0, focal, size[1] / 2.0],
            [0.0, 0.0, 1.0],
        ])

    def project(self, points_floor) -> np.ndarray:
        points = np.atleast_2d(np.asarray(points_floor, dtype=np.float64))
        camera_frame = (points - self.centre) @ self.rotation.T
        image = camera_frame @ self.matrix.T
        return image[:, :2] / image[:, 2:3]

    def rays(self, pixels) -> np.ndarray:
        """World direction of the camera ray through each pixel."""
        pixels = np.atleast_2d(np.asarray(pixels, dtype=np.float64))
        homogeneous = np.hstack([pixels, np.ones((len(pixels), 1))])
        return homogeneous @ np.linalg.inv(self.matrix).T @ self.rotation

    def sees(self, pixels) -> np.ndarray:
        pixels = np.atleast_2d(np.asarray(pixels, dtype=np.float64))
        return ((pixels[:, 0] >= 0) & (pixels[:, 0] < self.size[0]) &
                (pixels[:, 1] >= 0) & (pixels[:, 1] < self.size[1]))


def broadcast_camera(distance=10.0, theta_deg=58.0, phi_deg=95.0, focal=1600.0) -> Camera:
    """A camera placed in spherical coordinates about the table centre.

    The parameterisation is upstream's, from `uplifting/data.py::sample_camera`,
    so that a pose can be checked against the distribution the released
    checkpoint was trained over rather than guessed at. That distribution is
    distance 7 to 17 m, `theta` 30 to 70 degrees from vertical, `phi` about 29
    to 209 degrees, and focal length 0.6 to 2.0 times `base_fx = 2710` at 2560
    wide, which is 914 to 4065 px at 1920 wide.

    `in_training_distribution` reports whether a given pose is inside it. A pose
    outside is not forbidden here, because broadcast cameras sit where they sit
    and measuring what happens there is the point, but a number measured outside
    it should say so.
    """
    theta, phi = np.radians(theta_deg), np.radians(phi_deg)
    centre = np.array([
        distance * np.sin(theta) * np.cos(phi),
        distance * np.sin(theta) * np.sin(phi),
        distance * np.cos(theta) + TABLE_HEIGHT,
    ])
    camera = Camera(centre, focal=focal)
    camera.spherical = (distance, theta_deg, phi_deg, focal)
    return camera


def in_training_distribution(distance, theta_deg, phi_deg, focal,
                             width=DETECTION_WIDTH) -> bool:
    """Whether `broadcast_camera`'s arguments sit inside upstream's sampling."""
    base_fx_at_width = 2710.0 * width / 2560.0
    phi_low = np.degrees(np.arctan2(1.525 / 2, 2.74 / 2))
    return bool(
        7.0 <= distance <= 17.0
        and 30.0 <= theta_deg <= 70.0
        and phi_low <= phi_deg <= phi_low + 180.0
        and 0.6 * base_fx_at_width <= focal <= 2.0 * base_fx_at_width
    )


def rally_arc(n_frames=30, fps=50.0, contacts=1, start_xy=(-1.30, 0.25),
              velocity_xy=(5.2, -0.45), launch_z=0.30, launch_vz=1.35,
              restitution=0.85):
    """A struck ball in free fall, bouncing `contacts` times.

    Unlike `tests/test_bounce.py`'s generator, which drops the ball from rest,
    this one launches it upward with `launch_vz`, which is what a stroke does and
    what the uplift model's training corpus simulates. The two agree when
    `launch_vz` is zero.

    Returns `(frames, positions_surface, contact_times)`. `contact_times` are
    exact, computed from the physics rather than read off the samples, so a
    detector that reports a contact between samples can be scored against a real
    number instead of the nearest frame.
    """
    frames = np.arange(n_frames)
    times = frames / float(fps)

    # Each arc is (start_time, height_at_start, vertical_speed_at_start).
    arcs = [(0.0, launch_z, launch_vz)]
    contact_times = []
    for _ in range(contacts):
        start, height, speed = arcs[-1]
        a, b, c = -0.5 * GRAVITY, speed, height - BALL_RADIUS
        discriminant = b * b - 4 * a * c
        if discriminant < 0:
            break
        contact = start + (-b - np.sqrt(discriminant)) / (2 * a)
        speed_in = -(2 * a * (contact - start) + b)
        if speed_in <= 0:
            break
        contact_times.append(float(contact))
        arcs.append((contact, BALL_RADIUS, speed_in * restitution))

    heights = np.empty_like(times)
    for i, t in enumerate(times):
        start, height, speed = arcs[0]
        for arc in arcs:
            if t >= arc[0]:
                start, height, speed = arc
        dt = t - start
        heights[i] = height + speed * dt - 0.5 * GRAVITY * dt * dt

    positions = np.column_stack([
        start_xy[0] + velocity_xy[0] * times,
        start_xy[1] + velocity_xy[1] * times,
        heights,
    ])
    return frames, positions, contact_times


def fit_gravity_parabola(camera: Camera, pixels, times_s) -> np.ndarray:
    """Recover one 3D arc from its pixels, with gravity fixed. Floor frame.

    The physics fallback, stated in full because its failure is the argument for
    borrowing the model rather than building this.

    Between contacts the ball is in free fall, so its path is
    `p(t) = r0 + v0 t - g t^2 / 2 z_hat`, six unknowns once gravity is fixed.
    Each sample says the ball lies on the camera ray through its pixel, which is
    two independent equations, written here as two rows of the cross product
    `d x (p(t) - centre) = 0`. Three samples determine the arc and more
    overdetermine it. It is linear, so it is one least squares solve with no
    initial guess and no iteration.

    **On exact pixels this is exact, and on realistic pixels it is unusable.**
    Measured in `scripts/repro_uplift.py`. The depth is carried entirely by the
    departure from a straight line that gravity produces, which over a short arc
    is a fraction of a pixel, so the system is severely ill conditioned and a
    couple of pixels of detection noise moves the answer by metres. That is a
    property of one camera and a short arc, not of this implementation, and no
    amount of care in the solve changes it.

    Kept because it is the right check on synthetic data, where it recovers the
    trajectory to machine precision and therefore proves the camera, the frame
    conversion and the fixture are all consistent before any model is involved.
    """
    pixels = np.atleast_2d(np.asarray(pixels, dtype=np.float64))
    times_s = np.asarray(times_s, dtype=np.float64)
    if len(pixels) != len(times_s):
        raise ValueError(f"{len(pixels)} pixels against {len(times_s)} times")
    if len(pixels) < 3:
        raise ValueError("a gravity constrained arc needs at least 3 samples")

    directions = camera.rays(pixels)
    rows, targets = [], []
    for direction, t in zip(directions, times_s):
        offset = np.array([0.0, 0.0, -0.5 * GRAVITY * t * t]) - camera.centre
        for axis_a, axis_b in ((0, 1), (1, 2)):
            row = np.zeros(6)
            row[axis_b] += direction[axis_a]
            row[axis_a] -= direction[axis_b]
            row[3 + axis_b] += direction[axis_a] * t
            row[3 + axis_a] -= direction[axis_b] * t
            rows.append(row)
            targets.append(
                -(direction[axis_a] * offset[axis_b] - direction[axis_b] * offset[axis_a])
            )

    solution, *_ = np.linalg.lstsq(np.array(rows), np.array(targets), rcond=None)
    r0, v0 = solution[:3], solution[3:]
    fall = np.outer(0.5 * GRAVITY * times_s ** 2, [0.0, 0.0, -1.0])
    return r0 + np.outer(times_s, v0) + fall
