"""Homography and coordinate projection, on a synthetic table.

Spec section 12 puts this third in test priority and says why: a silent bug here
corrupts every spatial number and the heatmap, and nothing looks wrong. So the
correspondences are synthetic and exact, and the assertions are in metres
against positions that were chosen rather than measured.

The camera below is a real pinhole projection of the real 3D keypoints, not a
homography applied to 2D points. That distinction is the whole point of this
file. Under a genuine camera the eleven keypoints on the playing surface are
related to their pixels by an exact homography and the two net top corners are
not, because they stand 0.1525 m above that plane. A test built by applying a
2D homography to all thirteen points would make the trap invisible, since every
point would satisfy the model by construction.

No database and no torch, except the one test that checks our copy of the
geometry against upstream's and skips without the hub cache.
"""

from __future__ import annotations

import numpy as np
import pytest

from src.api.services import calibration as cal


# --------------------------------------------------------- synthetic camera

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
    """A pinhole camera, roughly where a broadcast camera sits."""

    def __init__(self, centre=(-8.0, 0.0, 3.0), target=(0.0, 0.0, cal.TABLE_HEIGHT),
                 focal=1400.0, principal=(960.0, 540.0)):
        self.centre = np.asarray(centre, dtype=np.float64)
        self.rotation = look_at(centre, target)
        self.matrix = np.array([
            [focal, 0.0, principal[0]],
            [0.0, focal, principal[1]],
            [0.0, 0.0, 1.0],
        ])

    def project(self, points_3d) -> np.ndarray:
        points_3d = np.atleast_2d(np.asarray(points_3d, dtype=np.float64))
        camera_frame = (points_3d - self.centre) @ self.rotation.T
        image = camera_frame @ self.matrix.T
        return image[:, :2] / image[:, 2:3]


@pytest.fixture
def camera():
    return Camera()


@pytest.fixture
def pixels(camera):
    """All 13 keypoints as this camera sees them."""
    return camera.project(cal.KEYPOINTS_3D)


# ------------------------------------------------------------- the geometry

def test_the_table_is_regulation_size():
    assert (cal.TABLE_LENGTH, cal.TABLE_WIDTH, cal.TABLE_HEIGHT) == (2.74, 1.525, 0.76)
    assert cal.NET_HEIGHT == 0.1525
    # The net is 1.83 m against a 1.525 m table, so it overhangs by half of the
    # difference on each side.
    assert cal.NET_OVERHANG == pytest.approx((1.83 - 1.525) / 2)


def test_the_coplanar_set_is_the_eleven_points_on_the_playing_surface():
    """The trap, stated as an assertion.

    A homography maps a plane to a plane. Keypoints 9 and 10 are the net's top
    corners and are 0.1525 m above the surface, so they cannot take part.
    """
    assert len(cal.COPLANAR) == 11
    assert 9 not in cal.COPLANAR
    assert 10 not in cal.COPLANAR
    assert set(cal.COPLANAR) == {0, 1, 2, 3, 4, 5, 6, 7, 8, 11, 12}

    heights = cal.KEYPOINTS_3D[list(cal.COPLANAR), 2]
    assert np.allclose(heights, cal.TABLE_HEIGHT)
    excluded = cal.KEYPOINTS_3D[[9, 10], 2]
    assert np.allclose(excluded, cal.TABLE_HEIGHT + cal.NET_HEIGHT)


def test_our_keypoint_layout_is_upstreams():
    """Ordering is upstream's convention, so it is checked rather than trusted.

    The dimensions are ITTF facts and are ours to declare. Which index means
    "far right" is not a fact, and a silent reordering would put every bounce in
    the wrong half of the table while every test built on our own constant
    continued to pass.
    """
    torch = pytest.importorskip("torch", reason="upstream check needs the hub cache")
    from pathlib import Path
    import sys

    hub = Path(torch.hub.get_dir()) / "KieDani_UpliftingTableTennis_main"
    if not hub.is_dir():
        pytest.skip(f"torch.hub cache not found at {hub}")
    if str(hub) not in sys.path:
        sys.path.insert(0, str(hub))
    from tabledetection.helper_tabledetection import table_points

    assert np.array_equal(cal.KEYPOINTS_3D, np.asarray(table_points))


