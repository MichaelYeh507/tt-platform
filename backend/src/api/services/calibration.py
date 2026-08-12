"""Table geometry, and the homography from image pixels to table metres.

Everything spatial downstream of this file is denominated in what it returns:
bounce placement, the heatmap, ball speed, any per-third split. Spec section 12
puts homography third in test priority for that reason, and says why: a silent
bug here corrupts every spatial number and nothing looks wrong.

**The trap, and it is not obvious.** A homography maps a plane to a plane. Of
the 13 table keypoints, **11 lie on the table plane and 2 do not**: keypoints 9
and 10 are the net's top corners, 0.1525 m above the playing surface. Feeding
all 13 to a homography fit is accepted silently by every library that will take
them, produces a matrix, and produces wrong metres everywhere, with a
reprojection error small enough to look like noise. `COPLANAR` exists to make
that impossible to do by accident, and `test_calibration.py` asserts the two net
top points are excluded.

Coordinates. The table frame is upstream's, in metres:

    x   along the length, -1.37 near camera to +1.37 far
    y   across the width, +0.7625 left to -0.7625 right
    z   height, 0.76 at the playing surface

Origin is the centre of the table at floor level, so the playing surface is the
plane z = 0.76 and a point on it is written (x, y). Note that y is positive to
the **left**, which is upstream's convention and is kept rather than corrected;
a silent axis flip between our code and the detector's is exactly the class of
bug this module exists to prevent.

Dimensions are ITTF regulation and are physical facts rather than upstream's
choices, so they are declared here. The keypoint **ordering** is upstream's
convention and is not a fact, so `test_calibration.py` asserts our array is
identical to `tabledetection/helper_tabledetection.py::table_points` whenever
the hub cache is present, and skips when it is not. That keeps CI free of torch
without letting the ordering drift.
"""

from __future__ import annotations

import numpy as np

# ITTF regulation, metres.
TABLE_LENGTH = 2.74
TABLE_WIDTH = 1.525
TABLE_HEIGHT = 0.76
# The net is 1.83 m wide against a 1.525 m table, so it overhangs each side by
# (1.83 - 1.525) / 2, and it stands 0.1525 m above the surface.
NET_OVERHANG = 0.1525
NET_HEIGHT = 0.1525

_HALF_L = TABLE_LENGTH / 2
_HALF_W = TABLE_WIDTH / 2

# The 13 keypoints, in upstream's order. Index is the keypoint id; the
# annotation CSVs number the same points 01 to 13.
KEYPOINTS_3D = np.array([
    [-_HALF_L,  _HALF_W,                 TABLE_HEIGHT],  # 0  close left
    [-_HALF_L, -_HALF_W,                 TABLE_HEIGHT],  # 1  close right
    [0.0,       _HALF_W,                 TABLE_HEIGHT],  # 2  centre left
    [0.0,      -_HALF_W,                 TABLE_HEIGHT],  # 3  centre right
    [_HALF_L,   _HALF_W,                 TABLE_HEIGHT],  # 4  far left
    [_HALF_L,  -_HALF_W,                 TABLE_HEIGHT],  # 5  far right
    [0.0,       _HALF_W + NET_OVERHANG,  TABLE_HEIGHT],  # 6  net left bottom
    [0.0,     -(_HALF_W + NET_OVERHANG), TABLE_HEIGHT],  # 7  net right bottom
    [0.0,       0.0,                     TABLE_HEIGHT],  # 8  net centre bottom
    [0.0,       _HALF_W + NET_OVERHANG,  TABLE_HEIGHT + NET_HEIGHT],   # 9  net left top
    [0.0,     -(_HALF_W + NET_OVERHANG), TABLE_HEIGHT + NET_HEIGHT],   # 10 net right top
    [-_HALF_L,  0.0,                     TABLE_HEIGHT],  # 11 close centre
    [_HALF_L,   0.0,                     TABLE_HEIGHT],  # 12 far centre
])

# The keypoints that lie on the playing surface, and therefore the only ones a
# homography may be fitted from. Derived from the z column rather than written
# out, so adding a keypoint above the surface cannot quietly join the fit.
COPLANAR = tuple(
    int(i) for i in np.flatnonzero(
        np.isclose(KEYPOINTS_3D[:, 2], TABLE_HEIGHT)
    )
)

