"""Rally segmentation: which frames of a broadcast are a rally in progress.

Step 5 of Phase 2a, and the one the exit condition needs first, because
`trajectories.rally_id` and `bounces.rally_id` both reference `rallies` and no
row downstream can exist until a rally does.

**The problem is not finding the ball. It is that the detector always finds
one.** `BallDetectorEngine.predict_triplet` returns the argmax of a heatmap and
upstream's visibility flag is 1 for every input, unconditionally, so a crowd
shot and a rally produce the same shaped row. Rallies are 10.7 percent of
broadcast footage, measured; the other 89.3 percent is replays, crowd shots,
serve preparation and dead time, and a segmenter that trusts the presence of a
detection would call all of it a rally.

So this module asks three questions about each frame that a detection alone
cannot answer, and every one of them is a physical statement about a ball in
play rather than a fitted score:

  * **Could it be a ball at all?** `calibration.is_plausible_ball` asks whether
    the pixel's ray passes through a box around the table. It is a necessary
    condition and not a sufficient one, since a spectator behind the table lies
    along the same ray, which `docs/PROJECT-STATE.md` records and this module
    does not forget.

  * **Is it moving like one?** A ball in play is never still. The slowest thing
    it does is a lob, and a lob still crosses the frame. A detection that has
    not moved is a logo, a lamp or a ball in a player's hand before the serve,
    which is precisely the footage adjacent to a rally start and therefore the
    footage that decides a boundary.

  * **Is it moving at a possible speed?** Asked twice, at two time scales. A
    jump of more than a ball's maximum speed between consecutive frames is two
    objects rather than one ball, and a track that averages more than a ball's
    maximum speed over a fifth of a second is not an object at all. The second
    is what an argmax wandering over a crowd looks like: measured on the head of
    video 10, the average speed outside the annotated rallies is seven times the
    speed inside them, because the peak jumps between unrelated things.

None of these is decisive alone and the combination is not a score. Each is a
veto, and a frame counts as in play only when it survives all of them.

**What this module deliberately does not do.** It does not read the peak
activation as a probability, it does not weight the four vetoes into an index,
and it does not report a confidence. Those would all be hard rule 2 metrics:
numbers with no ground truth to check them against. What it reports is a span
and the count of frames inside it that carried evidence, which is a denominator
a caller can divide by.

**Thresholds and where each comes from.** Two are physical: the maximum speed of
a table tennis ball and the minimum motion a ball in play shows. Two come from
the annotated corpus rather than from this module's own output, and are the
distribution of rally durations and of detection dropouts inside a rally.
`scripts/detector_off_rally.py` measures the rest on the head clips of videos
01, 03 and 10. **That footage is therefore this segmenter's development set.**
Phase 4 measures against frozen human labels from Phase 3, and if any of those
labels land on frames used here the measurement is optimistic by an unmeasured
amount, which is a thing to hold Phase 3 to rather than to discover later.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional, Sequence

import numpy as np

from src.api.services.calibration import is_plausible_ball

# --- what a ball in play does ------------------------------------------------

# Fastest recorded table tennis smash is about 30 m/s and rally speeds are well
# under it. Used only as a rejection bound, so it is deliberately generous: the
# job is to refuse a jump between two different objects, not to model a smash.
MAX_BALL_SPEED_MS = 30.0

# A ball in play is never stationary. Between contacts it is in free fall, and
# even at the apex of a lob gravity gives it 0.196 m/s after one frame at 50 fps
# and it is travelling horizontally besides. The slowest sustained thing in a
# rally is a high loop crossing the table, about 3 m/s.
#
# Applied to net displacement across the window, so it asks whether the thing
# went anywhere rather than whether it twitched. It rejects a ball resting on
# the table between points and a logo the argmax has parked on. It does not
# reject a ball being bounced on a bat before a serve, which does go somewhere,
# and nothing in this module does.
#
# Set well below the slowest thing a rally contains, because it is a floor
# rather than a model. Measured over the three head clips, the net speed inside
# annotated rallies has a median of 3.7 to 4.7 m/s and a fifth percentile of
# 0.94 to 1.44, so this sits under the whole observed distribution and removes
# only the frames where nothing moved at all. It removes 4.4 to 15.1 points of
# non-rally footage depending on the clip, the least of the four vetoes, and 0.9
# to 1.9 points of rally footage, the least there too.
MIN_BALL_SPEED_MS = 0.5

# Motion is measured over this many frames as well as between neighbours. One
# frame of displacement is a difference of two subpixel estimates and is mostly
# noise; over a fifth of a second a real ball has moved and a logo has not.
#
# **The window is trailing, and it smears a boundary by up to its own length.**
# For up to `MOTION_WINDOW_FRAMES - 1` frames after the ball stops, the window
# still holds the frames where it was moving, so those frames still read as in
# play and a span ends that much late. The same applies in reverse at a start,
# where the window has to fill before it can say anything. A centred window
# would halve each and introduce the mirror error at the other end; it is not
# adopted here, because choosing between them on the offsets measured over the
# three head clips would be fitting a boundary rule to the footage that is also
# the only footage available to check it. The property is recorded, it is
# asserted in `tests/test_handlers_2a.py`, and Phase 4 measures the offset
# against frozen human labels, which is the point at which there is evidence to
# choose on.
MOTION_WINDOW_FRAMES = 10

# --- what a rally does -------------------------------------------------------

# How long the ball may go undetected before the rally is over.
#
# **Not a physical bound. It comes from the detector's dropouts inside annotated
# rally spans**, and it is the one parameter here whose value is a property of
# this detector rather than of the sport. A value shorter than the longest
# dropout splits one rally in two; a value longer than the shortest gap between
# rallies merges two into one.
#
# Measured over all three head clips with `scripts/segment_clip.py`: 57 dropouts
# inside annotated rallies, median 2 to 4 frames by clip, and a maximum of 22.
# None of the 57 splits a rally at 25. **The margin is 3 frames**, which is thin,
# and a longer dropout on new footage costs two boundaries and invents two.
EXIT_GAP_FRAMES = 25

# A rally opens on this much evidence inside this window, rather than on a run
# of consecutive frames. A run is the wrong shape: the detector loses the ball
# for a frame or two mid rally, and requiring contiguity at the start would put
# the boundary at the second or third burst of motion instead of the serve.
ENTER_WINDOW_FRAMES = 10
ENTER_MIN_FRAMES = 6

# The shortest thing that may be called a rally.
#
# A rally contains at least a serve, which is a contact on each side of the
# table with an arc between them, so about a fifth of a second at 50 fps.
#
# The annotated corpus mostly agrees. The shortest annotated span in the holdout
# videos 01, 03 and 10 is 34 frames and the next shortest anywhere is 29, both
# well clear of this. **One span in the whole corpus is shorter than this floor
# and would be discarded by it**: 6 frames in video 101, which is 0.12 seconds
# and cannot contain a serve. It is in a detector training video, so hard rule 5
# already excludes it from evaluation, and the floor is left at a length a rally
# can physically be rather than lowered to admit it.
#
# `rallies` also requires `end_frame > start_frame`, so a floor of at least 2 is
# a schema requirement and not only a judgement.
MIN_SPAN_FRAMES = 10

# The fraction of a span's frames that must carry evidence for it to be a rally.
#
# **A majority, and the value is definitional rather than fitted.** A rally is a
# period during which the ball is in play. A candidate span in which most frames
# carry no evidence is not a rally that the detector partly missed, it is
# scattered evidence that the entry rule accumulated and the exit gap failed to
# break up. Half is where "most of the time" stops being true, and no other
# value was tried against a result.
#
# What it does on the head clips, recorded because a floor should sit in a gap
# rather than inside a distribution. On video 10 the spans it keeps have support
# 0.83, 0.88 and 0.91 and the two it removes have 0.29 and 0.41, so nothing sits
# near the line. **On video 03 something does sit near the line**: a 347 frame
# span at 0.499 is removed by a margin of half a frame. That span covered two
# annotated rallies and the handling between them, so removing it is right, but
# it is right by a whisker and a different clip could go the other way.
#
# It does not fix video 03. Two spans survive there against five annotated
# rallies, still merging rallies with the ball handling around them, because on
# that clip the evidence between points genuinely is there. A support ratio
# cannot separate that and this does not pretend to.
MIN_SUPPORT = 0.5


@dataclass(frozen=True)
class RallySpan:
    """One rally, in frames, with what the decision was made on.

    `frames_in_play` against `frames_total` is the support for the span and is
    reported for the same reason every rate in this project carries a
    denominator: a span held up by 12 frames of evidence out of 200 is a
    different object from one held up by 180, and nothing else in the row would
    say so.
    """

    start_frame: int
    end_frame: int
    frames_total: int
    frames_in_play: int
    frames_detected: int

    def as_row(self, video_id: str, job_id: Optional[str] = None) -> dict:
        """The `rallies` row for this span. `source` is 'model' by definition."""
        return {
            "video_id": video_id,
            "job_id": job_id,
            "start_frame": self.start_frame,
            "end_frame": self.end_frame,
            "shot_count": None,  # counted from bounces and hits, neither built
            "source": "model",
        }

    def as_dict(self) -> dict:
        return asdict(self)


def _as_arrays(frames, values, name: str):
    frames = np.asarray(frames, dtype=np.int64)
    values = np.asarray(values)
    if frames.shape[0] != values.shape[0]:
        raise ValueError(
            f"{len(frames)} frames against {len(values)} {name}"
        )
    if frames.size and np.any(np.diff(frames) <= 0):
        raise ValueError("frames must be strictly increasing")
    return frames, values


def spans_from_flags(
    frames: Sequence[int],
    in_play: Sequence[bool],
    *,
    enter_window: int = ENTER_WINDOW_FRAMES,
    enter_min: int = ENTER_MIN_FRAMES,
    exit_gap: int = EXIT_GAP_FRAMES,
    min_span: int = MIN_SPAN_FRAMES,
    min_support: float = MIN_SUPPORT,
    detected: Optional[Sequence[bool]] = None,
) -> list[RallySpan]:
    """Group per frame evidence into rally spans.

    Args:
        frames: strictly increasing frame indices. Holes are allowed and are
            treated as frames with no evidence, which is what they are: a frame
            the detector produced no row for is not a frame where the ball was
            seen.
        in_play: one flag per frame, the conjunction of the vetoes.
        enter_window, enter_min: a span opens when `enter_min` of the last
            `enter_window` frames are in play, and starts at the first in play
            frame of that window.
        exit_gap: a span closes after this many frames with no evidence, and
            ends at the last in play frame before the gap.
        min_span: spans shorter than this are dropped.
        min_support: spans in which fewer than this fraction of frames carry
            evidence are dropped.
        detected: optional per frame flag for "the detector produced a row",
            reported on the span and not used in the decision.

    Returns spans in frame order.

    **A span is bounded by evidence, not by the gap that ended it.** The end
    frame is the last frame carrying evidence, so a rally is never extended by
    the silence that follows it. The cost is the mirror of that: a rally whose
    last few frames the detector missed ends early by exactly those frames, and
    this is the largest single contributor to boundary offset that the design
    can predict before Phase 4 measures it.
    """
    frames, flags = _as_arrays(frames, in_play, "flags")
    flags = flags.astype(bool)
    if detected is None:
        detected_arr = np.ones(frames.shape, dtype=bool)
    else:
        _, detected_arr = _as_arrays(frames, detected, "detected flags")
        detected_arr = detected_arr.astype(bool)

    if enter_min > enter_window:
        raise ValueError(
            f"enter_min {enter_min} cannot exceed enter_window {enter_window}"
        )
    if min_span < 2:
        raise ValueError(
            "min_span must be at least 2 frames: rallies.end_frame > start_frame"
        )

    spans: list[RallySpan] = []
    open_start: Optional[int] = None
    last_in_play: Optional[int] = None
    closed_at = -1  # end frame of the last span closed, so spans cannot overlap

    hits = frames[flags]  # frame indices carrying evidence, in order
    for position, frame in enumerate(frames):
        # The gap is tested before the flag rather than instead of it. A hole in
        # the frame sequence is a gap and carries no flag to test, so a rule
        # that only looked at frames flagged out of play would step straight
        # over a missing minute and join the rallies on either side of it.
        if open_start is not None and frame - last_in_play - 1 >= exit_gap:
            spans.append(_close(frames, flags, detected_arr, open_start, last_in_play))
            closed_at = last_in_play
            open_start = None
            last_in_play = None

        if open_start is None:
            if not flags[position]:
                continue
            window = hits[(hits > frame - enter_window) & (hits <= frame)
                          & (hits > closed_at)]
            if window.size >= enter_min:
                open_start = int(window[0])
                last_in_play = int(frame)
        elif flags[position]:
            last_in_play = int(frame)

    if open_start is not None:
        spans.append(_close(frames, flags, detected_arr, open_start, last_in_play))

    return [
        span for span in spans
        if span.frames_total >= min_span
        and span.frames_in_play >= min_support * span.frames_total
    ]


def _close(frames, flags, detected, start: int, end: int) -> RallySpan:
    inside = (frames >= start) & (frames <= end)
    return RallySpan(
        start_frame=int(start),
        end_frame=int(end),
        frames_total=int(end - start + 1),
        frames_in_play=int(np.count_nonzero(flags[inside])),
        frames_detected=int(np.count_nonzero(detected[inside])),
    )


def track_speeds_ms(
    frames: Sequence[int],
    image_xy,
    metres_per_pixel: float,
    fps: float = 50.0,
    window: int = MOTION_WINDOW_FRAMES,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Three speeds per frame, in metres per second at the table plane.

    Returns `(step, path, net)`.

      step  from the previous sample to this one. One jump, one frame.
      path  total distance travelled over the trailing window, divided by its
            duration: the average speed of whatever the argmax was following.
      net   straight line distance from the start of the window to its end,
            divided by the same duration.

    All three are the same measurement at different time scales and each answers
    a different question. `step` catches one impossible jump. `path` catches a
    track that is sustainably too fast, which no single object can be, and it is
    what separates a ball from an argmax hopping around a crowd: measured on the
    head of video 10, the path speed outside the annotated rallies has a median
    of 163 px per frame against 22 inside, over the whole clip. `net` against `path` is the
    difference between travelling and thrashing.

    **`metres_per_pixel` is a scale at the table and not a depth model.** A ball
    nearer the camera moves more pixels per metre than this and a ball further
    moves fewer, so a speed here is right at the table and wrong by the depth
    ratio elsewhere. That is why every bound fed from it is a generous veto
    rather than a measurement, and why no speed from this function is reported:
    `docs/PROJECT-STATE.md` records that a speed needs its own measurement
    before it can be a number this project publishes.

    A frame without enough history for a quantity gets NaN for it rather than a
    zero. Silence is not evidence, and `in_play_flags` reads NaN as failing.
    """
    frames, points = _as_arrays(frames, np.asarray(image_xy, dtype=float), "points")
    if points.ndim != 2 or points.shape[1] != 2:
        raise ValueError(f"expected (n, 2) image points, got {points.shape}")

    per_frame = metres_per_pixel * fps
    step = np.full(frames.shape[0], np.nan)
    path = np.full(frames.shape[0], np.nan)
    net = np.full(frames.shape[0], np.nan)
    if frames.size == 0:
        return step, path, net

    gaps = np.diff(frames).astype(float)
    step[1:] = np.linalg.norm(np.diff(points, axis=0), axis=1) / gaps * per_frame

    for position, frame in enumerate(frames):
        inside = (frames > frame - window) & (frames <= frame)
        selected = points[inside]
        if selected.shape[0] < 2:
            continue
        elapsed = float(frames[inside][-1] - frames[inside][0])
        travelled = float(np.sum(np.linalg.norm(np.diff(selected, axis=0), axis=1)))
        path[position] = travelled / elapsed * per_frame
        net[position] = float(np.linalg.norm(selected[-1] - selected[0])) / elapsed \
            * per_frame
    return step, path, net


