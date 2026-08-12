"""From a 2D ball track to a 3D trajectory in table metres.

Spec section 13 orders Phase 2a as detection, calibration, **uplift**, bounce
detection, rally segmentation. This is the third step and it is what turns the
detector's pixels into the input `bounce.py` was written against but has never
seen: an (N, 3) array of surface frame metres.

The model is borrowed. `engines/uplifter.py` says why and what it owns. This
file owns the part upstream does not have, which is everything between a span of
video and a single window the model will accept.

---

**The accuracy is not uniform along the trajectory, and that governs the whole
design.** Measured in `scripts/repro_uplift.py`: on a synthetic arc through a
known camera, the reconstruction is within about 3 cm of truth near the table
contact and degrades roughly linearly with distance from it, reaching 90 cm or
more at the far end of a 30 frame window. Moving the contact to the start, the
middle or the end of the window moves the accurate region with it, so this
tracks the contact and not the position in the sequence.

That is physically what one would expect rather than a defect. A single camera
does not measure depth; what pins it is the ball touching a plane whose position
is known from the table. Away from a contact the depth is recovered only from
the curvature gravity puts into the track, which over a few frames is a fraction
of a pixel.

Two consequences, and both are load bearing.

  **What downstream may claim from this differs along the trajectory.** Bounce
  placement is a question asked exactly at a contact and is the accurate case.
  A ball speed averaged over a whole arc, or an apex height, is asked where the
  reconstruction is weakest. No such number should be reported without its own
  measurement, and `Trajectory.frames_from_contact` is carried so a caller
  cannot avoid knowing which regime a frame is in.

  Placing windows on the contacts, which was the obvious response, **was built,
  measured and removed**. The reasoning was that if accuracy is best near a
  contact then a contact should sit at the centre of its window, so a first pass
  found the contacts and a second re-windowed around them. It does not help:
  over a 200 frame span at three poses the near contact error went 2.6 to 2.9,
  1.9 to 2.4 and 1.8 to 2.1 cm, so slightly worse, for the cost of a second full
  inference pass. The measurement that motivated it says why in hindsight. What
  was measured is that the accurate region **moves with the contact**, at 2.3,
  2.4 and 3.4 cm as the contact was placed at the start, the middle and the end
  of a window. Position in the window was the variable shown not to matter, and
  re-centring changes only that. `uplift_span` still takes `anchors`, because
  that is what made the measurement possible and it costs one argument.

---

**Spin is carried and not claimed.** The model returns a 3 vector and
`trajectories.spin` exists to hold it. It is the model's output, not a
measurement: nothing in this project has yet checked it against anything. The
TTHQ event annotations do carry `Topspin` and `Backspin` labels, so a spin
number is checkable in principle and this is a Phase 4 question rather than a
banned metric under hard rule 2. Until an `eval_runs` row exists, it is stored
and never reported as a rate, a score or a classification.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from src.api.services.bounce import MAX_BRACKET_GAP_FRAMES

# Re-exported so callers do not have to import the engine to know the limit.
from src.engines.uplifter import MAX_WINDOW, TABLE_HEIGHT  # noqa: F401

# How much of a window is shared with its neighbour when a span is tiled.
#
# An overlap exists so that no output frame has to be taken from the extreme
# edge of a window, and it is expressed as a fraction of the window rather than
# a frame count so that it scales when the window does. A half window overlap
# means every interior frame appears in two windows and the stitch has a choice
# for all of them.
DEFAULT_OVERLAP = 0.5

# The tolerance around a contact within which the reconstruction is treated as
# the accurate regime. Four frames at 50 fps is 80 ms either side, which is the
# span the measurement in `repro_uplift.py` reports the near contact figure over.
# It is a reporting boundary, not a filter: nothing is dropped for being outside
# it.
CONTACT_NEIGHBOURHOOD_FRAMES = 4


@dataclass(frozen=True)
class Trajectory:
    """A reconstructed 3D ball track over one span of video.

    Attributes:
        frames: (N,) frame indices, ascending, only frames the ball was detected
            in. Misses are absent rather than NaN; see `uplift_span`.
        positions_m: (N, 3) metres in the **surface frame**, so z = 0 is the
            playing surface. This is exactly `bounce.find_bounces`'s contract.
        fps: frames per second the times were built from.
        spin: (W, 3) one row per window, the model's raw output. Carried, not
            claimed. See the module docstring.
        window_index: (N,) which window each frame's position was taken from.
        frames_from_contact: (N,) frames to the nearest contact, or None when
            the contacts are not known. A caller reading a height or a speed
            far from a contact is reading the weak regime and this is how it
            finds out which frames those are.

            **Nothing in this module sets it.** Contacts come from
            `bounce.find_bounces`, which runs on the trajectory this returns,
            so the job handler is the layer that knows both and it is the one
            that fills this in. It is None here rather than absent because a
            caller has to be able to tell 'no contacts' from 'not asked'.
    """

    frames: np.ndarray
    positions_m: np.ndarray
    fps: float
    spin: np.ndarray
    window_index: np.ndarray
    frames_from_contact: np.ndarray | None = None
    windows: list[tuple[int, int]] = field(default_factory=list)

    def near_contact(self, tolerance=CONTACT_NEIGHBOURHOOD_FRAMES) -> np.ndarray:
        """Which frames are in the accurate regime. All False when unknown."""
        if self.frames_from_contact is None:
            return np.zeros(len(self.frames), dtype=bool)
        return self.frames_from_contact <= tolerance

    def describe(self) -> dict:
        return {
            "samples": int(len(self.frames)),
            "frame_range": [int(self.frames[0]), int(self.frames[-1])]
            if len(self.frames) else None,
            "windows": len(self.windows),
            "fps": self.fps,
            "near_contact_samples": int(self.near_contact().sum()),
        }


def split_on_gaps(frames, max_gap_frames: int = MAX_BRACKET_GAP_FRAMES):
    """Break a frame index array wherever the detector lost the ball for too long.

    Returns a list of (start, stop) index pairs into `frames`, half open.

    The model has no per sample validity input beyond the padding mask, so a
    missed detection can only be dropped, and dropping it hands the model two
    samples further apart in time than any it saw in training. A short gap is
    inside what it was trained for: `randmiss_prob = 0.05` in the checkpoint's
    own hyperparameters drops about one sample in twenty. A long one is not.

    The threshold is `bounce.MAX_BRACKET_GAP_FRAMES` and the reasoning is the
    same one, borrowed rather than restated: an arc needs about six frames at
    50 fps before either of its contacts is resolvable, so a gap wider than that
    can conceal a whole arc. Bridging one would let the model interpolate across
    a bounce it never saw, and the result would be a smooth trajectory through a
    contact that is simply absent. Splitting instead costs the samples adjacent
    to the gap and invents nothing.
    """
    frames = np.asarray(frames)
    if len(frames) == 0:
        return []
    if np.any(np.diff(frames) <= 0):
        raise ValueError("frames must be strictly ascending")
    breaks = np.flatnonzero(np.diff(frames) > max_gap_frames) + 1
    bounds = [0, *breaks.tolist(), len(frames)]
    return [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]


def tile_windows(count, max_window: int = MAX_WINDOW, overlap: float = DEFAULT_OVERLAP):
    """Cover `count` samples with windows of at most `max_window`, overlapping.

    Returns a list of (start, stop) index pairs, half open, in order. The last
    window is pulled back to end exactly at `count` rather than being left short,
    so no window is smaller than it needs to be and the final samples are not the
    only ones reconstructed from a stub.

    Pure, and tested without torch.
    """
    if count <= 0:
        return []
    if max_window < 2:
        raise ValueError("max_window must be at least 2")
    if not 0.0 <= overlap < 1.0:
        raise ValueError("overlap must be in [0, 1)")
    if count <= max_window:
        return [(0, count)]

    step = max(1, int(round(max_window * (1.0 - overlap))))
    windows = []
    start = 0
    while True:
        stop = min(start + max_window, count)
        windows.append((start, stop))
        if stop >= count:
            break
        start += step
    # Pull the final window back so it is full length rather than a stub.
    last_start, last_stop = windows[-1]
    if last_stop - last_start < max_window:
        windows[-1] = (max(0, count - max_window), count)
    return windows


def windows_around(anchors, count, max_window: int = MAX_WINDOW):
    """Windows centred on `anchors`, then whatever it takes to cover the rest.

    `anchors` are sample indices, normally the samples nearest a detected
    contact. Each becomes the centre of a full length window, clipped to the
    span. Any samples no anchored window reaches are then covered by tiling, so
    the output is still a full trajectory rather than islands around the
    contacts.

    Pure, and tested without torch.
    """
    if count <= 0:
        return []
    if count <= max_window:
        return [(0, count)]

    half = max_window // 2
    windows = []
    for anchor in sorted({int(a) for a in anchors}):
        start = int(np.clip(anchor - half, 0, count - max_window))
        windows.append((start, start + max_window))

    covered = np.zeros(count, dtype=bool)
    for start, stop in windows:
        covered[start:stop] = True
    if not covered.all():
        for start, stop in tile_windows(count, max_window):
            if not covered[start:stop].all():
                windows.append((start, stop))
                covered[start:stop] = True
    return sorted(set(windows))


def _stitch(count, windows, results, preference):
    """Take each sample from the window that `preference` scores lowest for it.

    `preference(sample_index, window_index, start, stop)` returns a cost. Ties go
    to the earlier window, which only matters for reproducibility.
    """
    best_cost = np.full(count, np.inf)
    chosen = np.full(count, -1, dtype=int)
    positions = np.full((count, 3), np.nan)

    for window_index, ((start, stop), values) in enumerate(zip(windows, results)):
        for offset, sample in enumerate(range(start, stop)):
            cost = preference(sample, window_index, start, stop)
            if cost < best_cost[sample]:
                best_cost[sample] = cost
                chosen[sample] = window_index
                positions[sample] = values[offset]
    return positions, chosen


def uplift_span(engine, frames, ball_px, table_px, fps: float = 50.0,
                visible=None, max_window: int = MAX_WINDOW,
                overlap: float = DEFAULT_OVERLAP,
                max_gap_frames: int = MAX_BRACKET_GAP_FRAMES,
                anchors=None) -> Trajectory:
    """Reconstruct a 3D trajectory over one span of detected ball positions.

    Args:
        engine: an `engines.uplifter.UpliftEngine`.
        frames: (N,) frame indices, strictly ascending. **Only frames the ball
            was actually detected in.** A miss is an absent row, not a NaN row:
            the model has no per sample validity input, so a NaN would be
            normalised into a coordinate and read as a detection.
        ball_px: (N, 2) ball centres in 1920x1080 pixels.
        table_px: (13, 2) or (13, 3) table keypoints in the same pixels, one set
            for the span. Upstream filters a whole shot's keypoint detections
            down to one set with DBSCAN for the same reason: the table does not
            move, so per frame keypoints are repeated measurements of one thing.
        fps: frames per second.
        visible: optional length 13 keypoint visibility mask.
        anchors: optional sample indices to centre windows on. Normally left
            None. Kept because it is what `scripts/repro_uplift.py` uses to
            measure whether window placement matters, and the answer it got
            was no; see the module docstring.

    Returns:
        A `Trajectory`. Positions are surface frame metres, so it can be handed
        straight to `bounce.find_bounces`.

    **Nothing here writes to the database, and that is deliberate rather than an
    omission.** `trajectories.rally_id` is `not null` and references `rallies`,
    while rally segmentation is step 5 of Phase 2a and uplift is step 3, so no
    trajectory row can legally exist yet. Keeping this a pure function is the
    resolution that costs nothing: the schema stays as it is, no fabricated
    whole video rally is created to satisfy a foreign key, and persistence
    becomes the job handler's problem at the point where a rally genuinely
    exists. See `docs/PROJECT-STATE.md`.
    """
    frames = np.asarray(frames)
    ball_px = np.asarray(ball_px, dtype=np.float64)
    if frames.ndim != 1:
        raise ValueError(f"frames must be one dimensional, got {frames.shape}")
    if ball_px.shape != (len(frames), 2):
        raise ValueError(f"ball_px must be ({len(frames)}, 2), got {ball_px.shape}")
    if len(frames) == 0:
        raise ValueError("no detections to uplift")
    if np.any(np.diff(frames) <= 0):
        raise ValueError("frames must be strictly ascending")
    if not np.isfinite(ball_px).all():
        raise ValueError(
            "ball_px holds non-finite values. Drop missed detections and their "
            "frames rather than passing NaN; the model reads every row it is "
            "given as a detection"
        )

    positions = np.full((len(frames), 3), np.nan)
    chosen = np.full(len(frames), -1, dtype=int)
    all_windows: list[tuple[int, int]] = []
    spins: list[np.ndarray] = []

    for segment_start, segment_stop in split_on_gaps(frames, max_gap_frames):
        length = segment_stop - segment_start
        if length < 2:
            continue

        if anchors is None:
            local = tile_windows(length, max_window, overlap)
        else:
            local = windows_around(
                [a - segment_start for a in anchors
                 if segment_start <= a < segment_stop],
                length, max_window,
            )

        results = []
        for start, stop in local:
            absolute = slice(segment_start + start, segment_start + stop)
            times = (frames[absolute] - frames[absolute][0]) / float(fps)
            values, spin = engine.predict_window(
                ball_px[absolute], table_px, times, visible=visible
            )
            results.append(values)
            spins.append(spin)

        # Prefer the window in which the sample sits furthest from either edge.
        #
        # This is a heuristic and is labelled as one. The measured driver of
        # accuracy is distance to a contact, which is not known on a first pass,
        # and interiority is the best available stand in: it maximises the
        # context the model has on both sides of the sample. Placing windows on
        # the contacts instead was measured and did not help, so this stays.
        def interiority(sample, window_index, start, stop):
            return -min(sample - start, stop - 1 - sample)

        segment_positions, segment_chosen = _stitch(length, local, results, interiority)
        positions[segment_start:segment_stop] = segment_positions
        chosen[segment_start:segment_stop] = segment_chosen + len(all_windows)
        all_windows.extend((segment_start + a, segment_start + b) for a, b in local)

    return Trajectory(
        frames=frames,
        positions_m=positions,
        fps=float(fps),
        spin=np.array(spins) if spins else np.zeros((0, 3)),
        window_index=chosen,
        windows=all_windows,
    )