# ------------------------------------------------- known correspondences

def test_the_synthetic_camera_puts_the_table_on_screen(pixels):
    """A fixture check. If the camera were wrong every assertion below would be
    measuring the fixture rather than the code."""
    assert pixels.shape == (13, 2)
    assert np.isfinite(pixels).all()
    assert (pixels[:, 0] > 0).all() and (pixels[:, 0] < 1920).all()
    assert (pixels[:, 1] > 0).all() and (pixels[:, 1] < 1080).all()


def test_projecting_the_keypoints_recovers_their_metres(pixels):
    """The central claim: pixels in, correct table metres out."""
    homography = cal.homography_from_keypoints(pixels)
    recovered = cal.to_table_metres(homography, pixels[list(cal.COPLANAR)])
    expected = cal.KEYPOINTS_2D[list(cal.COPLANAR)]
    # Sub millimetre. The correspondences are exact, so anything larger is a bug
    # rather than noise.
    assert np.allclose(recovered, expected, atol=1e-6)


def test_the_table_centre_projects_to_the_origin(pixels, camera):
    homography = cal.homography_from_keypoints(pixels)
    centre_px = camera.project([[0.0, 0.0, cal.TABLE_HEIGHT]])
    assert np.allclose(cal.to_table_metres(homography, centre_px), [[0.0, 0.0]], atol=1e-6)


def test_a_known_point_inside_a_quarter_lands_in_that_quarter(pixels, camera):
    """Signs, which is where a plausible looking bug hides.

    Upstream's y is positive to the left. An axis flip would leave every
    magnitude correct and put every bounce in the wrong half.
    """
    target = np.array([[0.6, 0.4, cal.TABLE_HEIGHT]])  # far side, left of centre
    homography = cal.homography_from_keypoints(pixels)
    got = cal.to_table_metres(homography, camera.project(target))
    assert np.allclose(got, [[0.6, 0.4]], atol=1e-6)
    assert got[0, 0] > 0 and got[0, 1] > 0


def test_round_trip_through_pixels_and_back(pixels):
    homography = cal.homography_from_keypoints(pixels)
    table = np.array([[0.0, 0.0], [1.0, 0.5], [-1.2, -0.7]])
    assert np.allclose(cal.to_table_metres(homography, cal.to_image_px(homography, table)),
                       table, atol=1e-6)


# ------------------------------------------------------------- the trap

def test_including_the_net_top_corners_corrupts_the_metres(pixels):
    """Why `COPLANAR` exists, proved rather than asserted.

    Fitting all thirteen is accepted by every library that will take them and
    returns a matrix. This measures what that matrix does to the answer.
    """
    correct = cal.homography_from_keypoints(pixels)

    import cv2
    wrong, _ = cv2.findHomography(pixels, cal.KEYPOINTS_2D, method=0)
    assert wrong is not None, "the bad fit is expected to succeed, which is the danger"

    on_surface = list(cal.COPLANAR)
    truth = cal.KEYPOINTS_2D[on_surface]
    good_error = np.linalg.norm(
        cal.to_table_metres(correct, pixels[on_surface]) - truth, axis=1
    ).max()
    bad_error = np.linalg.norm(
        cal.to_table_metres(wrong, pixels[on_surface]) - truth, axis=1
    ).max()

    assert good_error < 1e-6

    # Measured: the coplanar fit is out by 4e-7 m and the all-thirteen fit by
    # **12.8 cm**, worst case, with 9 of the 11 surface keypoints past 6 cm. On
    # a table whose half is 1.37 m that is a tenth of a half, easily enough to
    # move a bounce between placement thirds, and it arrives as a plausible
    # looking number with no warning from anything.
    #
    # The bar is set at 5 cm rather than at the observed 12.8 so it is a
    # statement about what counts as material, not a transcription of this
    # camera. It leaves a 2.5x margin.
    assert bad_error > 0.05, f"expected a material error, got {bad_error:.4f} m"