# Points 6 and 7 sit on the plane but beyond the table's edge: they are the net
# posts. On the plane is not on the table, and `is_on_table` keeps them apart.
KEYPOINTS_2D = KEYPOINTS_3D[:, :2]

MIN_CORRESPONDENCES = 4  # a homography has 8 degrees of freedom


class CalibrationError(ValueError):
    """Raised rather than returning a matrix nothing downstream can trust."""


def homography_from_keypoints(image_xy, visible=None) -> np.ndarray:
    """Fit image pixels to table metres from detected keypoints.

    Args:
        image_xy: (13, 2) pixel positions, indexed by keypoint id. Rows for
            keypoints that were not detected may hold anything; pass `visible`.
        visible: optional length 13 boolean mask of which keypoints were
            actually found. Defaults to all 13.

    Returns:
        A 3x3 matrix mapping homogeneous pixels to homogeneous table metres on
        the plane z = TABLE_HEIGHT.

    Raises:
        CalibrationError: fewer than four usable coplanar correspondences, or a
            degenerate configuration the fit could not resolve.

    Keypoints 9 and 10 are dropped whatever `visible` says. They are the net's
    top corners and are not on the plane being mapped.
    """
    image_xy = np.asarray(image_xy, dtype=np.float64)
    if image_xy.shape != (len(KEYPOINTS_3D), 2):
        raise CalibrationError(
            f"expected {len(KEYPOINTS_3D)} keypoints as (13, 2), got {image_xy.shape}"
        )

    if visible is None:
        mask = np.ones(len(KEYPOINTS_3D), dtype=bool)
    else:
        mask = np.asarray(visible, dtype=bool)
        if mask.shape != (len(KEYPOINTS_3D),):
            raise CalibrationError(f"visible must be length {len(KEYPOINTS_3D)}")

    usable = [i for i in COPLANAR if mask[i]]
    if len(usable) < MIN_CORRESPONDENCES:
        raise CalibrationError(
            f"need {MIN_CORRESPONDENCES} coplanar keypoints, have {len(usable)}. "
            "Keypoints 9 and 10 are the net top corners and never count: they "
            "are not on the table plane."
        )

    src = image_xy[usable]
    dst = KEYPOINTS_2D[usable]
    if not np.isfinite(src).all():
        raise CalibrationError("image keypoints contain non-finite values")

    import cv2

    matrix, _ = cv2.findHomography(src, dst, method=0)
    if matrix is None or not np.isfinite(matrix).all():
        raise CalibrationError(
            f"homography could not be fitted from {len(usable)} keypoints; "
            "the configuration is degenerate, typically collinear points"
        )
    return matrix


def to_table_metres(homography, image_xy) -> np.ndarray:
    """Project pixels onto the table plane. Returns (N, 2) in metres.

    **Does not raise on a point that does not project.** A ball detection near
    the horizon, which is to say in the crowd, has no finite position on the
    table plane, and the division returns an enormous coordinate or a
    non-finite one. That is the correct answer rather than an error: this runs
    once per detected frame, thousands of times a job, and raising would let one
    bad detection end a job that is otherwise fine.

    `is_on_table` is the gate, and it rejects both cases: a huge coordinate
    fails the bounds, and every comparison against NaN is False. Excluded, not
    clamped, per spec section 12 test 4.
    """
    return _apply(homography, image_xy, "image")


def to_image_px(homography, table_xy) -> np.ndarray:
    """Project table metres back to pixels. Returns (N, 2)."""
    matrix = np.asarray(homography, dtype=np.float64)
    try:
        inverse = np.linalg.inv(matrix)
    except np.linalg.LinAlgError as exc:
        # Unlike a stray detection, a singular calibration is a property of the
        # job rather than of one point, so this one does raise.
        raise CalibrationError(f"homography is singular and cannot be inverted: {exc}")
    return _apply(inverse, table_xy, "table")


def _apply(matrix, points, label: str) -> np.ndarray:
    matrix = np.asarray(matrix, dtype=np.float64)
    points = np.atleast_2d(np.asarray(points, dtype=np.float64))
    if points.shape[-1] != 2:
        raise CalibrationError(f"{label} points must be (N, 2), got {points.shape}")

    homogeneous = np.hstack([points, np.ones((len(points), 1))])
    projected = homogeneous @ matrix.T
    w = projected[:, 2:3]
    # w is zero exactly on the horizon. Divide anyway and let the result be
    # infinite or NaN, which is what a point with no image on this plane
    # deserves to be, rather than picking an epsilon that would have to be
    # justified in pixels and would differ per calibration.
    with np.errstate(divide="ignore", invalid="ignore"):
        return projected[:, :2] / w


