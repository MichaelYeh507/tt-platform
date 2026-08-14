"""Phase 4: turning the frozen labels and the produced spans into two rates.

Everything the harness needs that lives in the database, and nothing that
decides anything. The tolerance was seeded on 2026-08-13, the gates were seeded
in `0001_init.sql`, and the examined extents were recorded by the labeler on
2026-08-13. This module reads those, assembles the inputs, and writes rows.

**Why the extents are here in code and not inferred from the labels.** The
convenient inference, taking each source's extent to be its first mark to its
last, is not neutral: it excludes exactly the footage where the segmenter might
have fired unchecked, so it can only help precision. The extents below are what
the labeler reported watching, which for four of the five sources runs past the
last mark to the end of the labelable range. The fifth, `301@1200-1800`, does
end at its last mark, because that is where labeling stopped when the 200th
boundary was reached, and 20,028 frames of it were never examined. That one is
the case the convenient default would have applied everywhere, and it is
recorded rather than hidden.

**What counts as produced.** A `rallies` row with `source = 'model'` contributes
two boundaries, its start and its end. A boundary counts when its own frame lies
inside the examined extent, which is the rule hard rule 10 implies: a boundary is
one event, so it is inside the examined footage or it is not, and a span is not
the unit. Video 10 carries four rallies from Phase 2a on 2026-08-12, all of them
inside the development head that Phase 3 was forbidden to label, and the extent
rule excludes them for the right reason rather than by a date filter that would
have to be maintained.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Iterable, Optional, Sequence

from src.eval import median as median_mod
from src.eval.harness import (
    Boundary,
    Matching,
    RallyRollup,
    Span,
    match_boundaries,
    maximum_matching_size,
    pair_into_spans,
    rally_rollup,
    spans_overlapping,
    tolerance_frames,
    TOLERANCE_S,
)
from src.eval.wilson import DEFAULT_CONFIDENCE, wilson

# The frozen label set Phase 4 measures against.
LABEL_SET_NAME = "rally boundaries"

# Inclusive first and last frame of the footage a human actually watched, per
# source. Recorded in PROJECT-STATE.md, "Precision needs an examined extent",
# from the labeler's own report on 2026-08-13.
EXAMINED_EXTENTS: dict[str, tuple[int, int]] = {
    "01": (7851, 30000),
    "03": (871, 9000),
    "10": (6301, 15000),
    "301": (0, 30000),
    "301@1200-1800": (0, 9971),
}

FRAME_SET_NAME = "Phase 4 rally boundaries, five examined extents"

RECALL_METRIC = "rally_boundary_recall"
PRECISION_METRIC = "rally_boundary_precision"
OFFSET_METRIC = "rally_boundary_median_offset_frames"


def extent_frame_count() -> int:
    """Frames in the five extents, both endpoints included."""
    return sum(last - first + 1 for first, last in EXAMINED_EXTENTS.values())


# ---------------------------------------------------------------------------
# Reading the inputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VideoRow:
    video_id: str
    source_ref: str
    fps: float


@dataclass(frozen=True)
class ProducedSpan:
    source_ref: str
    rally_id: str
    start_frame: int
    end_frame: int
    job_id: Optional[str]


@dataclass(frozen=True)
class Inputs:
    """Everything read from the database, before anything is matched."""

    label_set_id: str
    label_set_frozen_at: object
    videos: dict[str, VideoRow]
    labeled: tuple[Boundary, ...]
    replay_marks: tuple[Boundary, ...]
    produced_spans: tuple[ProducedSpan, ...]
    produced_outside_extent: tuple[ProducedSpan, ...]
    partly_outside_extent: tuple[ProducedSpan, ...]
    ambiguous_labels: int

    @property
    def tolerance_by_source(self) -> dict[str, int]:
        return {
            ref: tolerance_frames(row.fps) for ref, row in self.videos.items()
        }

    @property
    def produced(self) -> tuple[Boundary, ...]:
        out: list[Boundary] = []
        for span in self.produced_spans:
            first, last = EXAMINED_EXTENTS[span.source_ref]
            span_id = f"{span.source_ref}:{span.start_frame}-{span.end_frame}"
            if first <= span.start_frame <= last:
                out.append(
                    Boundary(span.source_ref, span.start_frame, "start", span_id)
                )
            if first <= span.end_frame <= last:
                out.append(
                    Boundary(span.source_ref, span.end_frame, "end", span_id)
                )
        return tuple(out)


def _fetch_label_set(cur) -> tuple[str, object]:
    cur.execute(
        "select id, frozen_at from label_sets "
        "where name = %s and target = 'rally_boundary' and origin = 'internal'",
        (LABEL_SET_NAME,),
    )
    rows = cur.fetchall()
    if len(rows) != 1:
        raise RuntimeError(
            f"expected exactly one internal rally_boundary label set named "
            f"{LABEL_SET_NAME!r}, found {len(rows)}"
        )
    label_set_id, frozen_at = rows[0]
    if frozen_at is None:
        raise RuntimeError(
            f"label set {LABEL_SET_NAME!r} is not frozen. Spec section 8 makes "
            "freezing the precondition for running the harness, and the "
            "eval_runs frame set trigger would refuse the row anyway"
        )
    return label_set_id, frozen_at


def load_inputs(conn) -> Inputs:
    """Read the frozen labels and the produced spans for the five extents."""
    with conn.cursor() as cur:
        label_set_id, frozen_at = _fetch_label_set(cur)

        refs = sorted(EXAMINED_EXTENTS)
        cur.execute(
            "select id::text, source_ref, fps from videos where source_ref = any(%s)",
            (refs,),
        )
        videos = {
            source_ref: VideoRow(video_id, source_ref, float(fps))
            for video_id, source_ref, fps in cur.fetchall()
        }
        missing = set(refs) - set(videos)
        if missing:
            raise RuntimeError(f"no videos row for source(s) {sorted(missing)}")

        cur.execute(
            """
            select v.source_ref,
                   l.frame_idx,
                   l.payload->>'kind',
                   coalesce((l.payload->>'replay')::boolean, false),
                   l.ambiguous
              from labels l
              join videos v on v.id = l.video_id
             where l.label_set_id = %s
             order by v.source_ref, l.frame_idx
            """,
            (label_set_id,),
        )
        labeled: list[Boundary] = []
        replays: list[Boundary] = []
        ambiguous = 0
        for source_ref, frame_idx, kind, is_replay, is_ambiguous in cur.fetchall():
            if source_ref not in EXAMINED_EXTENTS:
                raise RuntimeError(
                    f"label set covers source {source_ref!r}, which has no "
                    "recorded examined extent; precision has no denominator there"
                )
            if frame_idx is None:
                raise RuntimeError(
                    f"a rally boundary label on {source_ref} has no frame_idx"
                )
            if is_ambiguous:
                ambiguous += 1
            boundary = Boundary(source_ref, frame_idx, kind)
            (replays if is_replay else labeled).append(boundary)

        cur.execute(
            """
            select v.source_ref, r.id::text, r.start_frame, r.end_frame,
                   r.job_id::text
              from rallies r
              join videos v on v.id = r.video_id
             where v.source_ref = any(%s) and r.source = 'model'
             order by v.source_ref, r.start_frame
            """,
            (refs,),
        )
        inside: list[ProducedSpan] = []
        outside: list[ProducedSpan] = []
        partly: list[ProducedSpan] = []
        for source_ref, rally_id, start_frame, end_frame, job_id in cur.fetchall():
            span = ProducedSpan(source_ref, rally_id, start_frame, end_frame, job_id)
            first, last = EXAMINED_EXTENTS[source_ref]
            start_in = first <= start_frame <= last
            end_in = first <= end_frame <= last
            if start_in and end_in:
                inside.append(span)
            elif start_in or end_in:
                partly.append(span)
                inside.append(span)
            else:
                outside.append(span)

    _assert_labels_inside_extents(labeled + replays)

    return Inputs(
        label_set_id=label_set_id,
        label_set_frozen_at=frozen_at,
        videos=videos,
        labeled=tuple(labeled),
        replay_marks=tuple(replays),
        produced_spans=tuple(inside),
        produced_outside_extent=tuple(outside),
        partly_outside_extent=tuple(partly),
        ambiguous_labels=ambiguous,
    )


def _assert_labels_inside_extents(boundaries: Iterable[Boundary]) -> None:
    """Every label must lie inside the extent its source is evaluated over.

    A label outside would mean recall was measured over footage the frame set
    does not name, so the row would point at a set that does not contain the
    evidence. There is no sensible repair: widening the extent changes
    precision's denominator after the fact, and dropping the label changes
    recall's.
    """
    for b in boundaries:
        first, last = EXAMINED_EXTENTS[b.source_ref]
        if not first <= b.frame_idx <= last:
            raise RuntimeError(
                f"labeled boundary at {b.source_ref}:{b.frame_idx} lies outside "
                f"the examined extent {first} to {last}"
            )


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OffsetStats:
    """Signed offsets for one stratum, in frames and in milliseconds.

    Milliseconds are carried beside frames because the corpus is not one frame
    rate. 15 frames is 300 ms on the four 50 fps sources and 500 ms on video 03,
    so a per source comparison in frames alone compares two different physical
    quantities. Frames are what spec section 11 asks to report; ms is what makes
    01 and 03 comparable.
    """

    estimate: median_mod.MedianEstimate
    values: tuple[int, ...]
    median_ms: Optional[float]

    @property
    def n(self) -> int:
        return self.estimate.n

    @property
    def low(self) -> int:
        return min(self.values)

    @property
    def high(self) -> int:
        return max(self.values)


@dataclass(frozen=True)
class Stratum:
    """One reported slice: pooled, one source, or one kind."""

    name: Optional[str]           # None is pooled
    matching: Matching
    offsets: Optional[OffsetStats]
    rollup: Optional[RallyRollup] = None
    fps: Optional[float] = None


@dataclass(frozen=True)
class MissProfile:
    """Why the labeled boundaries that matched nothing matched nothing.

    A recall of n over m says how many were found and nothing about the shape of
    what was missed, and those have different meanings. A miss whose nearest
    same kind production sits just past the tolerance is a boundary the
    segmenter found and placed differently. A miss with no production anywhere
    near it is a rally the segmenter did not see. Reporting one number for both
    hides the more useful half.

    **The buckets are read off the seeded tolerance and change no number.**
    Nothing here feeds a rate, a gate or an interval; a bucket edge chosen after
    seeing the data would still be wrong if it decided anything, and none of
    these do.
    """

    contended: int      # a production was within tolerance but went to another label
    just_outside: int   # nearest same kind production within 2x the tolerance
    far: int            # nearest same kind production beyond that
    nothing: int        # no same kind production in that source at all
    nearest_distances: tuple[int, ...]

    @property
    def total(self) -> int:
        return self.contended + self.just_outside + self.far + self.nothing


def miss_profile(matching: Matching, produced: Sequence[Boundary],
                 tolerances: dict[str, int]) -> MissProfile:
    used = {(b.source_ref, b.frame_idx, b.kind) for b in
            (m.produced for m in matching.matches)}

    contended = just_outside = far = nothing = 0
    distances: list[int] = []
    for miss in matching.unmatched_labeled:
        tolerance = tolerances[miss.source_ref]
        candidates = [
            p for p in produced
            if p.source_ref == miss.source_ref and p.kind == miss.kind
        ]
        if not candidates:
            nothing += 1
            continue
        nearest = min(abs(p.frame_idx - miss.frame_idx) for p in candidates)
        distances.append(nearest)

        within = [
            p for p in candidates
            if abs(p.frame_idx - miss.frame_idx) <= tolerance
        ]
        if any((p.source_ref, p.frame_idx, p.kind) in used for p in within):
            contended += 1
        elif nearest <= 2 * tolerance:
            just_outside += 1
        else:
            far += 1

    return MissProfile(
        contended=contended,
        just_outside=just_outside,
        far=far,
        nothing=nothing,
        nearest_distances=tuple(sorted(distances)),
    )


@dataclass(frozen=True)
class FalsePositiveAnatomy:
    """What the false positives are made of, and what a better definition could
    ever recover.

    **The identity this exists for.** Every produced boundary that matched
    nothing is one of exactly two things:

      surplus   = produced - labeled, boundaries with no labeled counterpart to
                  match under any definition, because there are more of them
                  than there are labels
      placement = labeled - matched, labeled boundaries the segmenter produced
                  something for and put outside the tolerance

    and `surplus + placement` is the false positive count, always. That matters
    because the two have different remedies and only one of them is about where
    a boundary is placed. A reader told only that precision is 0.195 cannot see
    that most of it is a count problem rather than a placement problem.

    **`surplus` is signed.** Pooled it is positive, because the segmenter
    produces more boundaries than were labeled. Per source it can be negative,
    and on video 03 it is: 70 produced against 80 labeled, because 03's failure
    is merging rallies rather than inventing them. A negative surplus means the
    ceiling below is not binding for that stratum.

    **The overlap counts answer a different question**: whether a false positive
    is sitting on footage a human marked as something. They use span overlap,
    not the tolerance, so they are deliberately looser than the matching rule and
    are never used to compute a rate.
    """

    surplus: int
    placement: int
    on_labeled_rally: int
    on_labeled_replay: int
    on_neither: int
    spans_on_neither: int
    spans_total: int
    frames_on_neither: int

    @property
    def total(self) -> int:
        return self.on_labeled_rally + self.on_labeled_replay + self.on_neither


@dataclass(frozen=True)
class Coverage:
    """How much of an examined extent each side calls a rally.

    The completeness check on the labeling, and the one number that answers
    "maybe the labeler just missed rallies". `PROJECT-STATE.md` measured rallies
    at 10.7 percent of broadcast footage on 2026-08-11, independently and before
    any of this existed, so the labeled share has somewhere external to land.
    """

    source_ref: str
    extent_frames: int
    labeled_frames: int
    produced_frames: int
    labeled_spans: int
    produced_spans: int

    @property
    def labeled_share(self) -> float:
        return self.labeled_frames / self.extent_frames

    @property
    def produced_share(self) -> float:
        return self.produced_frames / self.extent_frames

    @property
    def span_ratio(self) -> float:
        """Produced spans per labeled span. Below 1 means merging."""
        return self.produced_spans / self.labeled_spans if self.labeled_spans else 0.0


# Measured 2026-08-11 and recorded in PROJECT-STATE.md, long before Phase 4.
# Carried here so the completeness check has an external number to land near
# rather than being compared against itself.
RALLY_SHARE_OF_BROADCAST = 0.107


@dataclass(frozen=True)
class Report:
    inputs: Inputs
    matching: Matching
    spans: tuple[Span, ...]
    strata: tuple[Stratum, ...]
    greedy_size: int
    optimal_size: int
    replay_attributed: int
    unmatched_produced_by_source: dict[str, int]
    misses: MissProfile
    anatomy: FalsePositiveAnatomy
    coverage: tuple[Coverage, ...]
    config: dict = field(default_factory=dict)

    @property
    def pooled(self) -> Stratum:
        return next(s for s in self.strata if s.name is None)

    @property
    def precision_ceiling(self) -> float:
        """Precision if every labeled boundary were matched.

        `n_labeled / n_produced`. Placement work cannot exceed this and no
        change to the boundary definition can either, because it is set by the
        counts alone. Reporting precision without it invites a reader to imagine
        headroom that is not there.
        """
        m = self.matching
        return m.n_labeled / m.n_produced if m.n_produced else 0.0


def _offset_stats(matching: Matching, fps: Optional[float],
                  confidence: float) -> Optional[OffsetStats]:
    values = matching.offsets()
    if not values:
        return None
    estimate = median_mod.median_interval(values, confidence=confidence)
    median_ms = (estimate.point / fps * 1000.0) if fps else None
    return OffsetStats(estimate=estimate, values=values, median_ms=median_ms)


def build_report(inputs: Inputs,
                 confidence: float = DEFAULT_CONFIDENCE) -> Report:
    """Match, then slice the one assignment every way it is reported.

    Every stratum is a view of the same assignment rather than its own run, so
    the per source counts sum to the pooled counts by construction.
    """
    labeled_spans = pair_into_spans(inputs.labeled)
    labeled_with_spans: list[Boundary] = []
    for span in labeled_spans:
        labeled_with_spans.extend(span.boundaries())

    tolerances = inputs.tolerance_by_source
    matching = match_boundaries(labeled_with_spans, inputs.produced, tolerances)

    greedy_size = matching.n_matched
    optimal_size = maximum_matching_size(
        labeled_with_spans, inputs.produced, tolerances
    )

    strata: list[Stratum] = [
        Stratum(
            name=None,
            matching=matching,
            offsets=_offset_stats(matching, None, confidence),
            rollup=rally_rollup(matching, labeled_spans),
        )
    ]
    for source_ref in sorted(EXAMINED_EXTENTS):
        view = matching.restricted_to(source_ref=source_ref)
        fps = inputs.videos[source_ref].fps
        strata.append(
            Stratum(
                name=f"source={source_ref}",
                matching=view,
                offsets=_offset_stats(view, fps, confidence),
                rollup=rally_rollup(
                    view, [s for s in labeled_spans if s.source_ref == source_ref]
                ),
                fps=fps,
            )
        )
    for kind in ("start", "end"):
        view = matching.restricted_to(kind=kind)
        strata.append(
            Stratum(
                name=f"kind={kind}",
                matching=view,
                offsets=_offset_stats(view, None, confidence),
            )
        )
    # Source crossed with kind. This is the cell the 2026-08-13 prediction is
    # about: source 01 cuts cameras on the serve, so its **starts** are
    # suspected late, and a per source median that pools starts with ends
    # cannot show it. The cells are small and every one of them is far below
    # the seeded gate of 100, which is what the gate is for.
    for source_ref in sorted(EXAMINED_EXTENTS):
        for kind in ("start", "end"):
            view = matching.restricted_to(kind=kind, source_ref=source_ref)
            strata.append(
                Stratum(
                    name=f"source={source_ref},kind={kind}",
                    matching=view,
                    offsets=_offset_stats(
                        view, inputs.videos[source_ref].fps, confidence
                    ),
                    fps=inputs.videos[source_ref].fps,
                )
            )

    # Attribution, not a rate. A produced boundary that matched no rally may
    # still be sitting on a labeled replay, which PROJECT-STATE records as
    # expected behaviour from a segmenter with no shot change signal. Replays
    # are not rallies and cannot move a gate, so this count is reported beside
    # precision and never inside it.
    replay_attributed = _replay_attributed(
        inputs.replay_marks, matching.unmatched_produced, tolerances
    )

    unmatched_by_source: dict[str, int] = {}
    for b in matching.unmatched_produced:
        unmatched_by_source[b.source_ref] = unmatched_by_source.get(b.source_ref, 0) + 1

    return Report(
        inputs=inputs,
        matching=matching,
        spans=labeled_spans,
        strata=tuple(strata),
        greedy_size=greedy_size,
        optimal_size=optimal_size,
        replay_attributed=replay_attributed,
        unmatched_produced_by_source=unmatched_by_source,
        misses=miss_profile(matching, inputs.produced, tolerances),
        anatomy=_anatomy(
            matching, inputs.produced_spans, labeled_spans,
            pair_into_spans(inputs.replay_marks),
        ),
        coverage=_coverage(inputs, labeled_spans),
        config=_config(inputs, confidence),
    )


def _anatomy(matching: Matching, produced_spans: Sequence[ProducedSpan],
             labeled_spans: Sequence[Span],
             replay_spans: Sequence[Span]) -> FalsePositiveAnatomy:
    """Split the false positives into what a definition could recover and what
    it could not, and say what footage they sit on."""
    unmatched_by_span: dict[str, int] = {}
    for b in matching.unmatched_produced:
        if b.span_id is not None:
            unmatched_by_span[b.span_id] = unmatched_by_span.get(b.span_id, 0) + 1

    on_rally = on_replay = on_neither = 0
    spans_on_neither = 0
    frames_on_neither = 0
    for produced in produced_spans:
        span = Span(
            produced.source_ref,
            f"{produced.source_ref}:{produced.start_frame}-{produced.end_frame}",
            produced.start_frame,
            produced.end_frame,
        )
        touches_rally = bool(spans_overlapping(span, labeled_spans))
        touches_replay = bool(spans_overlapping(span, replay_spans))
        if not touches_rally and not touches_replay:
            spans_on_neither += 1
            frames_on_neither += span.end_frame - span.start_frame

        n = unmatched_by_span.get(span.span_id, 0)
        if not n:
            continue
        if touches_rally:
            on_rally += n
        elif touches_replay:
            on_replay += n
        else:
            on_neither += n

    return FalsePositiveAnatomy(
        surplus=matching.n_produced - matching.n_labeled,
        placement=matching.n_labeled - matching.n_matched,
        on_labeled_rally=on_rally,
        on_labeled_replay=on_replay,
        on_neither=on_neither,
        spans_on_neither=spans_on_neither,
        spans_total=len(produced_spans),
        frames_on_neither=frames_on_neither,
    )


def _coverage(inputs: Inputs, labeled_spans: Sequence[Span]) -> tuple[Coverage, ...]:
    out: list[Coverage] = []
    for source_ref in sorted(EXAMINED_EXTENTS):
        first, last = EXAMINED_EXTENTS[source_ref]
        labeled = [s for s in labeled_spans if s.source_ref == source_ref]
        produced = [s for s in inputs.produced_spans if s.source_ref == source_ref]
        out.append(
            Coverage(
                source_ref=source_ref,
                extent_frames=last - first + 1,
                labeled_frames=sum(s.end_frame - s.start_frame for s in labeled),
                produced_frames=sum(
                    s.end_frame - s.start_frame for s in produced
                ),
                labeled_spans=len(labeled),
                produced_spans=len(produced),
            )
        )
    return tuple(out)


def _replay_attributed(replay_marks: Sequence[Boundary],
                       unmatched_produced: Sequence[Boundary],
                       tolerances: dict[str, int]) -> int:
    """How many false positives sit on a labeled replay boundary.

    Same tolerance and same kind as the real rule, one to one against the replay
    marks, so a single replay boundary cannot absolve two productions.
    """
    if not replay_marks or not unmatched_produced:
        return 0
    return match_boundaries(replay_marks, unmatched_produced, tolerances).n_matched


def _config(inputs: Inputs, confidence: float) -> dict:
    """The provenance every eval_runs row carries in `config`."""
    return {
        "tolerance_s": TOLERANCE_S,
        "tolerance_frames": inputs.tolerance_by_source,
        "assignment": "one to one, nearest pair first, same kind, within tolerance",
        "tolerance_seeded_on": "2026-08-13",
        "examined_extents": {
            ref: list(extent) for ref, extent in sorted(EXAMINED_EXTENTS.items())
        },
        "extent_frames": extent_frame_count(),
        "label_set": LABEL_SET_NAME,
        "label_set_id": str(inputs.label_set_id),
        "replay_marks_excluded": len(inputs.replay_marks),
        "confidence": confidence,
        "produced_from": "rallies rows with source = 'model', boundary inside the extent",
        "produced_spans_excluded_by_extent": len(inputs.produced_outside_extent),
    }


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def build_frame_set(conn, inputs: Inputs, name: str = FRAME_SET_NAME) -> str:
    """Create and freeze the evaluation frame set over the five extents.

    Members are inserted with `generate_series` server side, one statement per
    source. 78,953 individual inserts through a pooler would be the same rows
    and several minutes of round trips.

    Freezing is what computes the digest, and the digest is the thing that makes
    the set identifiable rather than merely referenced. It is cross checked
    against `src/eval/frame_set.py` by the caller.
    """
    with conn.cursor() as cur:
        cur.execute(
            "select id::text, frozen_at, frame_count from frame_sets where name = %s",
            (name,),
        )
        existing = cur.fetchone()
        if existing:
            raise RuntimeError(
                f"frame set {name!r} already exists with {existing[2]} frames, "
                f"frozen_at {existing[1]}. A second evaluation set under a new "
                "name would leave two sets claiming to be the Phase 4 footage; "
                "decide which is right rather than adding one"
            )

        recipe = {
            "examined_extents": {
                ref: {"first_frame": first, "last_frame": last}
                for ref, (first, last) in sorted(EXAMINED_EXTENTS.items())
            },
            "endpoints": "inclusive",
            "source": (
                "the footage the labeler reported watching, PROJECT-STATE.md "
                "'Precision needs an examined extent', recorded 2026-08-13"
            ),
            "note": (
                "301@1200-1800 stops at the 200th boundary because labeling "
                "stopped there; ending an extent at the last mark helps "
                "precision and is recorded rather than hidden"
            ),
        }
        cur.execute(
            "insert into frame_sets (name, purpose, ground_truth, recipe) "
            "values (%s, 'evaluation', %s, %s) returning id::text",
            (
                name,
                (
                    f"label set {LABEL_SET_NAME!r}, frozen "
                    f"{inputs.label_set_frozen_at}: 200 rally boundaries marked by "
                    "hand under the protocol recorded on the set. Replay marks are "
                    "excluded, because a replay is not a rally"
                ),
                json.dumps(recipe),
            ),
        )
        frame_set_id = cur.fetchone()[0]

        for source_ref, (first, last) in sorted(EXAMINED_EXTENTS.items()):
            # The casts are load bearing. psycopg sends a small Python int as
            # int2, and generate_series has no smallint overload, so Postgres
            # cannot choose between the int, bigint and numeric candidates and
            # raises AmbiguousFunction. Every frame number in this project fits
            # in a smallint, so this fails on every input rather than on an
            # unlucky one.
            cur.execute(
                "insert into frame_set_members (frame_set_id, video_id, frame_idx) "
                "select %s, %s, g from generate_series(%s::int, %s::int) as g",
                (frame_set_id, inputs.videos[source_ref].video_id, first, last),
            )

        cur.execute("select freeze_frame_set(%s)", (frame_set_id,))
    return frame_set_id


def _rate_rows(report: Report) -> list[dict]:
    """One row per metric per stratum, each with its own denominator."""
    rows: list[dict] = []
    for stratum in report.strata:
        m = stratum.matching
        base = dict(report.config)
        base["stratum_kind"] = (
            "pooled" if stratum.name is None else stratum.name.split("=", 1)[0]
        )
        if stratum.fps is not None:
            base["fps"] = stratum.fps

        if m.n_labeled:
            interval = wilson(m.n_matched, m.n_labeled)
            rows.append(
                {
                    "metric": RECALL_METRIC,
                    "stratum": stratum.name,
                    "numerator": m.n_matched,
                    "denominator": m.n_labeled,
                    "point_est": interval.point,
                    "ci_low": interval.low,
                    "ci_high": interval.high,
                    "ci_method": interval.method,
                    "config": dict(base, unit="proportion"),
                }
            )
        if m.n_produced:
            interval = wilson(m.n_matched, m.n_produced)
            rows.append(
                {
                    "metric": PRECISION_METRIC,
                    "stratum": stratum.name,
                    "numerator": m.n_matched,
                    "denominator": m.n_produced,
                    "point_est": interval.point,
                    "ci_low": interval.low,
                    "ci_high": interval.high,
                    "ci_method": interval.method,
                    # eligible_n is left null and this says why. Precision's
                    # denominator is chosen by the model, which is the hazard
                    # eligible_n exists for, but there is no fixed count of
                    # candidate boundaries to put there: a segmenter producing
                    # fewer spans shrinks its own denominator and nothing in
                    # boundary units bounds it. What is fixed is the footage,
                    # and that is pinned by frame_set_id, which is frozen and
                    # digested rather than merely recorded. Writing the frame
                    # count into eligible_n would compare boundaries against
                    # frames through the denominator_within_eligible check and
                    # read as though the two were the same unit.
                    "config": dict(
                        base,
                        unit="proportion",
                        denominator_is_model_chosen=True,
                        eligible_set="the frames named by frame_set_id",
                    ),
                }
            )
        if stratum.offsets is not None:
            estimate = stratum.offsets.estimate
            rows.append(
                {
                    "metric": OFFSET_METRIC,
                    "stratum": stratum.name,
                    # No numerator. A median is not a count of successes, and
                    # writing one here would invite the reader to divide.
                    "numerator": None,
                    "denominator": estimate.n,
                    "point_est": estimate.point,
                    "ci_low": estimate.low,
                    "ci_high": estimate.high,
                    "ci_method": estimate.method,
                    "config": dict(
                        base,
                        unit="frames",
                        min_frames=stratum.offsets.low,
                        max_frames=stratum.offsets.high,
                        median_ms=stratum.offsets.median_ms,
                        censored_at_tolerance=True,
                    ),
                }
            )
    return rows


def write_eval_runs(conn, report: Report, frame_set_id: str) -> int:
    """Write every row, in one transaction, or write none.

    A partial set of rows is worse than none: a reader finding recall without
    precision cannot tell an unfinished run from a metric that was left out.
    """
    rows = _rate_rows(report)
    with conn.transaction():
        with conn.cursor() as cur:
            for row in rows:
                cur.execute(
                    """
                    insert into eval_runs
                      (label_set_id, frame_set_id, metric, stratum, numerator,
                       denominator, eligible_n, point_est, ci_low, ci_high,
                       ci_method, config)
                    values (%s, %s, %s, %s, %s, %s, null, %s, %s, %s, %s, %s)
                    """,
                    (
                        report.inputs.label_set_id,
                        frame_set_id,
                        row["metric"],
                        row["stratum"],
                        row["numerator"],
                        row["denominator"],
                        row["point_est"],
                        row["ci_low"],
                        row["ci_high"],
                        row["ci_method"],
                        json.dumps(row["config"]),
                    ),
                )
    return len(rows)