def test_the_net_top_corners_cannot_be_forced_in_through_the_visible_mask(pixels):
    """Marking only 9 and 10 visible must not produce a calibration."""
    mask = np.zeros(13, dtype=bool)
    mask[[9, 10]] = True
    with pytest.raises(cal.CalibrationError, match="coplanar"):
        cal.homography_from_keypoints(pixels, visible=mask)


# ------------------------------------------------------- refusing to guess

def test_three_keypoints_are_not_enough(pixels):
    mask = np.zeros(13, dtype=bool)
    mask[[0, 1, 2]] = True
    with pytest.raises(cal.CalibrationError, match="need 4"):
        cal.homography_from_keypoints(pixels, visible=mask)


def test_four_coplanar_keypoints_are_enough(pixels):
    mask = np.zeros(13, dtype=bool)
    mask[[0, 1, 4, 5]] = True  # the four table corners
    homography = cal.homography_from_keypoints(pixels, visible=mask)
    recovered = cal.to_table_metres(homography, pixels[[0, 1, 4, 5]])
    assert np.allclose(recovered, cal.KEYPOINTS_2D[[0, 1, 4, 5]], atol=1e-6)


def test_nine_and_ten_do_not_count_toward_the_four(pixels):
    """Two on the surface plus both net tops is three usable, not four."""
    mask = np.zeros(13, dtype=bool)
    mask[[0, 1, 9, 10]] = True
    with pytest.raises(cal.CalibrationError, match="have 2"):
        cal.homography_from_keypoints(pixels, visible=mask)


def test_collinear_keypoints_are_refused(pixels):
    """A degenerate configuration must raise rather than return a matrix."""
    degenerate = pixels.copy()
    for i, index in enumerate([0, 1, 4, 5]):
        degenerate[index] = [100.0 + 10.0 * i, 200.0]  # all on one horizontal line
    mask = np.zeros(13, dtype=bool)
    mask[[0, 1, 4, 5]] = True
    with pytest.raises(cal.CalibrationError):
        cal.homography_from_keypoints(degenerate, visible=mask)


def test_the_wrong_shape_is_refused(pixels):
    with pytest.raises(cal.CalibrationError, match="13"):
        cal.homography_from_keypoints(pixels[:5])


def test_non_finite_keypoints_are_refused(pixels):
    broken = pixels.copy()
    broken[0] = [np.nan, np.nan]
    with pytest.raises(cal.CalibrationError, match="finite"):
        cal.homography_from_keypoints(broken)


# ------------------------------------------------------ quality measure

def test_a_perfect_fit_has_no_reprojection_error(pixels):
    """Exact correspondences leave residuals far below anything measurable.

    The bound is physical rather than numerical. Ball detection is evaluated at
    a 2 px tolerance and the ball is roughly 20 px across, so 1e-3 px is three
    orders of magnitude finer than the tightest number this project reports.

    It is not the float64 floor and is not meant to be. Measured residual here
    is about 4e-5 px, which is 4e-7 m on the table, and it comes from OpenCV's
    least squares DLT rather than from conditioning: the forward projection into
    metres and the reverse projection into pixels carry the same magnitude, so
    the matrix inversion is not the source. Chasing it lower would be measuring
    the solver.
    """
    homography = cal.homography_from_keypoints(pixels)
    errors = cal.reprojection_error_px(homography, pixels)
    assert np.nanmax(errors) < 1e-3

    # The quantity that actually reaches a heatmap is metres, so assert that
    # directly rather than inferring it from pixels.
    on_surface = list(cal.COPLANAR)
    residual_m = np.abs(
        cal.to_table_metres(homography, pixels[on_surface])
        - cal.KEYPOINTS_2D[on_surface]
    ).max()
    assert residual_m < 1e-6, "a micrometre on a 2.74 m table"

    # Points not in the fit are absent rather than zero, which would read as a
    # perfect result for a keypoint nothing checked.
    assert np.isnan(errors[9]) and np.isnan(errors[10])


