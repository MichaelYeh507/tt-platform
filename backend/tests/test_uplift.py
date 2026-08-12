"""Uplift: the windowing, the frame conversion, and the borrowed model.

Split in two on purpose.

Everything from `split_on_gaps` down to the physics fit is pure numpy and runs
everywhere, including CI, because it is arithmetic about indices and metres and
none of it needs a 1.2 GB checkpoint to be wrong in an interesting way.

The tests that load the model are marked `needs_hub` and skip without the
torch.hub cache. They are not tests of the borrowed detector, which
`CLAUDE.md` says not to write: they are tests of the **contract** between it and
this code, and every one of them exists because that contract has a way of
being silently violated. The keypoint layout, the coordinate frame and the
window length are each a constant that would produce plausible wrong numbers
rather than an error.

Numbers in this file are measured in `scripts/repro_uplift.py`.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

from src.api.services import calibration as cal
from src.api.services.bounce import find_bounces
from src.api.services.uplift import (
    Trajectory,
    split_on_gaps,
    tile_windows,
    uplift_span,
    windows_around,
)
from src.engines.uplifter import (
    KEYPOINT_VISIBLE,
    MAX_WINDOW,
    SEQ_LEN,
    TABLE_HEIGHT,
    UpliftError,
    to_surface_frame,
)
from src.eval import synthetic as syn

FPS = 50.0


def hub_dir():
    torch = pytest.importorskip("torch", reason="the hub cache needs torch")
    path = Path(torch.hub.get_dir()) / "KieDani_UpliftingTableTennis_main"
    if not path.is_dir():
        pytest.skip(f"torch.hub cache not found at {path}")
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
    return path


@pytest.fixture(scope="module")
def engine():
    hub_dir()
    from src.engines.uplifter import UpliftEngine

    return UpliftEngine()


@pytest.fixture
def arc():
    """One stroke with a contact, seen from a pose upstream trained over."""
    camera = syn.broadcast_camera(distance=10.0, theta_deg=58.0,
                                  phi_deg=95.0, focal=1600.0)
    frames, surface, contacts = syn.rally_arc(n_frames=30, fps=FPS)
    ball_px = camera.project(syn.to_floor_frame(surface))
    table_px = camera.project(cal.KEYPOINTS_3D)
    return camera, frames, surface, contacts, ball_px, table_px


# ------------------------------------------------------- the coordinate frame

def test_the_surface_frame_is_the_floor_frame_less_the_table_height():
    points = np.array([[0.0, 0.0, TABLE_HEIGHT], [1.0, -0.5, TABLE_HEIGHT + 0.3]])
    converted = to_surface_frame(points)
    assert np.allclose(converted[:, 2], [0.0, 0.3])
    assert np.allclose(converted[:, :2], points[:, :2]), "x and y must not move"


def test_converting_the_frame_does_not_mutate_the_caller_s_array():
    points = np.array([[0.0, 0.0, TABLE_HEIGHT]])
    to_surface_frame(points)
    assert points[0, 2] == TABLE_HEIGHT


def test_the_three_table_heights_agree():
    """The constant is declared in three places and a drift between any two of
    them moves every reconstructed height by the difference, silently."""
    assert TABLE_HEIGHT == cal.TABLE_HEIGHT == syn.TABLE_HEIGHT


def test_a_wrongly_shaped_array_is_refused():
    with pytest.raises(UpliftError):
        to_surface_frame(np.zeros((4, 2)))


# ------------------------------------------------------------ splitting spans

def test_a_continuous_span_is_one_segment():
    assert split_on_gaps(np.arange(20)) == [(0, 20)]


def test_a_gap_at_the_threshold_does_not_split():
    frames = np.array([0, 1, 2, 8, 9, 10])   # a jump of 6, which is the limit
    assert split_on_gaps(frames, max_gap_frames=6) == [(0, 6)]


def test_a_gap_over_the_threshold_splits():
    frames = np.array([0, 1, 2, 9, 10, 11])  # a jump of 7
    assert split_on_gaps(frames, max_gap_frames=6) == [(0, 3), (3, 6)]


def test_several_gaps_give_several_segments():
    frames = np.array([0, 1, 20, 21, 40, 41])
    assert split_on_gaps(frames, max_gap_frames=6) == [(0, 2), (2, 4), (4, 6)]


def test_frames_out_of_order_are_refused():
    with pytest.raises(ValueError, match="ascending"):
        split_on_gaps(np.array([0, 2, 1]))


def test_an_empty_span_has_no_segments():
    assert split_on_gaps(np.array([], dtype=int)) == []


# -------------------------------------------------------------- tiling windows

def test_a_span_inside_one_window_is_one_window():
    assert tile_windows(30, max_window=49) == [(0, 30)]


def test_a_span_at_the_window_length_is_still_one_window():
    assert tile_windows(49, max_window=49) == [(0, 49)]


def test_every_window_is_within_the_limit():
    for count in (50, 51, 100, 200, 999):
        for start, stop in tile_windows(count, max_window=MAX_WINDOW):
            assert stop - start <= MAX_WINDOW


def test_tiling_covers_every_sample():
    for count in (50, 73, 200, 501):
        covered = np.zeros(count, dtype=bool)
        for start, stop in tile_windows(count, max_window=MAX_WINDOW):
            covered[start:stop] = True
        assert covered.all(), f"a sample was left uncovered at count={count}"


def test_the_last_window_is_pulled_back_rather_than_left_short():
    """A stub final window would reconstruct the end of every span from less
    context than the rest, which is a systematic difference and not noise."""
    windows = tile_windows(60, max_window=49, overlap=0.5)
    assert windows[-1] == (11, 60)
    assert windows[-1][1] - windows[-1][0] == 49


def test_a_larger_overlap_gives_more_windows():
    few = tile_windows(200, max_window=49, overlap=0.25)
    many = tile_windows(200, max_window=49, overlap=0.75)
    assert len(many) > len(few)


def test_an_impossible_overlap_is_refused():
    with pytest.raises(ValueError):
        tile_windows(100, max_window=49, overlap=1.0)


def test_a_window_of_one_is_refused():
    with pytest.raises(ValueError):
        tile_windows(100, max_window=1)


# ----------------------------------------------------------- anchored windows

def test_an_anchor_ends_up_near_the_middle_of_its_window():
    windows = windows_around([100], count=200, max_window=49)
    holding = [w for w in windows if w[0] <= 100 < w[1]]
    assert holding
    start, stop = holding[0]
    assert abs((start + stop) / 2 - 100) <= 1


def test_an_anchor_at_the_edge_is_clipped_rather_than_running_off():
    for anchor in (0, 199):
        for start, stop in windows_around([anchor], count=200, max_window=49):
            assert 0 <= start < stop <= 200
            assert stop - start <= 49


def test_anchored_windows_still_cover_the_whole_span():
    covered = np.zeros(200, dtype=bool)
    for start, stop in windows_around([20, 180], count=200, max_window=49):
        covered[start:stop] = True
    assert covered.all(), "anchoring must not leave islands around the contacts"


def test_repeated_anchors_do_not_repeat_windows():
    windows = windows_around([100, 100, 100], count=200, max_window=49)
    assert len(windows) == len(set(windows))


# ------------------------------------------------------------- the fixture

def test_the_generator_puts_the_ball_on_the_surface_at_each_contact():
    """A fixture check. Every number below is measured against this trajectory,
    so if it does not touch the table the measurements are of nothing.

    **Not checked by interpolating between the 50 fps samples.** A contact is a
    corner rather than a smooth minimum, so the straight line between the two
    samples bracketing it passes above the vertex: at these speeds that chord
    sits about 11 mm high, which is half a ball. The first version of this test
    interpolated and then wanted a 10 mm tolerance to pass, which would have
    been the tolerance absorbing a real property of the trajectory.

    Resampling the same physics finely enough that the corner is resolved tests
    the generator instead of the sampling.
    """
    fine_fps = 2000.0
    ratio = int(fine_fps / FPS)
    _, coarse, contacts = syn.rally_arc(n_frames=65, fps=FPS, contacts=2,
                                        launch_z=0.45, launch_vz=1.05)
    frames, surface, fine_contacts = syn.rally_arc(
        n_frames=65 * ratio, fps=fine_fps, contacts=2,
        launch_z=0.45, launch_vz=1.05,
    )
    assert len(contacts) == 2
    assert np.allclose(contacts, fine_contacts), (
        "the contact times are physics and must not depend on the frame rate"
    )

    times = frames / fine_fps
    for contact in fine_contacts:
        near = np.abs(times - contact) <= 1.0 / fine_fps
        assert surface[near, 2].min() == pytest.approx(syn.BALL_RADIUS, abs=1e-3)

    # And the 50 fps sampling the measurements actually use never goes below the
    # surface, which is the failure that would make a reconstruction meaningless.
    assert coarse[:, 2].min() >= syn.BALL_RADIUS - 1e-9


def test_the_camera_puts_the_table_and_the_ball_on_screen(arc):
    camera, _, _, _, ball_px, table_px = arc
    assert camera.sees(table_px).all()
    assert camera.sees(ball_px).all()


def test_the_pose_used_for_measurement_is_inside_upstreams_training_range():
    assert syn.in_training_distribution(10.0, 58.0, 95.0, 1600.0)


def test_a_pose_outside_the_training_range_is_reported_as_outside():
    assert not syn.in_training_distribution(6.0, 25.0, 110.0, 1200.0)
    assert not syn.in_training_distribution(10.0, 58.0, 95.0, 300.0)


# ------------------------------------------------- the physics fallback

def test_the_gravity_fit_recovers_an_arc_exactly_from_exact_pixels(arc):
    """Not a claim about the fit's usefulness. It proves the camera, the frame
    conversion and the fixture agree before any learned model is involved: if
    this were not exact, every model number measured against the same fixture
    would be measuring the fixture."""
    camera, frames, surface, contacts, ball_px, _ = arc
    times = frames / FPS
    after = times > contacts[0] + 0.02
    fitted = syn.fit_gravity_parabola(camera, ball_px[after], times[after])
    truth = syn.to_floor_frame(surface)[after]
    assert np.abs(fitted - truth).max() < 1e-6


def test_the_gravity_fit_collapses_under_a_pixel_of_noise(arc):
    """The measured reason the model is borrowed rather than replaced by this.

    One camera carries depth only in the departure from a straight line that
    gravity produces, which over a short arc is a fraction of a pixel, so the
    system is ill conditioned. This asserts the collapse rather than a
    tolerance, because the collapse is the finding.
    """
    camera, frames, surface, contacts, ball_px, _ = arc
    times = frames / FPS
    after = times > contacts[0] + 0.02
    truth = syn.to_floor_frame(surface)[after]

    rng = np.random.default_rng(0)
    errors = []
    for _ in range(10):
        noisy = ball_px[after] + rng.normal(0.0, 1.0, ball_px[after].shape)
        fitted = syn.fit_gravity_parabola(camera, noisy, times[after])
        errors.append(np.linalg.norm(fitted - truth, axis=1).mean())
    assert np.median(errors) > 1.0, (
        "the gravity fit is expected to be metres wrong with a pixel of noise; "
        "if this now passes, the conditioning changed and the borrow or build "
        "decision in docs/PROJECT-STATE.md should be revisited"
    )


def test_the_gravity_fit_needs_three_samples():
    camera = syn.broadcast_camera()
    with pytest.raises(ValueError):
        syn.fit_gravity_parabola(camera, np.zeros((2, 2)), np.zeros(2))


# ------------------------------------------------------------ the trajectory

def test_a_trajectory_with_no_contacts_reports_no_accurate_region():
    trajectory = Trajectory(
        frames=np.arange(5), positions_m=np.zeros((5, 3)), fps=FPS,
        spin=np.zeros((1, 3)), window_index=np.zeros(5, dtype=int),
    )
    assert not trajectory.near_contact().any()
    assert trajectory.describe()["near_contact_samples"] == 0


# ------------------------------------------------------- the borrowed model

@pytest.mark.needs_hub
def test_upstreams_table_height_is_the_one_we_subtract():
    """The 0.76 m the whole reconstruction is shifted by is upstream's constant,
    so it is read from upstream rather than trusted."""
    hub_dir()
    from uplifting.helper import TABLE_HEIGHT as upstream_height

    assert upstream_height == TABLE_HEIGHT


@pytest.mark.needs_hub
def test_upstreams_world_frame_puts_the_playing_surface_at_the_table_height():
    """The model emits positions in the frame `table_points` is written in, so
    the surface being at z = TABLE_HEIGHT there is what makes the subtraction
    right. Checked directly rather than inferred from the error being smaller."""
    hub_dir()
    from uplifting.helper import table_points

    surface_points = np.asarray(table_points)[[0, 1, 2, 3, 4, 5, 8, 11, 12]]
    assert np.allclose(surface_points[:, 2], TABLE_HEIGHT)


@pytest.mark.needs_hub
def test_upstreams_visible_flag_is_the_one_we_send():
    hub_dir()
    from tabledetection.helper_tabledetection import KEYPOINT_VISIBLE as upstream_flag

    assert float(upstream_flag) == KEYPOINT_VISIBLE


@pytest.mark.needs_hub
def test_a_full_length_window_is_what_upstream_refuses(engine):
    """MAX_WINDOW is 49 rather than 50 because of this, and it is asserted rather
    than commented.

    `uplifting/model.py` accepts a mask that is 0/1 or -1e9/0. A window with
    every sample valid makes the mask all ones, whose min and max are both 1, and
    that satisfies neither branch. Upstream's own `_uplifting_transform` builds
    exactly this for any shot with SEQ_LEN or more valid detections, so their
    documented pipeline raises on it too. If this test ever fails, upstream fixed
    it and MAX_WINDOW can go back up.
    """
    import torch

    device = engine.device
    ball = torch.zeros((1, SEQ_LEN, 2), device=device)
    table = torch.zeros((1, 13, 3), device=device)
    table[0, :, 2] = KEYPOINT_VISIBLE
    times = torch.zeros((1, SEQ_LEN), device=device)
    all_valid = torch.ones((1, SEQ_LEN), device=device)

    with pytest.raises(ValueError, match="wrong format for masks"):
        engine.model(ball, table, all_valid, times)

    # One padded sample is all it takes, which is why the limit is SEQ_LEN - 1.
    almost = torch.ones((1, SEQ_LEN), device=device)
    almost[0, -1] = 0.0
    engine.model(ball, table, almost, times)


@pytest.mark.needs_hub
def test_the_engine_refuses_a_window_it_cannot_run(engine, arc):
    _, frames, _, _, ball_px, table_px = arc
    too_many = np.repeat(ball_px[:1], MAX_WINDOW + 1, axis=0)
    with pytest.raises(UpliftError, match="MAX_WINDOW"):
        engine.predict_window(too_many, table_px, np.arange(MAX_WINDOW + 1) / FPS)


@pytest.mark.needs_hub
def test_the_engine_refuses_missing_detections_rather_than_normalising_them(
        engine, arc):
    """A NaN row would be divided by the resolution and read as a detection at
    NaN, which the model has no way to reject. Misses are dropped by the caller."""
    _, frames, _, _, ball_px, table_px = arc
    holed = ball_px.copy()
    holed[5] = np.nan
    with pytest.raises(UpliftError, match="non-finite"):
        engine.predict_window(holed, table_px, frames / FPS)


@pytest.mark.needs_hub
def test_the_model_emits_the_floor_frame_and_the_engine_converts_it(engine, arc):
    """The trap this module exists to prevent, asserted as a difference of
    0.76 m rather than as a tolerance on the converted output.

    Both scorings are of the same prediction. If the engine stopped converting,
    the second assertion fails by about the table height rather than drifting.
    """
    _, frames, surface, _, ball_px, table_px = arc
    converted, _ = engine.predict_window(ball_px, table_px, frames / FPS)

    against_surface = np.linalg.norm(converted - surface, axis=1).mean()
    against_floor = np.linalg.norm(converted - syn.to_floor_frame(surface), axis=1).mean()
    assert against_surface < against_floor, (
        "the engine's output should be closer to surface frame truth than to "
        "floor frame truth; if it is not, to_surface_frame is not being applied"
    )
    assert against_floor - against_surface > 0.3


@pytest.mark.needs_hub
def test_the_reconstruction_is_most_accurate_near_the_contact(engine, arc):
    """The finding the whole design rests on, asserted as an ordering.

    An absolute tolerance would be a number copied out of one run of
    `repro_uplift.py` and would fail for reasons that are not defects. What is
    being claimed is the shape: error grows with distance from the contact.
    """
    _, frames, surface, contacts, ball_px, table_px = arc
    trajectory = uplift_span(engine, frames, ball_px, table_px, fps=FPS)
    error = np.linalg.norm(trajectory.positions_m - surface, axis=1)

    distance = np.abs(frames - contacts[0] * FPS)
    near = error[distance <= 2]
    far = error[distance >= 13]
    assert len(near) and len(far)
    assert near.mean() < far.mean() / 3, (
        f"near contact {near.mean():.3f} m against far {far.mean():.3f} m"
    )
    assert near.mean() < 0.15, "near contact accuracy is what bounce placement uses"


@pytest.mark.needs_hub
def test_a_span_longer_than_one_window_is_reconstructed_throughout(engine):
    """The stitching path. A 65 frame span cannot be one window, so this fails
    if tiling, stitching or the segment offsets are wrong."""
    camera = syn.broadcast_camera(distance=10.0, theta_deg=58.0,
                                  phi_deg=95.0, focal=1600.0)
    frames, surface, _ = syn.rally_arc(n_frames=65, contacts=2,
                                       launch_z=0.45, launch_vz=1.05)
    ball_px = camera.project(syn.to_floor_frame(surface))
    table_px = camera.project(cal.KEYPOINTS_3D)

    trajectory = uplift_span(engine, frames, ball_px, table_px, fps=FPS)
    assert len(trajectory.windows) > 1
    assert np.isfinite(trajectory.positions_m).all(), "a sample was left unfilled"
    assert (trajectory.window_index >= 0).all()


@pytest.mark.needs_hub
def test_a_span_broken_by_a_long_gap_is_reconstructed_in_pieces(engine):
    """Both sides of a gap are reconstructed, and nothing is interpolated across
    it. The gap is wide enough to have hidden a whole arc."""
    camera = syn.broadcast_camera(distance=10.0, theta_deg=58.0,
                                  phi_deg=95.0, focal=1600.0)
    frames, surface, _ = syn.rally_arc(n_frames=40, fps=FPS)
    keep = np.ones(len(frames), dtype=bool)
    keep[15:27] = False                      # a 12 frame hole
    frames, surface = frames[keep], surface[keep]
    ball_px = camera.project(syn.to_floor_frame(surface))
    table_px = camera.project(cal.KEYPOINTS_3D)

    trajectory = uplift_span(engine, frames, ball_px, table_px, fps=FPS)
    assert len(trajectory.windows) == 2, "the gap should have split the span"
    assert np.isfinite(trajectory.positions_m).all()
    assert len(trajectory.frames) == len(frames), "no frame is invented over the gap"


@pytest.mark.needs_hub
def test_bounce_detection_finds_a_contact_in_a_reconstructed_trajectory(engine, arc):
    """The first time bounce.py sees anything other than an exact parabola.

    Deliberately the fixture that works. The ones that do not are a single
    mechanism, measured in `scripts/repro_uplift.py` and recorded as an open
    item in `docs/PROJECT-STATE.md`: `_refine` requires a fitted branch to reach
    an absolute height of BALL_RADIUS, and a reconstruction that bottoms out a
    few centimetres high is refused. Nothing here is loosened to hide that.
    """
    _, frames, surface, contacts, ball_px, table_px = arc
    trajectory = uplift_span(engine, frames, ball_px, table_px, fps=FPS)
    found = find_bounces(trajectory.frames, trajectory.positions_m, fps=FPS)

    assert found, "no contact found in a trajectory that certainly has one"
    nearest = min(found, key=lambda b: abs(b.time_s - contacts[0]))
    assert abs(nearest.frame - contacts[0] * FPS) < 1.0

    truth_index = int(round(contacts[0] * FPS))
    placement = np.linalg.norm([nearest.x_m - surface[truth_index, 0],
                                nearest.y_m - surface[truth_index, 1]])
    assert placement < 0.15, "placement is the number Phase 2a wants from this"
    assert nearest.on_table