def reprojection_error_px(homography, image_xy, visible=None) -> np.ndarray:
    """Per keypoint distance in pixels between detection and reprojection.

    The quality measure a calibration is accepted or rejected on. Reported per
    keypoint rather than as a mean, because one badly detected corner is a
    different failure from a uniformly loose fit and the mean hides which.
    Indices not used in the fit come back as NaN rather than as zero.
    """
    image_xy = np.asarray(image_xy, dtype=np.float64)
    if visible is None:
        mask = np.ones(len(KEYPOINTS_3D), dtype=bool)
    else:
        mask = np.asarray(visible, dtype=bool)

    errors = np.full(len(KEYPOINTS_3D), np.nan)
    usable = [i for i in COPLANAR if mask[i]]
    if not usable:
        return errors
    predicted = to_image_px(homography, KEYPOINTS_2D[usable])
    errors[usable] = np.linalg.norm(predicted - image_xy[usable], axis=1)
    return errors


def is_on_table(table_xy, margin_m: float = 0.0) -> np.ndarray:
    """Which points lie within the playing surface. Returns a boolean array.

    Used to **exclude** off-table bounces rather than clamp them, per spec
    section 12 test 4. A clamped bounce is a fabricated observation sitting in
    an edge cell, and it biases exactly the placement splits the heatmap exists
    to show.

    `margin_m` widens the accepted region. It is for tolerating localisation
    error on a genuine edge bounce, not for admitting the net posts: keypoints 6
    and 7 are on the plane and 0.1525 m outside the edge, so any margin at or
    above that admits them.
    """
    table_xy = np.atleast_2d(np.asarray(table_xy, dtype=np.float64))
    inside_length = np.abs(table_xy[:, 0]) <= _HALF_L + margin_m
    inside_width = np.abs(table_xy[:, 1]) <= _HALF_W + margin_m
    return inside_length & inside_width


def table_outline_px(homography, margin_m: float = 0.0) -> np.ndarray:
    """The table's four corners in pixels, in order, as an (4, 2) array.

    This is the physical prior that replaces the fitted y-band. `FAILURE-MODES`
    section 4a records that the interval 330 to 715 is the observed y range of
    correct predictions on the 743 evaluation frames, so a filter carrying it is
    reported on its own training data. An outline derived from the calibration
    is a statement about where the table is in this frame, fitted to nothing.
    """
    half_l, half_w = _HALF_L + margin_m, _HALF_W + margin_m
    corners = np.array([
        [-half_l,  half_w],
        [ half_l,  half_w],
        [ half_l, -half_w],
        [-half_l, -half_w],
    ])
    return to_image_px(homography, corners)


# ---------------------------------------------------------------------------
# Camera pose, and why a plane homography is not enough
# ---------------------------------------------------------------------------
#
# A homography maps the playing surface to the image and back. That is exactly
# what is needed for a point known to be *on* the surface, and wrong for
# everything else, because a point above the plane projects to where its camera
# ray meets the plane rather than to where it is. Measured on a synthetic
# camera: a ball 30 cm over the net lands 1.24 m down the table, and one at
# 60 cm lands 2.93 m away, off the table entirely.
#
# Two things follow, and both need the vertical direction that a plane
# homography does not carry.
#
#   Bounce placement is biased. At the instant of a bounce the ball *centre*
#   sits one radius, 20 mm, above the surface, and projecting it as though it
#   were on the surface moves it 6 to 8 cm away from the camera at the pose
#   measured. That is a bias rather than noise: it is always in the same
#   direction and cannot average out over a rally.
#
#   A ball in flight cannot be filtered by the table outline. Most of a rally
#   happens above the plane, so "does this project inside the table" rejects
#   good detections. The right test is a volume.
#
# Keypoints 9 and 10 pay for themselves here. They are barred from the
# homography because they are 0.1525 m off the plane, and that is precisely what
# makes them the vertical reference. They are also held out of the pose fit, so
# reprojecting them is an independent check on the pose rather than a
# restatement of it.