def test_a_displaced_keypoint_shows_up_in_its_own_residual(pixels):
    """Per keypoint rather than a mean, so one bad corner is identifiable."""
    nudged = pixels.copy()
    nudged[4] += [30.0, 0.0]
    homography = cal.homography_from_keypoints(nudged)
    errors = cal.reprojection_error_px(homography, nudged)
    assert np.nanargmax(errors) == 4


# --------------------------------------------------------- on the table

def test_the_table_bounds_are_the_playing_surface():
    inside = [[0.0, 0.0], [1.36, 0.76], [-1.36, -0.76]]
    outside = [[1.38, 0.0], [0.0, 0.77], [-1.4, -0.8]]
    assert cal.is_on_table(inside).all()
    assert not cal.is_on_table(outside).any()


def test_the_net_posts_are_on_the_plane_but_not_on_the_table():
    """Keypoints 6 and 7 sit 0.1525 m beyond the edge. On the plane is not on
    the table, and a bounce there is not a bounce on the table."""
    posts = cal.KEYPOINTS_2D[[6, 7]]
    assert not cal.is_on_table(posts).any()
    # And no margin below the overhang admits them, which is the number a caller
    # would reach for when tolerating localisation error.
    assert not cal.is_on_table(posts, margin_m=0.15).any()
    assert cal.is_on_table(posts, margin_m=0.16).all()


def test_off_table_points_are_excluded_and_never_clamped():
    """Spec section 12 test 4. A clamped bounce is a fabricated observation in
    an edge cell, and it biases the placement splits the heatmap exists to show."""
    far = np.array([[50.0, 50.0]])
    assert not cal.is_on_table(far).any()
    # Nothing in the module moves a point to the boundary.
    assert cal.is_on_table(far, margin_m=0.0).shape == (1,)


def test_a_point_that_does_not_project_is_excluded_rather_than_raising(pixels):
    """A detection in the crowd has no finite position on the table plane.

    This runs once per detected frame, so it returns a non finite coordinate
    and lets `is_on_table` reject it, rather than ending a job over one bad
    detection.
    """
    homography = cal.homography_from_keypoints(pixels)
    horizon = cal.to_table_metres(homography, [[960.0, -100000.0]])
    assert not cal.is_on_table(horizon).any()


def test_nan_is_not_on_the_table():
    assert not cal.is_on_table([[np.nan, np.nan]]).any()


# ------------------------------------------------------------ the outline

def test_the_outline_is_the_four_corners_in_pixels(pixels, camera):
    """The physical prior that replaces the fitted y band.

    `FAILURE-MODES` section 4a: the interval 330 to 715 is the observed y range
    of correct predictions on the evaluation frames, so a filter carrying it is
    reported on its own training data. This is derived from the calibration and
    is fitted to nothing.
    """
    homography = cal.homography_from_keypoints(pixels)
    outline = cal.table_outline_px(homography)
    assert outline.shape == (4, 2)

    corners_3d = np.array([
        [-cal.TABLE_LENGTH / 2,  cal.TABLE_WIDTH / 2, cal.TABLE_HEIGHT],
        [ cal.TABLE_LENGTH / 2,  cal.TABLE_WIDTH / 2, cal.TABLE_HEIGHT],
        [ cal.TABLE_LENGTH / 2, -cal.TABLE_WIDTH / 2, cal.TABLE_HEIGHT],
        [-cal.TABLE_LENGTH / 2, -cal.TABLE_WIDTH / 2, cal.TABLE_HEIGHT],
    ])
    assert np.allclose(outline, camera.project(corners_3d), atol=1e-6)


