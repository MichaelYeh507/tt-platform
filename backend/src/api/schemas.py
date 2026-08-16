"""Request and response shapes for the labeling surface.

Two rules from CLAUDE.md shape most of what follows.

Hard rule 1: no number without a denominator. Nothing here returns a rate. The
progress figures the labeler sees are counts against a `claim_gates` threshold,
which is a count and a target rather than an estimate of anything, and the
response says so in its field names: `have` and `need`, never `percent`.

Hard rule 6: the labeling UI does not render model predictions while a set is
open. That is enforced by the API not having anywhere to put them. There is no
field on any response below that could carry a detection, a rally span or a
bounce, so a frontend cannot render one by accident and a future contributor
cannot add one to the labeling view without adding it here first and having to
argue for it.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

# `label_sets.target` check constraint in 0001_init.sql.
LabelTarget = Literal["rally_boundary", "bounce", "stroke_side", "ball_position"]

# Hard rule 10: a boundary is one event, a start or an end, not a rally. A rally
# contributes two. 200 boundaries is therefore about 100 rallies.
BoundaryKind = Literal["start", "end"]

# Response models are validated from the service dataclasses rather than from
# dicts, so `from_attributes` is what lets `model_validate` read them. It also
# reads properties, which is how `Rally.duration_s` reaches the wire.
_FROM_DATACLASS = ConfigDict(from_attributes=True)


class LabelSetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    target: LabelTarget
    protocol_note: str = Field(
        min_length=1,
        description=(
            "What a labeler is deciding, written before labeling starts. Spec "
            "section 8 records it at creation because a protocol written "
            "afterwards is a description of what was done, not a rule that "
            "constrained it."
        ),
    )


class LabelSetOut(BaseModel):
    id: str
    name: str
    target: LabelTarget
    protocol_note: str
    origin: str
    source_ref: Optional[str]
    frozen_at: Optional[datetime]
    created_at: datetime

    @property
    def frozen(self) -> bool:
        return self.frozen_at is not None


class BoundaryPayload(BaseModel):
    """The payload of a `rally_boundary` label."""

    kind: BoundaryKind


class LabelCreate(BaseModel):
    video_id: str
    frame_idx: int = Field(ge=0)
    payload: dict
    ambiguous: bool = Field(
        default=False,
        description=(
            "Logged, never silently resolved. `labels.ambiguous` exists so a "
            "labeler who cannot tell has somewhere to say so instead of "
            "guessing, and so the guess does not later read as ground truth."
        ),
    )
    note: Optional[str] = None

    @field_validator("payload")
    @classmethod
    def _payload_is_not_empty(cls, value: dict) -> dict:
        if not value:
            raise ValueError("payload must say what was labeled")
        return value


class LabelOut(BaseModel):
    id: str
    label_set_id: str
    video_id: str
    frame_idx: Optional[int]
    payload: dict
    ambiguous: bool
    note: Optional[str]
    labeled_at: datetime


class GateProgress(BaseModel):
    """Distance to a `claim_gates` threshold.

    A count and a target. Not a rate, and deliberately not a percentage: spec
    section 9 renders a gated card as "47 of 150 labels needed", which is the
    same shape and says what is missing rather than how far along it feels.
    """

    metric: str
    have: int
    need: int
    rationale: str

    @property
    def met(self) -> bool:
        return self.have >= self.need


class LabelSetProgress(BaseModel):
    label_set_id: str
    target: LabelTarget
    frozen: bool
    total_labels: int
    ambiguous_labels: int
    # Boundaries of a slow motion replay rather than of a rally. A replay is the
    # same point again from a different camera, so it is not a rally and cannot
    # move a rally gate. It is marked anyway so Phase 4 can attribute the
    # segmenter's false positives: the segmenter has no shot change signal and
    # fires inside replays, and replay footage is about equal in volume to rally
    # footage, so this is expected to be the largest single cause.
    replay_labels: int
    # Everything that is not a replay. This is what `gates[].have` counts.
    rally_labels: int
    by_video: dict[str, int]
    # Only the gates this set's target can contribute to. A rally_boundary set
    # says nothing about stroke_side_accuracy, and showing an unrelated gate at
    # zero would read as a project that has not started rather than one that is
    # measuring something else.
    gates: list[GateProgress]


class FreezeOut(BaseModel):
    label_set_id: str
    frozen_at: datetime
    total_labels: int
    message: str


class MediaTicketOut(BaseModel):
    """Permission for a `<video>` element to fetch one video's bytes.

    A `<video>` cannot send an Authorization header, and putting the access
    token in the query string would write an hour-long credential for the whole
    API into logs, history and referrers. This is opaque, single purpose and
    short lived instead. See `services/media_tickets.py`.
    """

    video_id: str
    url: str
    expires_in_s: int


class VideoOut(BaseModel):
    """A source the labeler can open.

    `source_ref` rather than a filename, because a range fetch is its own video
    with its own frame 0. See `fetch.py`.
    """

    id: str
    source_ref: str
    manifest_key: Optional[str]
    fps: Optional[float]
    width: Optional[int]
    height: Optional[int]
    frame_count: Optional[int]
    in_tthq_split: Optional[str]
    # Frames at or above this index are safe to label. See
    # `labeling.development_frames`.
    first_labelable_frame: int
    development_reason: Optional[str]


class MeasuredClaimOut(BaseModel):
    """A number that cleared its gate, with everything needed to check it.

    `kind` is a constant rather than an inferred field so the frontend can
    discriminate the union on one property. The two shapes below are the only
    two hard rule 1 allows, and the frontend's `Claim` type mirrors them exactly
    so that neither side can grow a third.
    """

    model_config = _FROM_DATACLASS

    kind: Literal["measured"] = "measured"
    metric: str
    # Null is pooled. Any other value names a source or a boundary kind.
    stratum: Optional[str]
    # Null for a median. `phase4.py` declines to write one because a median is
    # not a count of successes and writing one invites the reader to divide.
    numerator: Optional[int]
    denominator: int
    eligible_n: Optional[int]
    point_est: float
    ci_low: float
    ci_high: float
    # 'wilson' or 'order_statistic'. The frontend reads this rather than
    # assuming Wilson, or it formats +12.0 frames as 1200 percent.
    ci_method: str
    # 'proportion' or 'frames', read from config where phase4.py writes it.
    unit: str
    frame_set_id: str
    label_set_id: Optional[str]
    run_at: datetime
    config: dict


class GatedClaimOut(BaseModel):
    """A number that is not sayable yet, and how far it is from being sayable.

    Not an error and not an empty response. Three of the five seeded gates have
    no labels behind them at all, so this is the normal state of several
    surfaces and it carries the seeded rationale so a visitor can see why the
    threshold is where it is.
    """

    model_config = _FROM_DATACLASS

    kind: Literal["gated"] = "gated"
    # Always true. Redundant with `kind` and kept because spec section 9 and
    # CLAUDE.md both name the shape `{gated: true, have: n, need: m}`, and a
    # contract that says so should be readable in the payload.
    gated: Literal[True] = True
    metric: str
    stratum: Optional[str] = None
    have: int
    need: int
    rationale: str


class PlayerInMatchOut(BaseModel):
    """A player the match's source title names: identity header material."""

    model_config = _FROM_DATACLASS
    id: str
    full_name: str
    title_side: int
    portrait_thumb_url: Optional[str]