BALL_RADIUS = 0.020  # ITTF: 40 mm diameter

# How high above the surface a ball can plausibly be and still be in play. A
# lob clears the net by well over a metre; 2.5 m is generous without admitting
# the lighting rig, and it is a physical bound rather than one fitted to
# footage. `FAILURE-MODES` section 4a is about what happens when a filter's
# threshold comes from the evaluation set instead.
MAX_BALL_HEIGHT = 2.5


class CameraPose:
    """Where the camera is, in a frame whose origin is the table centre.

    The frame is the table surface: x along the length, y across the width, and
    **z the height above the playing surface**, so z=0 is the surface and the
    net top corners are at z=0.1525. That differs from `KEYPOINTS_3D`, which
    measures z from the floor, and the offset is `TABLE_HEIGHT`.

    Attributes:
        focal: estimated focal length in pixels, square pixels and no skew.
        principal: assumed principal point. Not estimated; see
            `camera_from_keypoints`.
        rotation: 3x3 world to camera.
        translation: 3 vector, world to camera.
        homography: the plane homography the pose was derived from.
        net_top_residual_px: reprojection error at keypoints 9 and 10, which
            were used by neither fit. None when they were not visible.
    """

    def __init__(self, focal, principal, rotation, translation, homography,
                 net_top_residual_px=None):
        self.focal = float(focal)
        self.principal = tuple(float(v) for v in principal)
        self.rotation = np.asarray(rotation, dtype=np.float64)
        self.translation = np.asarray(translation, dtype=np.float64).reshape(3)
        self.homography = np.asarray(homography, dtype=np.float64)
        self.net_top_residual_px = net_top_residual_px

    @property
    def intrinsics(self) -> np.ndarray:
        cx, cy = self.principal
        return np.array([[self.focal, 0.0, cx],
                         [0.0, self.focal, cy],
                         [0.0, 0.0, 1.0]])

    @property
    def centre(self) -> np.ndarray:
        """Camera centre in the surface frame, metres."""
        return -self.rotation.T @ self.translation

    def describe(self) -> dict:
        return {
            "focal_px": round(self.focal, 2),
            "principal_px": [round(v, 1) for v in self.principal],
            "centre_m": [round(float(v), 3) for v in self.centre],
            "net_top_residual_px": (
                None if self.net_top_residual_px is None
                else round(float(self.net_top_residual_px), 3)
            ),
        }


def _focal_from_homography(inverse_h, principal) -> float:
    """Focal length from one plane homography, assuming a principal point.

    `inverse_h` maps table metres to pixels, so it is K [r1 r2 t] up to scale.
    That r1 and r2 are orthonormal gives two equations in 1/f squared:

        g1' omega g2 = 0            they are orthogonal
        g1' omega g1 = g2' omega g2 they have equal length

    **Both are used, as a least squares pair, and that is not belt and braces.**
    Each degenerates in a different camera pose, so either one alone fails
    somewhere a broadcast camera actually sits. Measured on synthetic cameras:
    looking down the length of the table drives the orthogonality coefficient to
    1.5e-04 while the equal length coefficient is 3.8e+03, and a high oblique
    view reverses it exactly. Solving both together recovers the focal length to
    better than 0.001 percent in either.
    """
    cx, cy = principal
    g1, g2 = inverse_h[:, 0], inverse_h[:, 1]

    def centred_dot(a, b):
        return (a[0] - cx * a[2]) * (b[0] - cx * b[2]) + \
               (a[1] - cy * a[2]) * (b[1] - cy * b[2])

    coefficients = np.array([
        centred_dot(g1, g2),
        centred_dot(g1, g1) - centred_dot(g2, g2),
    ])
    targets = np.array([
        -g1[2] * g2[2],
        g2[2] ** 2 - g1[2] ** 2,
    ])
    denominator = coefficients @ coefficients
    if denominator == 0:
        raise CalibrationError("focal length is not determined by this homography")
    inverse_square = (coefficients @ targets) / denominator
    if inverse_square <= 0:
        raise CalibrationError(
            "focal length solved negative, so the assumed principal point is "
            "inconsistent with this homography. A near fronto parallel view of "
            "the table does not determine it"
        )
    return float(1.0 / np.sqrt(inverse_square))