def test_a_margin_widens_the_outline(pixels):
    homography = cal.homography_from_keypoints(pixels)
    tight = cal.table_outline_px(homography)
    loose = cal.table_outline_px(homography, margin_m=0.5)
    tight_area = _polygon_area(tight)
    loose_area = _polygon_area(loose)
    assert loose_area > tight_area


def _polygon_area(points) -> float:
    x, y = points[:, 0], points[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))


# ===========================================================================
# Camera pose: escaping the plane
# ===========================================================================
#
# A homography is enough for a point on the playing surface and wrong for
# everything else. These cover the two places that bites: bounce placement,
# where the ball centre sits one radius up, and the distractor filter, where a
# ball in flight is nowhere near the plane.

POSES = [
    ("down the length", {}),
    ("side on", {"centre": (0.0, -7.0, 3.0)}),
    ("oblique", {"centre": (-6.0, -4.0, 3.5)}),
    ("high oblique", {"centre": (-5.0, -5.0, 6.0)}),
    ("long lens", {"centre": (-14.0, -3.0, 4.0), "focal": 2600.0}),
]


def recovered(**kw):
    camera = Camera(**kw)
    return camera, cal.camera_from_keypoints(camera.project(cal.KEYPOINTS_3D))


@pytest.mark.parametrize("name,kw", POSES, ids=[p[0] for p in POSES])
def test_pose_recovers_focal_length_and_camera_position(name, kw):
    """Both intrinsic constraints are needed, and this is what proves it.

    The orthogonality and equal length constraints on the homography each go
    degenerate in a different camera pose: looking down the length of the table
    kills the first, a high oblique view kills the second. Solving them as a
    least squares pair survives both, and these five poses are chosen to include
    each degenerate case.
    """
    camera, pose = recovered(**kw)
    truth_focal = kw.get("focal", 1400.0)
    truth_centre = np.array(kw.get("centre", (-8.0, 0.0, 3.0))) \
        - np.array([0.0, 0.0, cal.TABLE_HEIGHT])

    assert pose.focal == pytest.approx(truth_focal, rel=1e-4)
    assert np.allclose(pose.centre, truth_centre, atol=1e-4)


@pytest.mark.parametrize("name,kw", POSES, ids=[p[0] for p in POSES])
def test_the_held_out_net_tops_reproject_exactly(name, kw):
    """Keypoints 9 and 10 are in neither fit, so this is a real check.

    They are barred from the homography for being off the plane and are not
    used to recover the pose. Reprojecting them therefore measures whether the
    model holds rather than restating how it was built.

    The bound is 1e-3 px on the same basis as the reprojection test above: three
    orders of magnitude finer than the 2 px tolerance ball detection is
    evaluated at. Observed is about 7e-6 px, which is the OpenCV DLT floor
    carried through the pose recovery rather than anything about this geometry.
    """
    camera, pose = recovered(**kw)
    assert pose.net_top_residual_px == pytest.approx(0.0, abs=1e-3)


def test_the_rotation_is_a_rotation():
    _, pose = recovered()
    assert np.allclose(pose.rotation @ pose.rotation.T, np.eye(3), atol=1e-9)
    assert np.linalg.det(pose.rotation) == pytest.approx(1.0)


def test_projection_round_trips_through_the_pose():
    camera, pose = recovered()
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.5, 0.3], [-1.2, -0.7, 1.2]])
    ours = cal.project(pose, points)
    theirs = camera.project(points + np.array([0.0, 0.0, cal.TABLE_HEIGHT]))
    assert np.allclose(ours, theirs, atol=1e-6)