class MatchOut(BaseModel):
    """One broadcast, with what the pipeline produced inside it.

    `played_on` and both player references are null across the corpus and that
    is deliberate. TTHQ publishes video ids rather than fixtures, so a card
    here says what is known and leaves the rest empty instead of furnishing a
    plausible looking scoreboard. Title, event and the players named in the
    title were derived from the source video's own metadata, an owner approved
    provenance; near/far stay null because a title carries no spatial fact.

    `thumbnail_url` is the source video's own thumbnail on its host's CDN,
    computed from `videos.source_url` and never stored or fetched server side.
    The same provenance chain as the title: the broadcast's own card image,
    hotlinked, with nothing committed to this repository.
    """

    model_config = _FROM_DATACLASS

    id: str
    title: str
    event_name: Optional[str]
    played_on: Optional[date]
    created_at: datetime
    video_count: int
    rally_count: int
    bounce_count: int
    trajectory_count: int
    frame_count: Optional[int]
    thumbnail_url: Optional[str]
    players: list[PlayerInMatchOut]


class VideoInMatchOut(BaseModel):
    model_config = _FROM_DATACLASS

    id: str
    source_ref: str
    manifest_key: Optional[str]
    fps: Optional[float]
    frame_count: Optional[int]
    duration_s: Optional[float]
    in_tthq_split: Optional[str]
    rally_count: int
    # A --range cut has its own frame 0. Anything turning a frame index into an
    # instant needs to know this, so it travels with the row.
    is_range_cut: bool


