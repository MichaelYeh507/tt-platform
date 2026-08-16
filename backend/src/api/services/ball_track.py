"""Per frame ball positions, for the overlay drawn on the footage.

Spec section 9 asks `/dashboard/matches/[id]` for a "video player with
trajectory overlay, rally timeline, bounce markers". Phase 5 built the timeline
and a separate 3D scene, and neither of the two things that go *on* the video.
This is the read side of closing that, recorded as a scope gap on 2026-08-14.

The material was already in the database and unused: **80,936 detections
carrying `x_px` and `y_px`**, on 1920x1080 footage.

Three things this module is careful about.

**One position per frame, chosen deterministically.** `detections` is keyed by
`job_id`, not by video, and several videos carry more than one succeeded detect
job over overlapping frames: video 01 has **four** jobs each covering frames 1 to
299 from the Phase 2a re-runs, plus one covering 7,852 to 29,999 from Phase 2b,
and video 10 has three small ones and one large. A plain join returns four ball
positions for the same instant. They differ only in the seventh decimal, being
re-runs of the same model on the same pixels, so the overlay would have looked
perfectly fine and been wrong about what it was drawing. `distinct on` with an
explicit ordering picks the newest job's row and says so.

**A frame with no detection returns nothing.** There is no interpolation here and
there must not be one. A ball the detector did not find is a gap in the evidence,
and drawing a plausible position across it would be inventing data on the one
surface where a viewer can least tell the difference, because the ball really is
somewhere and a smooth arc looks right.

**No rate is returned.** The counts travel separately and are never divided.
`n_frames_with_a_point` over `n_frames_requested` is coverage of what the
detector emitted, which is *not* `ball_detection_rate`: that metric asks whether
an emitted position is correct, needs 500 labeled frames, has zero, and is gated.
The two are one careless division apart and the field names keep them apart.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# A window wide enough for a long rally with margin, narrow enough that one
# response stays small. At 50 fps this is two minutes. The frontend fetches in
# aligned chunks and keeps a few, rather than pulling a whole 30,000 frame video.
MAX_SPAN_FRAMES = 6000


@dataclass(frozen=True)
class BallPoint:
    """Where the detector put the ball on one frame, in source pixels."""

    frame_idx: int
    x_px: float
    y_px: float


@dataclass(frozen=True)
class BounceMark:
    """A detected bounce, and where to draw it if that is knowable.

    The bounce itself is found in 3D and lives in table coordinates, `x_m` and
    `y_m` from the near left corner. Those do not place it on the image.

    So the marker is drawn at the **ball's detected pixel on the bounce frame**,
    which is a real observation rather than a projection: at the instant of a
    bounce the ball is at the table, so its image position is the contact's image
    position. When that frame has no detection there is no pixel to draw at, and
    `x_px` is None rather than an estimate. The mark still travels, because a
    bounce the overlay cannot place is different from a bounce that did not
    happen, and the readout can say so.
    """

    frame_idx: int
    x_m: Optional[float]
    y_m: Optional[float]
    side: Optional[str]
    x_px: Optional[float]
    y_px: Optional[float]

    @property
    def is_placeable(self) -> bool:
        return self.x_px is not None and self.y_px is not None


@dataclass
class BallTrack:
    """One window of footage, with what the pipeline has to say about it."""

    video_id: str
    source_ref: str
    fps: Optional[float]
    width: Optional[int]
    height: Optional[int]
    from_frame: int
    to_frame: int
    points: list[BallPoint] = field(default_factory=list)
    bounces: list[BounceMark] = field(default_factory=list)
    # Counts, never divided. See the module note.
    n_frames_requested: int = 0
    n_frames_with_a_point: int = 0
    n_bounces_without_a_pixel: int = 0
    #: How many distinct detect jobs the window drew from, after de-duplication.
    #: More than one means the window straddles two runs, which is a fact about
    #: provenance a reader of the overlay is entitled to.
    n_jobs: int = 0
    #: The newest calibration's 3x3 homography, image pixels to table metres on
    #: the playing surface plane, or None when the video has no calibration.
    #: Added 2026-08-15 for the table plane trace: projecting the 2D track
    #: through it is a geometric transform of measured data, the same matrix
    #: the pipeline itself calibrated, not a new estimate.
    homography: Optional[list[list[float]]] = None


def clamp_span(from_frame: int, to_frame: int) -> tuple[int, int]:
    """Order the pair and refuse a window wider than `MAX_SPAN_FRAMES`.

    Raises `ValueError`, which the route turns into a 422. Truncating silently
    would be worse: the caller would draw an overlay that stops halfway through
    the window it asked for and looks like the ball vanished.
    """
    lo, hi = (from_frame, to_frame) if from_frame <= to_frame else (to_frame, from_frame)
    lo = max(0, lo)
    if hi - lo + 1 > MAX_SPAN_FRAMES:
        raise ValueError(
            f"window of {hi - lo + 1} frames exceeds the {MAX_SPAN_FRAMES} frame "
            "maximum; request it in chunks"
        )
    return lo, hi


# One row per frame. The ordering is the whole point and is not cosmetic:
#
#   d.frame_idx            required first by `distinct on`
#   j.started_at desc      the most recent run of the detector wins
#   j.id desc              a total order, so two jobs that started in the same
#                          microsecond still resolve the same way every time
#
# `nulls last` keeps a job with no `started_at`, which a crashed or hand seeded
# row can be, from outranking a real run.
_POINTS_SQL = """
select distinct on (d.frame_idx)
       d.frame_idx, d.x_px, d.y_px, d.job_id
  from detections d
  join jobs j on j.id = d.job_id
 where j.video_id = %s
   and j.kind = 'detect'
   and d.frame_idx between %s::int and %s::int
   and d.x_px is not null
   and d.y_px is not null
 order by d.frame_idx, j.started_at desc nulls last, j.id desc