def test_plane_projection_at_zero_height_agrees_with_the_homography():
    """The pose has to reproduce the homography it came from, or one of them is
    wrong and no test built on either would say which."""
    camera, pose = recovered()
    pixels = camera.project(cal.KEYPOINTS_3D)
    on_surface = list(cal.COPLANAR)
    from_pose = cal.plane_projection(pose, pixels[on_surface], height_m=0.0)
    from_homography = cal.to_table_metres(pose.homography, pixels[on_surface])
    assert np.allclose(from_pose, from_homography, atol=1e-6)


# --------------------------------------------------- the bounce placement bias

def test_projecting_a_bounce_onto_the_surface_is_biased_away_from_the_camera():
    """The bug this exists to prevent, measured before it is fixed.

    At contact the ball centre is one radius above the surface and detection
    reports the centre. Treating it as on the surface displaces it, always in
    the same direction, so it is a bias rather than noise and averaging over a
    rally does not remove it.
    """
    camera, pose = recovered()
    contacts = np.array([[0.0, 0.0], [1.0, 0.0], [-1.0, 0.0], [1.2, 0.6], [-1.2, -0.6]])
    raised = np.hstack([contacts, np.full((len(contacts), 1),
                                          cal.TABLE_HEIGHT + cal.BALL_RADIUS)])
    pixels = camera.project(raised)

    naive = cal.to_table_metres(pose.homography, pixels)
    errors = np.linalg.norm(naive - contacts, axis=1)
    assert errors.min() > 0.05, f"expected a material bias, got {errors.min():.4f} m"

    # A bias, not scatter: every contact moves the same way along the table,
    # which is what makes it survive averaging.
    displacement = naive[:, 0] - contacts[:, 0]
    assert (displacement > 0).all(), "the bias should be uniformly away from the camera"


def test_bounce_placement_corrects_the_bias_to_nothing():
    camera, pose = recovered()
    contacts = np.array([[0.0, 0.0], [1.0, 0.0], [-1.0, 0.0], [1.2, 0.6], [-1.2, -0.6]])
    raised = np.hstack([contacts, np.full((len(contacts), 1),
                                          cal.TABLE_HEIGHT + cal.BALL_RADIUS)])
    placement, on_table = cal.bounce_placement_m(pose, camera.project(raised))

    assert np.allclose(placement, contacts, atol=1e-6)
    assert on_table.all()


def test_bounce_placement_returns_its_gate_with_the_coordinates():
    """The gate is not a separate call the caller may forget.

    `is_on_table` is easy to leave out, and a NaN in a mean does not announce
    itself. Returning both together is the difference between enforcing the
    rule in the system and trusting whoever writes the next function.
    """
    camera, pose = recovered()
    off_table = camera.project([[3.0, 0.0, cal.TABLE_HEIGHT + cal.BALL_RADIUS]])
    placement, on_table = cal.bounce_placement_m(pose, off_table)
    assert placement.shape == (1, 2)
    assert on_table.shape == (1,)
    assert not on_table[0]


# ------------------------------------------------------------ the volume

def test_a_ball_in_flight_is_kept_although_the_table_outline_would_reject_it():
    """Why the filter is a volume and not the outline.

    Most of a rally happens above the plane, and a point above the plane
    projects to where its ray meets the plane, which is further from the camera
    than the ball is. The outline test would throw away good detections.
    """
    camera, pose = recovered()
    airborne = camera.project([[0.0, 0.0, cal.TABLE_HEIGHT + 0.60]])

    projected = cal.to_table_metres(pose.homography, airborne)
    assert not cal.is_on_table(projected)[0], "fixture check: the outline rejects it"
    assert cal.is_plausible_ball(pose, airborne)[0]


@pytest.mark.parametrize("label,position", [
    ("on the surface", (0.0, 0.0, 0.0)),
    ("30 cm over the net", (0.0, 0.0, 0.30)),
    ("60 cm over the net", (0.0, 0.0, 0.60)),
    ("1.5 m up, mid table", (0.8, 0.2, 1.5)),
    ("just past the end line", (1.6, 0.0, 0.10)),
])
def test_balls_in_the_play_volume_are_kept(label, position):
    camera, pose = recovered()
    world = [position[0], position[1], position[2] + cal.TABLE_HEIGHT]
    assert cal.is_plausible_ball(pose, camera.project([world]))[0]