def in_play_flags(
    frames: Sequence[int],
    image_xy,
    pose,
    metres_per_pixel: float,
    *,
    fps: float = 50.0,
    min_speed_ms: float = MIN_BALL_SPEED_MS,
    max_speed_ms: float = MAX_BALL_SPEED_MS,
    motion_window: int = MOTION_WINDOW_FRAMES,
    margin_m: float = 0.5,
) -> np.ndarray:
    """Per frame evidence that a ball was in play, as the conjunction of vetoes.

    Every frame with a detection starts as a candidate and each veto can only
    remove it. A frame with no detection is not a candidate at all, and the
    caller says so by leaving it out of `frames`.

    The vetoes, and what each refuses:

      geometry     the ray misses the volume around the table
      step         it moved further since the last frame than a ball can
      path         it has been moving faster than a ball can for a whole window
      stillness    it has not gone anywhere over a whole window

    A frame whose motion cannot be computed, because it is the first of a run,
    fails rather than passes.

    **The four are a conjunction and never a weighted score.** A score would be
    a number with no ground truth to check it against, which is what hard rule 2
    forbids, and it would also hide which veto did the work. Measured on the head
    clips, the geometry veto is what removes replay and crowd footage and the
    two speed vetoes are what remove the argmax wandering; on footage where the
    ball is genuinely on the table between points, none of them removes much,
    and that is recorded in `docs/PROJECT-STATE.md` rather than tuned away.
    """
    frames, points = _as_arrays(frames, np.asarray(image_xy, dtype=float), "points")
    if frames.size == 0:
        return np.zeros(0, dtype=bool)

    plausible = np.asarray(is_plausible_ball(pose, points, margin_m=margin_m),
                           dtype=bool)
    step, path, net = track_speeds_ms(frames, points, metres_per_pixel, fps=fps,
                                      window=motion_window)

    within = np.zeros(frames.shape[0], dtype=bool)
    sustained = np.zeros(frames.shape[0], dtype=bool)
    moving = np.zeros(frames.shape[0], dtype=bool)
    finite = np.isfinite(step)
    within[finite] = step[finite] <= max_speed_ms
    finite = np.isfinite(path)
    sustained[finite] = path[finite] <= max_speed_ms
    finite = np.isfinite(net)
    moving[finite] = net[finite] >= min_speed_ms

    return plausible & within & sustained & moving


def metres_per_pixel_at_table(pose) -> float:
    """Scale at the table surface, from the calibration rather than assumed.

    The table's near edge is 2.74 m long and its image length in pixels is what
    the pose says it is, so the ratio is a measurement of this camera at this
    zoom. It is used only to turn the two speed bounds into pixel bounds, and
    both are generous.
    """
    from src.api.services.calibration import TABLE_LENGTH, project

    ends = np.array([[-TABLE_LENGTH / 2, 0.0, 0.0], [TABLE_LENGTH / 2, 0.0, 0.0]])
    pixels = np.asarray(project(pose, ends), dtype=float)
    span_px = float(np.linalg.norm(pixels[1] - pixels[0]))
    if not np.isfinite(span_px) or span_px <= 0:
        raise ValueError("the table's centre line does not project to a length")
    return TABLE_LENGTH / span_px