"""

_BOUNCES_SQL = """
select b.frame_idx, b.x_m, b.y_m, b.side
  from bounces b
  join rallies r on r.id = b.rally_id
 where r.video_id = %s
   and b.frame_idx between %s::int and %s::int
 order by b.frame_idx
"""

_VIDEO_SQL = "select source_ref, fps, width, height from videos where id = %s"

# The newest calibration for the video, same tiebreak shape as the points
# query: latest job wins, job id as the total order, frame_idx last so two
# calibrations from one job still resolve deterministically.
_HOMOGRAPHY_SQL = """
select c.homography
  from calibrations c
  join jobs j on j.id = c.job_id
 where j.video_id = %s
 order by j.started_at desc nulls last, j.id desc, c.frame_idx desc
 limit 1
"""


def ball_track(
    cur, video_id: str, from_frame: int, to_frame: int
) -> Optional[BallTrack]:
    """The overlay's data for one window, or None when the video is not visible.

    Runs entirely under the caller's RLS, like every other read in this API.
    `detections` is reachable through `owns_video(video_id)` on its policy and
    `bounces` through `owns_rally`, so a caller who cannot see the footage gets
    an empty window rather than someone else's ball.
    """
    cur.execute(_VIDEO_SQL, (video_id,))
    video = cur.fetchone()
    if video is None:
        return None

    lo, hi = clamp_span(from_frame, to_frame)

    cur.execute(_POINTS_SQL, (video_id, lo, hi))
    rows = cur.fetchall()
    points = [BallPoint(int(r[0]), float(r[1]), float(r[2])) for r in rows]
    by_frame = {p.frame_idx: p for p in points}
    jobs = {r[3] for r in rows}

    cur.execute(_BOUNCES_SQL, (video_id, lo, hi))
    bounces = []
    for frame_idx, x_m, y_m, side in cur.fetchall():
        at = by_frame.get(int(frame_idx))
        bounces.append(
            BounceMark(
                frame_idx=int(frame_idx),
                x_m=float(x_m) if x_m is not None else None,
                y_m=float(y_m) if y_m is not None else None,
                side=side,
                x_px=at.x_px if at else None,
                y_px=at.y_px if at else None,
            )
        )

    cur.execute(_HOMOGRAPHY_SQL, (video_id,))
    calibration = cur.fetchone()
    homography = calibration[0] if calibration is not None else None

    return BallTrack(
        video_id=video_id,
        source_ref=video[0],
        homography=homography,
        fps=float(video[1]) if video[1] is not None else None,
        width=video[2],
        height=video[3],
        from_frame=lo,
        to_frame=hi,
        points=points,
        bounces=bounces,
        n_frames_requested=hi - lo + 1,
        n_frames_with_a_point=len(points),
        n_bounces_without_a_pixel=sum(1 for b in bounces if not b.is_placeable),
        n_jobs=len(jobs),
    )