@pytest.mark.parametrize("label,position", [
    ("lighting rig, 5 m up", (0.0, 0.0, 5.0)),
    ("floor, 3 m to the side", (0.0, 3.0, -0.7)),
    ("high in the stands", (0.0, 6.0, 4.0)),
])
def test_objects_whose_ray_misses_the_volume_are_rejected(label, position):
    camera, pose = recovered()
    world = [position[0], position[1], position[2] + cal.TABLE_HEIGHT]
    assert not cal.is_plausible_ball(pose, camera.project([world]))[0]


def test_the_volume_filter_cannot_reject_something_hiding_behind_the_table():
    """The limit of one camera, asserted so nobody assumes otherwise.

    This tests a ray, and a ray has no depth. A spectator directly past the far
    end, seen from a camera at the near end, lies on a ray that passes through
    the play volume and is accepted. That is not a defect to be fixed here; it
    is why this is a necessary condition and trajectory continuity is the other
    half of the filter.
    """
    camera, pose = recovered()
    behind = camera.project([[5.0, 0.0, cal.TABLE_HEIGHT + 1.5]])
    assert cal.is_plausible_ball(pose, behind)[0], (
        "a monocular ray test cannot reject this, and a test claiming it does "
        "would be describing a filter this project does not have"
    )


# ------------------------------------------------------- calibration quality

def test_the_net_top_residual_grows_with_keypoint_noise():
    """What makes the residual a usable quality gate rather than decoration.

    Measured on this pose: 1 px of keypoint noise gives about 2.5 px of residual
    and about 26 mm of bounce placement error, so the residual is a readable
    proxy for the error a caller actually cares about.
    """
    camera = Camera()
    pixels = camera.project(cal.KEYPOINTS_3D)
    rng = np.random.default_rng(0)

    residuals = []
    for sigma in (0.0, 1.0, 4.0):
        trials = []
        for _ in range(25):
            pose = cal.camera_from_keypoints(pixels + rng.normal(0, sigma, pixels.shape))
            trials.append(pose.net_top_residual_px)
        residuals.append(np.median(trials))

    assert residuals[0] < 1e-3
    assert residuals[0] < residuals[1] < residuals[2]
    # The point is that it is readable, not merely monotone: a pixel of noise
    # has to move the residual by something a caller could threshold on.
    assert residuals[1] > 1.0


def test_a_wrong_principal_point_shows_up_in_the_held_out_residual():
    """The assumption the pose rests on is checkable, which is the point of
    holding two keypoints out of every fit."""
    camera = Camera()
    pixels = camera.project(cal.KEYPOINTS_3D)

    honest = cal.camera_from_keypoints(pixels, principal=(960.0, 540.0))
    wrong = cal.camera_from_keypoints(pixels, principal=(1260.0, 540.0))

    assert honest.net_top_residual_px < 1e-3
    assert wrong.net_top_residual_px > 1.0
    # The contrast is the assertion. A gate on this number is only useful if a
    # wrong assumption moves it by orders of magnitude, not by a factor of two.
    assert wrong.net_top_residual_px > 1000 * honest.net_top_residual_px


def test_the_residual_is_absent_rather_than_zero_when_the_net_tops_are_not_seen():
    """Zero would read as a perfect check that never ran."""
    camera = Camera()
    pixels = camera.project(cal.KEYPOINTS_3D)
    mask = np.ones(13, dtype=bool)
    mask[[9, 10]] = False
    pose = cal.camera_from_keypoints(pixels, visible=mask)
    assert pose.net_top_residual_px is None


def test_describe_is_json_safe():
    import json
    _, pose = recovered()
    assert json.loads(json.dumps(pose.describe()))["focal_px"] > 0