def camera_from_keypoints(image_xy, visible=None, principal=None,
                          image_size=(1920, 1080)) -> CameraPose:
    """Recover camera pose from the table keypoints.

    Args:
        image_xy: (13, 2) pixel positions, as `homography_from_keypoints`.
        visible: optional length 13 mask.
        principal: assumed principal point. Defaults to the image centre.
        image_size: used only to default the principal point.

    **The principal point is assumed, not estimated**, and that is the weakest
    part of this. One homography carries eight degrees of freedom and cannot
    determine focal length, principal point and pose together. The image centre
    is the standard assumption for broadcast footage and is usually close.
    `net_top_residual_px` is what makes it checkable: keypoints 9 and 10 take
    part in neither the homography nor the pose fit, so reprojecting them is an
    independent measurement of whether the whole model holds. A pose with a
    large residual there should be rejected by the caller rather than used.
    """
    homography = homography_from_keypoints(image_xy, visible)
    if principal is None:
        principal = (image_size[0] / 2.0, image_size[1] / 2.0)

    inverse_h = np.linalg.inv(homography)          # table metres to pixels
    focal = _focal_from_homography(inverse_h, principal)

    cx, cy = principal
    intrinsics = np.array([[focal, 0.0, cx], [0.0, focal, cy], [0.0, 0.0, 1.0]])
    columns = np.linalg.inv(intrinsics) @ inverse_h

    # The lengths of r1 and r2 are both 1, so either fixes the scale. Their mean
    # is used because noise makes them differ and neither is the better estimate.
    scale = (np.linalg.norm(columns[:, 0]) + np.linalg.norm(columns[:, 1])) / 2.0
    if scale == 0:
        raise CalibrationError("degenerate homography: zero scale")
    # The plane must be in front of the camera. The sign of the scale is what
    # decides that, and getting it wrong mirrors the whole reconstruction.
    if columns[2, 2] < 0:
        scale = -scale
    columns = columns / scale

    r1, r2, translation = columns[:, 0], columns[:, 1], columns[:, 2]
    rotation = np.column_stack([r1, r2, np.cross(r1, r2)])
    # Noise leaves this not quite orthonormal. The nearest rotation in the
    # Frobenius sense is the SVD with the singular values replaced by ones.
    u, _, vt = np.linalg.svd(rotation)
    rotation = u @ np.diag([1.0, 1.0, np.linalg.det(u @ vt)]) @ vt

    pose = CameraPose(focal, principal, rotation, translation, homography)
    pose.net_top_residual_px = _net_top_residual(pose, image_xy, visible)
    return pose


def _net_top_residual(pose, image_xy, visible):
    """Reprojection error at keypoints 9 and 10, which nothing else used."""
    image_xy = np.asarray(image_xy, dtype=np.float64)
    mask = np.ones(len(KEYPOINTS_3D), dtype=bool) if visible is None \
        else np.asarray(visible, dtype=bool)
    tops = [i for i in (9, 10) if mask[i]]
    if not tops:
        return None
    predicted = project(pose, _to_surface_frame(KEYPOINTS_3D[tops]))
    return float(np.linalg.norm(predicted - image_xy[tops], axis=1).max())


def _to_surface_frame(points_3d) -> np.ndarray:
    """`KEYPOINTS_3D` measures z from the floor; the pose frame measures it from
    the playing surface."""
    points = np.atleast_2d(np.asarray(points_3d, dtype=np.float64)).copy()
    points[:, 2] -= TABLE_HEIGHT
    return points


def project(pose: CameraPose, points_xyz) -> np.ndarray:
    """Project surface frame metres to pixels. z is height above the surface."""
    points = np.atleast_2d(np.asarray(points_xyz, dtype=np.float64))
    camera_frame = points @ pose.rotation.T + pose.translation
    image = camera_frame @ pose.intrinsics.T
    with np.errstate(divide="ignore", invalid="ignore"):
        return image[:, :2] / image[:, 2:3]