class RallyOut(BaseModel):
    """A produced rally span.

    `duration_s` is the segmented span and is about 0.66 s shorter than a coach
    would describe the same rally, because the labeled start is the racket
    contact and the labeled end is the last contact. The display layer may add
    the measured constants back; this is what was segmented.
    """

    model_config = _FROM_DATACLASS

    id: str
    video_id: str
    source_ref: str
    start_frame: int
    end_frame: int
    shot_count: Optional[int]
    source: str
    fps: Optional[float]
    bounce_count: int
    has_trajectory: bool
    duration_s: Optional[float]


class MatchDetailOut(BaseModel):
    match: MatchOut
    videos: list[VideoInMatchOut]
    rallies: list[RallyOut]


class BinOut(BaseModel):
    model_config = _FROM_DATACLASS
    lo: float
    hi: float
    count: int


class DistributionOut(BaseModel):
    """A shape with the count it was taken over.

    `n` is not optional and there is no variant of this without it. Migration
    0003: "a percentile without the count it was taken over is a number without
    a denominator, and this project does not ship those".
    """

    model_config = _FROM_DATACLASS
    n: int
    bins: list[BinOut]
    p50: Optional[float]
    p95: Optional[float]
    minimum: Optional[float]
    maximum: Optional[float]
    unit: str


class HeatCellOut(BaseModel):
    model_config = _FROM_DATACLASS
    ix: int
    iy: int
    count: int


class HeatmapOut(BaseModel):
    model_config = _FROM_DATACLASS
    grid_x: int
    grid_y: int
    table_length_m: float
    table_width_m: float
    cells: list[HeatCellOut]
    n: int
    # Excluded rather than clamped, and counted rather than dropped silently.
    n_excluded_off_table: int
    n_missing_coordinates: int
    max_cell: int


class StrokeSplitOut(BaseModel):
    model_config = _FROM_DATACLASS
    n: int
    by_side: dict[str, int]


class MatchAnalyticsOut(BaseModel):
    """Distributions, each with its n, and the claims that qualify them.

    `claims` is what makes this surface honest rather than merely populated. A
    rally length histogram drawn from a segmenter with 0.465 recall is not the
    same object as one drawn from human marks, and the heatmap inherits a bounce
    accuracy that has no labels behind it at all. Both travel with the shapes
    they qualify, in the same payload, so a caller cannot render one without the
    other being available.
    """

    match_id: str
    rally_length: DistributionOut
    bounce_placement: HeatmapOut
    # Median inter-frame speed per trajectory. **The one distribution here with
    # no ground truth behind it**, shipped by a recorded decision of 2026-08-14
    # rather than because it passed anything. It is deliberately not named
    # `ball_speed`: the median across an arc is dominated by its slow phases and
    # is not how hard the ball was hit. See `analytics.in_flight_speed_distribution`.
    in_flight_speed: DistributionOut
    stroke_split: StrokeSplitOut
    claims: list["ClaimOut"]
    # Metrics on this payload that nothing validates. Carried in the response so
    # the frontend cannot render the shape without also having the disclosure,
    # the same way `claims` travels with the shapes it qualifies.
    unvalidated: list[str]


class TrajectoryPointOut(BaseModel):
    model_config = _FROM_DATACLASS
    t: float
    x: float
    y: float
    z: float
    frame: Optional[int]


class TrajectoryBounceOut(BaseModel):
    model_config = _FROM_DATACLASS
    frame: int
    # Table frame coordinates, signed about the table centre, the same frame
    # the trajectory points use; the bounce handler writes them that way
    # ("near" is x_m < 0). Null when the contact carried no placement.
    x: Optional[float] = None
    y: Optional[float] = None


class TrajectoryOut(BaseModel):
    model_config = _FROM_DATACLASS
    id: str
    rally_id: str
    source_ref: str
    start_frame: int
    points: list[TrajectoryPointOut]
    # Points beneath the floor. Not clipped away, and counted per path so a
    # viewer can say which arcs are the impossible ones.
    n_below_floor: int
    n_points: int
    # This rally's detected bounce frames, so the viewer can break the drawn
    # line at real contacts rather than stroking through them.
    bounce_frames: list[int]
    # The same contacts with their measured table placements, so the
    # illustrative fit can pin its arcs to where the bounce detector actually
    # put the contact rather than to a midpoint of noisy neighbours. Added
    # 2026-08-15.
    bounces: list[TrajectoryBounceOut]


