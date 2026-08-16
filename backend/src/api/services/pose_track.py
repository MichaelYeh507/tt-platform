"""Per frame player poses, for the skeleton overlay drawn on the footage.

The read side of the `pose` job kind added with migration 0006. Same posture
as `ball_track.py`, which this mirrors deliberately: the skeleton on the video
is the same act as the ball marker, a model's output drawn as a model's
output, bounded by what jobs have run and never interpolated.

Three things this module is careful about, two shared and one new.

**A frame with no pose returns nothing.** No interpolation, same reason as the
ball: a skeleton the model did not emit is a gap in the evidence, and a
plausible in-between skeleton on real footage is invented data where a viewer
can least tell.

**No rate is returned.** `n_frames_with_a_pose` over `n_frames_requested` is
coverage of what the model emitted, not accuracy of it; `stroke_side_accuracy`
is the gated metric that will eventually check what is derived from poses and
it has 0 of its 200 labels. The counts travel undivided.

**The winner is a job per frame, not a row per person.** This is the part that
differs from the ball query. `poses` carries several rows per frame, one per
person, and a naive `distinct on (frame_idx, person_idx)` would mix people
from different runs: if the newest job found one person where an older job
found two, the older job's second person would survive alongside the newer
job's first, drawing a composite frame no run ever produced. So the newest
job is chosen per frame first, and only that job's people are returned.

Also worth restating from the engine: `keypoints` entries are
`[x_px, y_px, heatmap_score]` in COCO order, and the heatmap score is **not a
probability**. It is stored and returned untransformed, and no threshold is
applied here; which joints to draw at which score is a rendering decision
that has not been measured, so the service declines to make it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.api.services.ball_track import clamp_span

# COCO 17 skeleton edges, by keypoint index, for any renderer that wants the
# conventional bone set. Data, not policy: the frontend owns how to draw.
SKELETON_EDGES: tuple[tuple[int, int], ...] = (
    (5, 7), (7, 9),        # left arm
    (6, 8), (8, 10),       # right arm
    (5, 6),                # shoulders
    (5, 11), (6, 12),      # torso sides
    (11, 12),              # hips
    (11, 13), (13, 15),    # left leg
    (12, 14), (14, 16),    # right leg
    (0, 5), (0, 6),        # nose to shoulders
)


@dataclass(frozen=True)
class PosePerson:
    """One person on one frame, as the model emitted them."""

    person_idx: int
    score: float
    # 17 [x_px, y_px, heatmap_score] in COCO order. Heatmap scores are not
    # probabilities; see the module note.
    keypoints: list[list[float]]


@dataclass(frozen=True)
class PoseFrame:
    frame_idx: int
    people: list[PosePerson]


@dataclass
class PoseTrack:
    """One window of footage, with the poses the pipeline has for it."""

    video_id: str
    source_ref: str
    fps: Optional[float]
    width: Optional[int]
    height: Optional[int]
    from_frame: int
    to_frame: int
    frames: list[PoseFrame] = field(default_factory=list)
    # Counts, never divided. See the module note.
    n_frames_requested: int = 0
    n_frames_with_a_pose: int = 0
    n_people: int = 0
    #: Distinct pose jobs the window drew from after de-duplication; provenance.
    n_jobs: int = 0


# The winning job per frame first, then every person from that job and no
# other. Ordering as in ball_track: newest started_at wins, id breaks ties
# totally, nulls last so a hand seeded row cannot outrank a real run.
_POSES_SQL = """
with winner as (
  select distinct on (p.frame_idx) p.frame_idx, p.job_id
    from poses p
    join jobs j on j.id = p.job_id
   where j.video_id = %s
     and j.kind = 'pose'
     and p.frame_idx between %s::int and %s::int
   order by p.frame_idx, j.started_at desc nulls last, j.id desc
)
select p.frame_idx, p.person_idx, p.score, p.keypoints, p.job_id
  from poses p
  join winner w on w.frame_idx = p.frame_idx and w.job_id = p.job_id
 order by p.frame_idx, p.person_idx
"""

_VIDEO_SQL = "select source_ref, fps, width, height from videos where id = %s"


def pose_track(
    cur, video_id: str, from_frame: int, to_frame: int
) -> Optional[PoseTrack]:
    """The skeleton overlay's data for one window, or None when the video is
    not visible. Runs entirely under the caller's RLS: `poses` is reachable
    through `owns_job(job_id)`, so a caller who cannot see the footage gets an
    empty window rather than someone else's players."""
    cur.execute(_VIDEO_SQL, (video_id,))
    video = cur.fetchone()
    if video is None:
        return None

    lo, hi = clamp_span(from_frame, to_frame)

    cur.execute(_POSES_SQL, (video_id, lo, hi))
    frames: list[PoseFrame] = []
    jobs = set()
    n_people = 0
    for row in cur.fetchall():
        frame_idx = int(row[0])
        person = PosePerson(
            person_idx=int(row[1]),
            score=float(row[2]),
            keypoints=[[float(v) for v in joint] for joint in row[3]],
        )
        jobs.add(row[4])
        n_people += 1
        if frames and frames[-1].frame_idx == frame_idx:
            frames[-1].people.append(person)
        else:
            frames.append(PoseFrame(frame_idx=frame_idx, people=[person]))

    return PoseTrack(
        video_id=video_id,
        source_ref=video[0],
        fps=float(video[1]) if video[1] is not None else None,
        width=video[2],
        height=video[3],
        from_frame=lo,
        to_frame=hi,
        frames=frames,
        n_frames_requested=hi - lo + 1,
        n_frames_with_a_pose=len(frames),
        n_people=n_people,
        n_jobs=len(jobs),
    )