def plane_projection(pose: CameraPose, image_xy, height_m: float = 0.0) -> np.ndarray:
    """Where a pixel's camera ray meets the horizontal plane at `height_m`.

    `height_m` is measured from the playing surface, so 0 reproduces the
    homography and `BALL_RADIUS` is the plane a bouncing ball's centre sits on.

    Points whose ray never reaches the plane, or reaches it behind the camera,
    come back as NaN rather than raising, for the reason `to_table_metres`
    gives: this runs once per detected frame.
    """
    image_xy = np.atleast_2d(np.asarray(image_xy, dtype=np.float64))
    homogeneous = np.hstack([image_xy, np.ones((len(image_xy), 1))])
    directions = homogeneous @ np.linalg.inv(pose.intrinsics).T @ pose.rotation
    centre = pose.centre

    with np.errstate(divide="ignore", invalid="ignore"):
        steps = (height_m - centre[2]) / directions[:, 2]
        points = centre + directions * steps[:, None]
    # A negative step is the plane behind the camera, which is not a position.
    points[steps <= 0] = np.nan
    return points[:, :2]


def bounce_placement_m(pose: CameraPose, image_xy):
    """Where a bounce happened, and whether it happened on the table.

    Returns `(table_xy, on_table)`. The gate comes back with the coordinates
    rather than being a separate call the caller may forget, which is the point:
    `is_on_table` is easy to leave out and a NaN slipped into a mean does not
    announce itself.

    **Projected at `BALL_RADIUS`, not at the surface.** At contact the ball
    centre is 20 mm up, and detection reports the centre. Treating it as though
    it were on the surface moved the placement 6 to 8 cm away from the camera at
    the pose measured in `tests/test_calibration.py`, always in the same
    direction, so it is a bias that no amount of averaging removes.
    """
    table_xy = plane_projection(pose, image_xy, height_m=BALL_RADIUS)
    return table_xy, is_on_table(table_xy)


def is_plausible_ball(pose: CameraPose, image_xy, margin_m: float = 0.5,
                      max_height_m: float = MAX_BALL_HEIGHT) -> np.ndarray:
    """Whether a pixel's camera ray passes through the volume play happens in.

    This is the distractor filter's geometric half, and it replaces the y band
    that `FAILURE-MODES` section 4a rules out. The band was the observed y range
    of correct predictions on the 743 evaluation frames, so anything carrying it
    reports on its own training data. This is a box in metres around a table
    whose size is regulation.

    **A volume, not the table outline.** A ball in flight is above the plane, so
    it does not project inside the table: at the pose measured, one 60 cm over
    the net projects 2.93 m down the table and outside it. Testing the outline
    would reject most of a rally.

    The box is the table plus `margin_m` horizontally, from the surface to
    `max_height_m`. Both are physical choices and neither is fitted to footage.

    **What it cannot do, stated because it is easy to assume otherwise.** This
    tests a ray, and one camera has no depth. Anything lying along a ray that
    passes through the volume is accepted no matter how far behind the table it
    is: a spectator 4 m past the end line, seen from a camera at the other end,
    is geometrically indistinguishable from a ball in play. What it does reject
    is anything whose ray misses the volume entirely, which covers the lighting
    rig, the floor, and the parts of the crowd that are high or wide.

    So this is a **necessary condition, not a sufficient one**. It is the
    geometric half of a distractor filter and the other half has to come from
    trajectory continuity, which is a separate piece of work. How much it
    removes on real footage is unmeasured, and no figure for it should be quoted
    until it is.
    """
    image_xy = np.atleast_2d(np.asarray(image_xy, dtype=np.float64))
    homogeneous = np.hstack([image_xy, np.ones((len(image_xy), 1))])
    directions = homogeneous @ np.linalg.inv(pose.intrinsics).T @ pose.rotation
    origin = pose.centre

    lower = np.array([-_HALF_L - margin_m, -_HALF_W - margin_m, 0.0])
    upper = np.array([_HALF_L + margin_m, _HALF_W + margin_m, max_height_m])

    # Slab method. A zero component means the ray is parallel to that pair of
    # faces, and the division gives infinities that carry the right meaning:
    # inside the slab everywhere, or outside it everywhere.
    with np.errstate(divide="ignore", invalid="ignore"):
        t_lower = (lower - origin) / directions
        t_upper = (upper - origin) / directions
    near = np.nanmax(np.minimum(t_lower, t_upper), axis=1)
    far = np.nanmin(np.maximum(t_lower, t_upper), axis=1)
    return (far >= np.maximum(near, 0.0)) & np.isfinite(near) & np.isfinite(far)