class TrajectorySetOut(BaseModel):
    """Reconstructed paths and how many of their points cannot be real.

    Measured 2026-08-14: 22.6 percent of all reconstructed points sit below
    z = 0, under the floor, and 215 of 242 paths contain at least one. This is
    not an accuracy figure and needs no ground truth; it is a count of physical
    impossibilities. It travels in the payload because a viewer that showed the
    arcs without it would look like a working 3D feature.
    """

    model_config = _FROM_DATACLASS
    trajectories: list[TrajectoryOut]
    table_length_m: float
    table_width_m: float
    table_height_m: float
    n_points: int
    n_below_floor: int
    n_below_table: int
    n_outside_footprint: int
    n_trajectories_with_sub_floor: int


class JobOut(BaseModel):
    """One job, with everything a duration needs to be comparable.

    `hardware` and `db_region` are not metadata here. `wall_clock_s` includes
    every database round trip the handler made, so a duration without them is
    partly a measurement of geography.
    """

    model_config = _FROM_DATACLASS
    id: str
    video_id: str
    source_ref: str
    kind: str
    status: str
    model_name: Optional[str]
    hardware: Optional[str]
    db_region: Optional[str]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    wall_clock_s: Optional[float]
    compute_s: Optional[float]
    # The four travel together. A percentile without its count is a number
    # without a denominator, and a total without percentiles cannot tell a
    # uniform slowdown from one stall.
    compute_n: Optional[int]
    compute_p50_ms: Optional[float]
    compute_p95_ms: Optional[float]
    compute_max_ms: Optional[float]
    peak_mem_mb: Optional[float]
    # Which quantity `peak_mem_mb` is. A column holding whichever was available
    # is not a measurement.
    peak_mem_source: Optional[str]
    error: Optional[str]


class KindSummaryOut(BaseModel):
    model_config = _FROM_DATACLASS
    kind: str
    n_total: int
    n_succeeded: int
    n_failed: int
    n_running: int
    n_queued: int
    wall_clock_s: Optional[float]
    median_p50_ms: Optional[float]


class JobsViewOut(BaseModel):
    model_config = _FROM_DATACLASS
    jobs: list[JobOut]
    by_kind: list[KindSummaryOut]
    n_total: int
    n_failed: int
    total_wall_clock_s: float
    hardware: list[str]
    regions: list[str]


class PlayerOut(BaseModel):
    """A player the source titles name, with the portrait citation chain.

    The portrait image is hotlinked from its host, and the citing document's
    URL and its own label travel with it so the reader can see what is being
    cited. `portrait_confirmed` is false until the owner has checked the
    face against corpus footage, because a name match alone cannot close
    identity.
    """

    model_config = _FROM_DATACLASS
    id: str
    full_name: str
    handedness: Optional[str]
    match_count: int
    portrait_thumb_url: Optional[str]
    portrait_source_url: Optional[str]
    portrait_source_label: Optional[str]
    portrait_side: Optional[str]
    portrait_confirmed: bool
    ittf_id: Optional[str]


class PlayerDetailOut(BaseModel):
    """One player with the matches whose source titles name them."""

    player: PlayerOut
    matches: list[MatchOut]


class NoIntervalClaimOut(BaseModel):
    """A row too small for an interval to exist, carrying n and no estimate.

    `median.py` returns null bounds below n = 6 rather than filling them with
    the min and the max, because "an interval that always exists is one that
    stops meaning anything at the sizes where it matters most". This is that
    decision surviving to the wire.

    The floor is binomial arithmetic rather than a seeded threshold, so hard
    rule 3 does not apply: no rank bounds a median at 95 percent below n = 6,
    and that was true before Phase 4 ran.
    """

    model_config = _FROM_DATACLASS

    kind: Literal["no_interval"] = "no_interval"
    metric: str
    stratum: Optional[str] = None
    n: int
    unit: str
    ci_method: str
    rationale: str


# The discriminated union, on `kind`.
#
# Three members, and the third does not loosen hard rule 1. The rule is that no
# rate ships without a denominator and an interval, or else ships gated;
# `NoIntervalClaimOut` ships no rate at all, having no point estimate on it.
# Before it existed, a row with null bounds failed response validation and the
# route answered 500, which published nothing but explained nothing either.
ClaimOut = MeasuredClaimOut | GatedClaimOut | NoIntervalClaimOut

class BallPointOut(BaseModel):
    """Where the detector put the ball on one frame, in source pixels."""

    model_config = _FROM_DATACLASS
    frame_idx: int
    x_px: float
    y_px: float


