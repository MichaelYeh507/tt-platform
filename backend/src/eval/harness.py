"""Matching produced rally boundaries against labeled ones.

This is the arithmetic behind `rally_boundary_recall` and
`rally_boundary_precision`. It holds no database access and no thresholds of its
own: the tolerance arrives as an argument, because it was seeded on 2026-08-13
while `eval_runs` was empty and this file did not exist, and a module that could
choose its own tolerance would be the dial hard rule 3 exists to prevent.

**The rule, as seeded.** A produced boundary matches a labeled boundary when all
three hold:

1. they are the **same kind**, a start against a start and an end against an end
2. they are within **0.6 s**, which is 30 frames at 50 fps and 18 at 30
3. the assignment is **one to one**, nearest pair first, each boundary used once

Clause 3 is written here as literally as it reads: candidate pairs are sorted by
distance and consumed greedily. That is not the same thing as a maximum
cardinality matching, and greedy can in principle leave a pair unmatched that an
optimal assignment would have taken. The seeded rule is the rule, so greedy is
what produces the published number, and `maximum_matching_size` exists beside it
so the run can say whether the two agree on this data rather than assuming they
do.

**Nothing here crosses a source.** A boundary in video 01 cannot match one in
video 03 whatever the frame numbers say, so matching runs per source and the
results are summed. This is not an optimisation; a shared frame axis across
sources would be a bug that the counts alone would never show.

**Offsets are signed, produced minus labeled**, so a positive offset means the
segmenter was late. They exist only for matched pairs, which makes their
distribution censored at the tolerance by construction: no offset beyond 30
frames can appear, because a pair that far apart is not a match. A median offset
from this data describes the boundaries that matched and says nothing about the
ones that did not.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Optional, Sequence

# The seeded tolerance, in seconds. Stated in seconds because the corpus is not
# one frame rate: ten of the eleven registered sources are 50 fps and video 03
# is 30, so a flat frame count would be a 1.67x looser physical tolerance on 03,
# chosen by nobody. Offsets are still reported in frames, which is the unit spec
# section 11 asks for; only the tolerance converts.
TOLERANCE_S = 0.6

KINDS = ("start", "end")


class ProtocolError(ValueError):
    """The label set does not have the shape the protocol says it has."""


def tolerance_frames(fps: float, tolerance_s: float = TOLERANCE_S) -> int:
    """The seeded tolerance in whole frames at `fps`.

    Rounded to an integer rather than compared in seconds, because frame indices
    are integers and a float comparison at the boundary decides matches by the
    last bit of a division. 0.6 s is exactly 30 frames at 50 fps and exactly 18
    at 30, the only two rates in the corpus, so the rounding is not doing any
    work today; it is here so that a 59.94 fps source arrives with a defined
    answer instead of an inequality that depends on rounding mode.

    The comparison against this value is inclusive: a produced boundary exactly
    30 frames from a labeled one at 50 fps matches. That is the reading of
    "within 0.6 s" that admits the endpoint, and it is fixed here rather than
    left to each call site.
    """
    if fps <= 0:
        raise ValueError(f"fps must be positive, got {fps}")
    return int(round(tolerance_s * fps))


@dataclass(frozen=True)
class Boundary:
    """One event: a start or an end, in one source, at one frame.

    `span_id` says which produced or labeled span this boundary came from. It is
    what makes the per rally rollup possible, and hard rule 10 requires that
    rollup: a start and its end share failure modes, so 200 boundaries are not
    200 independent draws and a pooled interval alone overstates the evidence.
    """

    source_ref: str
    frame_idx: int
    kind: str
    span_id: Optional[str] = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {self.kind!r}")
        if self.frame_idx < 0:
            raise ValueError(f"frame_idx must not be negative, got {self.frame_idx}")


@dataclass(frozen=True)
class Match:
    """A labeled boundary and the produced boundary assigned to it."""

    labeled: Boundary
    produced: Boundary

    @property
    def offset_frames(self) -> int:
        """Produced minus labeled. Positive means the segmenter was late."""
        return self.produced.frame_idx - self.labeled.frame_idx


@dataclass(frozen=True)
class Matching:
    """The whole assignment, with both unmatched populations kept.

    Both denominators live here rather than being recomputed by a caller.
    Recall's denominator is every labeled boundary and precision's is every
    produced one, and each includes the boundaries that matched nothing, which
    is the half a bare list of matches cannot supply.
    """

    matches: tuple[Match, ...]
    unmatched_labeled: tuple[Boundary, ...]
    unmatched_produced: tuple[Boundary, ...]

    @property
    def n_labeled(self) -> int:
        return len(self.matches) + len(self.unmatched_labeled)

    @property
    def n_produced(self) -> int:
        return len(self.matches) + len(self.unmatched_produced)

    @property
    def n_matched(self) -> int:
        return len(self.matches)

    def offsets(self) -> tuple[int, ...]:
        return tuple(m.offset_frames for m in self.matches)

    def restricted_to(self, kind: Optional[str] = None,
                      source_ref: Optional[str] = None) -> "Matching":
        """The same assignment, viewed through one kind or one source.

        A view, never a re-run. Re-matching a subset could pair boundaries that
        the full assignment gave to someone else, and two stratum counts that do
        not sum to the pooled count are worse than no strata at all.
        """
        def keep(b: Boundary) -> bool:
            return ((kind is None or b.kind == kind)
                    and (source_ref is None or b.source_ref == source_ref))

        return Matching(
            matches=tuple(m for m in self.matches if keep(m.labeled)),
            unmatched_labeled=tuple(b for b in self.unmatched_labeled if keep(b)),
            unmatched_produced=tuple(b for b in self.unmatched_produced if keep(b)),
        )


def _candidate_pairs(
    labeled: Sequence[Boundary],
    produced: Sequence[Boundary],
    tolerance: int,
) -> list[tuple[int, int, int]]:
    """(distance, labeled index, produced index) for every pair inside tolerance.

    Same kind only. **Not** same source: `match_boundaries` partitions by source
    before calling this, and that partition is the whole mechanism keeping one
    source's frame axis away from another's. A second source check here read
    like the guard and could never fire, which a mutation check showed by
    deleting it and watching every test still pass. A dead guard is worse than
    no guard, because a reader stops looking for the live one.
    """
    pairs: list[tuple[int, int, int]] = []
    for i, lab in enumerate(labeled):
        for j, prod in enumerate(produced):
            if lab.kind != prod.kind:
                continue
            distance = abs(prod.frame_idx - lab.frame_idx)
            if distance <= tolerance:
                pairs.append((distance, i, j))
    return pairs


def _sort_key(pair: tuple[int, int, int],
              labeled: Sequence[Boundary],
              produced: Sequence[Boundary]) -> tuple:
    """Nearest first, with every tie broken by something that cannot move.

    Two candidate pairs at the same distance have to be ordered by something, and
    input order is not it: a query without an ORDER BY would then decide a
    published number. Frame index, then kind, then source, all of which are
    properties of the boundaries themselves.
    """
    distance, i, j = pair
    lab, prod = labeled[i], produced[j]
    return (
        distance,
        lab.source_ref,
        lab.kind,
        lab.frame_idx,
        prod.frame_idx,
    )


def match_boundaries(
    labeled: Iterable[Boundary],
    produced: Iterable[Boundary],
    tolerance_by_source: Mapping[str, int],
) -> Matching:
    """Assign produced boundaries to labeled ones under the seeded rule.

    `tolerance_by_source` is a whole frame count per source, because the corpus
    is not one frame rate. A source appearing in either input and not in this
    mapping raises: defaulting would silently apply 50 fps arithmetic to 30 fps
    footage, which is exactly the error stating the tolerance in seconds was
    meant to prevent.
    """
    labeled = list(labeled)
    produced = list(produced)

    missing = {b.source_ref for b in labeled} | {b.source_ref for b in produced}
    missing -= set(tolerance_by_source)
    if missing:
        raise ValueError(
            f"no tolerance given for source(s) {sorted(missing)}; a tolerance in "
            "frames depends on the frame rate and must not be defaulted"
        )

    pairs = []
    for source, tolerance in tolerance_by_source.items():
        in_source_l = [i for i, b in enumerate(labeled) if b.source_ref == source]
        in_source_p = [j for j, b in enumerate(produced) if b.source_ref == source]
        for distance, i, j in _candidate_pairs(
            [labeled[i] for i in in_source_l],
            [produced[j] for j in in_source_p],
            tolerance,
        ):
            pairs.append((distance, in_source_l[i], in_source_p[j]))

    pairs.sort(key=lambda p: _sort_key(p, labeled, produced))

    used_labeled: set[int] = set()
    used_produced: set[int] = set()
    matches: list[Match] = []
    for _distance, i, j in pairs:
        if i in used_labeled or j in used_produced:
            continue
        used_labeled.add(i)
        used_produced.add(j)
        matches.append(Match(labeled=labeled[i], produced=produced[j]))

    return Matching(
        matches=tuple(matches),
        unmatched_labeled=tuple(
            b for i, b in enumerate(labeled) if i not in used_labeled
        ),
        unmatched_produced=tuple(
            b for j, b in enumerate(produced) if j not in used_produced
        ),
    )


def maximum_matching_size(
    labeled: Iterable[Boundary],
    produced: Iterable[Boundary],
    tolerance_by_source: Mapping[str, int],
) -> int:
    """How many pairs an optimal assignment would make under the same tolerance.

    Not the published rule and never used to produce a number. It exists so a run
    can report whether the seeded greedy rule cost anything: greedy nearest first
    maximises nothing in general, and if it matched fewer pairs than this, recall
    and precision are both understated by a rule that was fixed in advance. That
    is a fact worth reporting either way, and it cannot be reported without
    computing the alternative.

    Plain augmenting path search. The graph is a few hundred nodes.
    """
    labeled = list(labeled)
    produced = list(produced)

    adjacency: dict[int, list[int]] = {i: [] for i in range(len(labeled))}
    for source, tolerance in tolerance_by_source.items():
        for i, lab in enumerate(labeled):
            if lab.source_ref != source:
                continue
            for j, prod in enumerate(produced):
                if prod.source_ref != source or prod.kind != lab.kind:
                    continue
                if abs(prod.frame_idx - lab.frame_idx) <= tolerance:
                    adjacency[i].append(j)

    assigned_to: dict[int, int] = {}

    def augment(i: int, seen: set[int]) -> bool:
        for j in adjacency[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in assigned_to or augment(assigned_to[j], seen):
                assigned_to[j] = i
                return True
        return False

    size = 0
    for i in range(len(labeled)):
        if augment(i, set()):
            size += 1
    return size


# ---------------------------------------------------------------------------
# Spans, and the per rally view hard rule 10 requires
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Span:
    """A start and its end, from one source."""

    source_ref: str
    span_id: str
    start_frame: int
    end_frame: int

    def boundaries(self) -> tuple[Boundary, Boundary]:
        return (
            Boundary(self.source_ref, self.start_frame, "start", self.span_id),
            Boundary(self.source_ref, self.end_frame, "end", self.span_id),
        )


def pair_into_spans(boundaries: Sequence[Boundary]) -> tuple[Span, ...]:
    """Pair marks into spans by frame order within each source.

    The labeling tool records one mark per event and does not record which end
    belongs to which start, so the pairing is recovered here: sorted by frame,
    the marks in one source must alternate start, end, start, end. Anything else
    raises rather than being repaired, because every plausible repair silently
    invents a rally boundary or deletes one.

    `PROJECT-STATE.md` records the frozen set as 100 rally spans and 20 replay
    spans, every one paired, checked per source, so this should never raise on
    that set. It is here because "should never" is a claim about the past and
    this function is what turns it into one about the input in hand.
    """
    by_source: dict[str, list[Boundary]] = {}
    for b in boundaries:
        by_source.setdefault(b.source_ref, []).append(b)

    spans: list[Span] = []
    for source, marks in sorted(by_source.items()):
        ordered = sorted(marks, key=lambda b: (b.frame_idx, b.kind))
        if len(ordered) % 2 != 0:
            raise ProtocolError(
                f"source {source} has {len(ordered)} boundaries, an odd number, "
                "so at least one span is unclosed"
            )
        for index in range(0, len(ordered), 2):
            opening, closing = ordered[index], ordered[index + 1]
            if opening.kind != "start" or closing.kind != "end":
                raise ProtocolError(
                    f"source {source} does not alternate start and end at frames "
                    f"{opening.frame_idx} ({opening.kind}) and "
                    f"{closing.frame_idx} ({closing.kind}); the pairing cannot be "
                    "recovered from frame order"
                )
            if closing.frame_idx <= opening.frame_idx:
                raise ProtocolError(
                    f"source {source} has a span ending at {closing.frame_idx} "
                    f"that does not start before it, at {opening.frame_idx}"
                )
            spans.append(
                Span(
                    source_ref=source,
                    span_id=f"{source}:{opening.frame_idx}-{closing.frame_idx}",
                    start_frame=opening.frame_idx,
                    end_frame=closing.frame_idx,
                )
            )
    return tuple(spans)


@dataclass(frozen=True)
class RallyRollup:
    """How many labeled rallies had both boundaries found, one, or neither.

    This is the reporting unit hard rule 10 asks for beside the pooled rate. It
    is deliberately three counts and no rate: "rallies with both boundaries
    matched over rallies" is a legitimate proportion, but it is not one of the
    two seeded gates and inventing a third headline number here would be
    inventing a metric. The counts are the finding; a caller that wants a rate
    from them has to say which rate it is asking for.
    """

    both: int
    one: int
    neither: int
    total: int = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "total", self.both + self.one + self.neither)


def rally_rollup(matching: Matching, spans: Sequence[Span]) -> RallyRollup:
    """Per rally view of a matching over labeled boundaries.

    Every span in `spans` is counted, including one whose boundaries matched
    nothing at all, which is the case a rollup built from the match list alone
    would drop.
    """
    matched_ids: dict[str, int] = {}
    for m in matching.matches:
        if m.labeled.span_id is not None:
            matched_ids[m.labeled.span_id] = matched_ids.get(m.labeled.span_id, 0) + 1

    both = one = neither = 0
    for span in spans:
        found = matched_ids.get(span.span_id, 0)
        if found >= 2:
            both += 1
        elif found == 1:
            one += 1
        else:
            neither += 1
    return RallyRollup(both=both, one=one, neither=neither)


def spans_overlapping(span: Span, others: Iterable[Span]) -> tuple[Span, ...]:
    """Spans from `others` sharing at least one frame with `span`."""
    return tuple(
        o for o in others
        if o.source_ref == span.source_ref
        and o.start_frame <= span.end_frame
        and span.start_frame <= o.end_frame
    )