class BounceMarkOut(BaseModel):
    """A bounce, and the pixel to draw it at when one is knowable.

    `x_px` is null when the bounce frame carries no detection. That is not a
    missing field to be filled in later: the bounce was found in 3D and the
    image position comes from an observation of the ball, so with no observation
    there is no position. The mark still travels so the readout can say that a
    bounce here could not be placed.
    """

    model_config = _FROM_DATACLASS
    frame_idx: int
    x_m: Optional[float]
    y_m: Optional[float]
    side: Optional[str]
    x_px: Optional[float]
    y_px: Optional[float]


class BallTrackOut(BaseModel):
    """One window of per frame ball positions, for the overlay on the footage.

    **Nothing here is a rate and nothing here may be divided.**
    `n_frames_with_a_point` over `n_frames_requested` describes how much of the
    window the detector emitted a position for. It is not `ball_detection_rate`,
    which asks whether an emitted position is *correct*, is gated at 500 labeled
    frames and has zero. Anything rendering these two counts has to keep them
    apart, because a reader who divides them will believe they have been shown a
    detection accuracy that nothing in this project has measured.

    `n_jobs` is provenance. More than one means the window straddles two detect
    runs, which happens because several videos carry overlapping jobs; the row
    picked for each frame is the newest job's.
    """

    model_config = _FROM_DATACLASS
    video_id: str
    source_ref: str
    fps: Optional[float]
    width: Optional[int]
    height: Optional[int]
    from_frame: int
    to_frame: int
    points: list[BallPointOut]
    bounces: list[BounceMarkOut]
    n_frames_requested: int
    n_frames_with_a_point: int
    n_bounces_without_a_pixel: int
    n_jobs: int
    # The newest calibration's 3x3 homography, image pixels to table metres on
    # the playing surface plane; null when the video has no calibration. The
    # table plane trace projects the 2D track through it, which is the same
    # matrix the pipeline calibrated rather than a new estimate.
    homography: Optional[list[list[float]]] = None


class PosePersonOut(BaseModel):
    """One person on one frame, as the model emitted them.

    `keypoints` is 17 entries of `[x_px, y_px, heatmap_score]` in COCO order.
    **The heatmap score is not a probability**: it is unbounded, sometimes
    negative, and travels untransformed because squashing it into [0, 1] would
    manufacture a calibrated looking confidence. A renderer choosing which
    joints to draw is making a display decision nothing has measured.
    """

    model_config = _FROM_DATACLASS
    person_idx: int
    score: float
    keypoints: list[list[float]]


class PoseFrameOut(BaseModel):
    model_config = _FROM_DATACLASS
    frame_idx: int
    people: list[PosePersonOut]


class PoseTrackOut(BaseModel):
    """One window of per frame poses, for the skeleton overlay on the footage.

    **Nothing here is a rate and nothing here may be divided.**
    `n_frames_with_a_pose` over `n_frames_requested` is coverage of what the
    model emitted, not correctness of it; `stroke_side_accuracy` is the gated
    metric that will eventually check what poses feed, and it has 0 of its 200
    labels. A frame absent from `frames` stays absent: no interpolation, same
    contract as the ball track.

    `n_jobs` is provenance; more than one means the window straddles pose
    runs, and each frame's people all come from its single newest job.
    """

    model_config = _FROM_DATACLASS
    video_id: str
    source_ref: str
    fps: Optional[float]
    width: Optional[int]
    height: Optional[int]
    from_frame: int
    to_frame: int
    frames: list[PoseFrameOut]
    n_frames_requested: int
    n_frames_with_a_pose: int
    n_people: int
    n_jobs: int


_CLAIM_MODELS = {
    "measured": MeasuredClaimOut,
    "gated": GatedClaimOut,
    "no_interval": NoIntervalClaimOut,
}


def claim_out(claim) -> ClaimOut:
    """Convert a service `Claim` dataclass to its wire model.

    A route returning claims inside a larger payload has to do this explicitly:
    Pydantic will not pick a union member for an arbitrary object, and the
    failure is a 500 at serialisation rather than anything visible earlier. The
    routes that return a bare `list[ClaimOut]` do not need it, which is exactly
    why the omission is easy to make.

    Raises on an unknown kind rather than skipping it. A claim that cannot be
    rendered must not vanish from a page whose purpose is that nothing is
    hidden.
    """
    model = _CLAIM_MODELS.get(claim.kind)
    if model is None:
        raise ValueError(f"no wire model for claim kind {claim.kind!r}")
    return model.model_validate(claim)
