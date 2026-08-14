"""The matching rule behind both rally boundary gates.

Every case here is a constructed sequence with the answer written into the
fixture, the way the rally segmentation tests are. Nothing in this module needs
a database, torch or a frame of video.

The tolerance is passed in everywhere rather than imported from a default. A
test that let the module choose its own tolerance would pass under a changed one
and is the exact drift hard rule 3 forbids.
"""

from __future__ import annotations

import random

import pytest

from src.eval.harness import (
    Boundary,
    ProtocolError,
    Span,
    match_boundaries,
    maximum_matching_size,
    pair_into_spans,
    rally_rollup,
    spans_overlapping,
    tolerance_frames,
)

TOL_50 = {"01": 30}
TOL_30 = {"03": 18}


def b(frame: int, kind: str = "start", source: str = "01", span_id=None) -> Boundary:
    return Boundary(source_ref=source, frame_idx=frame, kind=kind, span_id=span_id)


# ---------------------------------------------------------------------------
# The tolerance conversion
# ---------------------------------------------------------------------------


def test_the_seeded_tolerance_is_thirty_frames_at_fifty_fps():
    assert tolerance_frames(50) == 30


def test_the_seeded_tolerance_is_eighteen_frames_at_thirty_fps():
    """Video 03 is the one 30 fps source in the corpus.

    A flat 30 frames would be 1.0 s there against 0.6 s everywhere else, a 1.67x
    looser physical tolerance on one source chosen by nobody.
    """
    assert tolerance_frames(30) == 18


def test_a_broadcast_frame_rate_rounds_rather_than_landing_between_frames():
    # 0.6 * 59.94 is 35.964. Frame indices are integers, so the answer has to be
    # one, and rounding is stated rather than left to a float comparison at the
    # boundary.
    assert tolerance_frames(59.94) == 36


@pytest.mark.parametrize("fps", [0, -1])
def test_a_frame_rate_that_is_not_positive_raises(fps):
    with pytest.raises(ValueError):
        tolerance_frames(fps)


# ---------------------------------------------------------------------------
# Clause 1: same kind
# ---------------------------------------------------------------------------


def test_a_start_matches_a_start_at_the_same_frame():
    result = match_boundaries([b(1000, "start")], [b(1000, "start")], TOL_50)
    assert result.n_matched == 1
    assert result.matches[0].offset_frames == 0


def test_a_start_does_not_match_an_end_at_the_same_frame():
    """Clause 1 is what makes 30 frames safe.

    Kind blind, PROJECT-STATE measures 4 of 43 adjacent pairs on source 01 where
    one production would be within reach of both a start and its end.
    """
    result = match_boundaries([b(1000, "start")], [b(1000, "end")], TOL_50)
    assert result.n_matched == 0
    assert result.n_labeled == 1
    assert result.n_produced == 1


def test_a_short_rally_cannot_have_its_start_matched_by_its_own_end():
    """The 32 frame rally on source 01, at frames 18439 and 18471.

    One production at 18455 sits 16 frames from the start and 16 from the end.
    Kind aware, it can only take one of them.
    """
    labeled = [b(18439, "start"), b(18471, "end")]
    produced = [b(18455, "end")]
    result = match_boundaries(labeled, produced, TOL_50)
    assert result.n_matched == 1
    assert result.matches[0].labeled.frame_idx == 18471


# ---------------------------------------------------------------------------
# Clause 2: within the tolerance
# ---------------------------------------------------------------------------


def test_the_tolerance_is_inclusive_at_its_own_edge():
    result = match_boundaries([b(1000)], [b(1030)], TOL_50)
    assert result.n_matched == 1
    assert result.matches[0].offset_frames == 30


def test_one_frame_past_the_tolerance_does_not_match():
    result = match_boundaries([b(1000)], [b(1031)], TOL_50)
    assert result.n_matched == 0


def test_the_tolerance_is_symmetric():
    early = match_boundaries([b(1000)], [b(970)], TOL_50)
    late = match_boundaries([b(1000)], [b(1030)], TOL_50)
    assert early.n_matched == late.n_matched == 1
    assert early.matches[0].offset_frames == -30
    assert late.matches[0].offset_frames == 30


def test_each_source_gets_its_own_frame_tolerance_in_one_call():
    """The whole reason the tolerance is stated in seconds.

    28 frames is inside 0.6 s at 50 fps and outside it at 30.
    """
    labeled = [b(1000, source="01"), b(1000, source="03")]
    produced = [b(1028, source="01"), b(1028, source="03")]
    result = match_boundaries(labeled, produced, {"01": 30, "03": 18})
    assert result.n_matched == 1
    assert result.matches[0].labeled.source_ref == "01"


def test_a_source_with_no_tolerance_raises_rather_than_defaulting():
    with pytest.raises(ValueError, match="no tolerance"):
        match_boundaries([b(1000, source="10")], [], TOL_50)


# ---------------------------------------------------------------------------
# Nothing crosses a source
# ---------------------------------------------------------------------------


def test_the_same_frame_index_in_two_sources_is_not_a_match():
    labeled = [b(1000, source="01")]
    produced = [b(1000, source="03")]
    result = match_boundaries(labeled, produced, {"01": 30, "03": 18})
    assert result.n_matched == 0
    assert result.n_labeled == 1
    assert result.n_produced == 1


# ---------------------------------------------------------------------------
# Clause 3: one to one, nearest first
# ---------------------------------------------------------------------------


def test_one_production_near_two_labels_is_credited_once():
    """Without clause 3 this inflates recall to 2 of 2 on one production."""
    labeled = [b(1000), b(1020)]
    produced = [b(1010)]
    result = match_boundaries(labeled, produced, TOL_50)
    assert result.n_matched == 1
    assert result.n_labeled == 2
    assert len(result.unmatched_labeled) == 1


def test_one_label_near_two_productions_absolves_only_the_nearer():
    """Without clause 3 both productions look correct and precision inflates."""
    labeled = [b(1000)]
    produced = [b(1005), b(1025)]
    result = match_boundaries(labeled, produced, TOL_50)
    assert result.n_matched == 1
    assert result.matches[0].produced.frame_idx == 1005
    assert [x.frame_idx for x in result.unmatched_produced] == [1025]


def test_nearest_first_is_not_first_come_first_served():
    """The case that separates the seeded rule from a scan in input order.

    Production 1000 is 0 frames from label 1000 and 25 from label 1025.
    Production 1050 is 25 from label 1025 and out of reach of label 1000.
    Taken in input order, label 1000 could take production 1000 and label 1025
    could take production 1050, which is also two pairs, so the count does not
    separate them. What separates them is the assignment: nearest first pairs
    1000 with 1000 because 0 is the smallest distance in the whole set.
    """
    labeled = [b(1025), b(1000)]
    produced = [b(1050), b(1000)]
    result = match_boundaries(labeled, produced, TOL_50)
    pairs = {(m.labeled.frame_idx, m.produced.frame_idx) for m in result.matches}
    assert pairs == {(1000, 1000), (1025, 1050)}


def test_the_nearest_pair_wins_even_when_it_costs_a_second_match():
    """Greedy is the seeded rule and this is what it does.

    Label 1000 and label 1040 both reach production 1030, at 30 and 10 frames.
    Production 1030 goes to label 1040 because 10 is nearer, and label 1000 is
    left unmatched even though pairing it with 1030 was possible. One pair
    either way here, so nothing is lost; the point is that the rule is
    deterministic about which pair it makes.
    """
    result = match_boundaries([b(1000), b(1040)], [b(1030)], TOL_50)
    assert result.n_matched == 1
    assert result.matches[0].labeled.frame_idx == 1040


def test_two_labels_equidistant_from_one_production_are_broken_by_frame_order():
    """A real tie, where the tie break is the only thing deciding the answer.

    Production 1030 is exactly 30 frames from label 1000 and exactly 30 from
    label 1060. Both readings make one pair, so a count cannot tell them apart;
    what differs is which label was found. The labels are passed in descending
    order here so that input order and frame order disagree, and the assertion
    is on frame order. Without the tie break, Python's stable sort would hand
    the answer to whatever order the rows arrived in.
    """
    result = match_boundaries([b(1060), b(1000)], [b(1030)], TOL_50)
    assert result.n_matched == 1
    assert result.matches[0].labeled.frame_idx == 1000


def test_two_productions_equidistant_from_one_label_are_broken_by_frame_order():
    """The mirror case, and the one that decides an offset's sign.

    Productions 970 and 1030 are both 30 frames from label 1000, one early and
    one late. The pair chosen decides whether this boundary contributes -30 or
    +30 to the offset distribution, so input order deciding it would move a
    published median.
    """
    result = match_boundaries([b(1000)], [b(1030), b(970)], TOL_50)
    assert result.n_matched == 1
    assert result.matches[0].produced.frame_idx == 970
    assert result.matches[0].offset_frames == -30


def test_the_result_does_not_depend_on_input_order():
    """A query without an ORDER BY must not be able to move a published number."""
    labeled = [b(f) for f in (1000, 1200, 1400, 1405, 3000)]
    produced = [b(f) for f in (1005, 1210, 1390, 1420, 5000)]
    reference = match_boundaries(labeled, produced, TOL_50)

    rng = random.Random(11)
    for _ in range(25):
        shuffled_l = labeled[:]
        shuffled_p = produced[:]
        rng.shuffle(shuffled_l)
        rng.shuffle(shuffled_p)
        result = match_boundaries(shuffled_l, shuffled_p, TOL_50)
        assert sorted(
            (m.labeled.frame_idx, m.produced.frame_idx) for m in result.matches
        ) == sorted(
            (m.labeled.frame_idx, m.produced.frame_idx) for m in reference.matches
        )


# ---------------------------------------------------------------------------
# Both denominators, which is the half a match list cannot supply
# ---------------------------------------------------------------------------


def test_both_denominators_include_what_matched_nothing():
    labeled = [b(1000), b(9000)]
    produced = [b(1005), b(20000), b(21000)]
    result = match_boundaries(labeled, produced, TOL_50)
    assert (result.n_matched, result.n_labeled, result.n_produced) == (1, 2, 3)


def test_an_empty_production_leaves_every_label_unmatched():
    result = match_boundaries([b(1000), b(2000)], [], TOL_50)
    assert result.n_matched == 0
    assert result.n_labeled == 2
    assert result.n_produced == 0


def test_offsets_are_signed_produced_minus_labeled():
    result = match_boundaries([b(1000), b(2000)], [b(990), b(2015)], TOL_50)
    assert sorted(result.offsets()) == [-10, 15]


# ---------------------------------------------------------------------------
# The check on the seeded rule
# ---------------------------------------------------------------------------


def test_greedy_and_optimal_agree_on_a_simple_assignment():
    labeled = [b(1000), b(2000)]
    produced = [b(1005), b(2005)]
    assert match_boundaries(labeled, produced, TOL_50).n_matched == 2
    assert maximum_matching_size(labeled, produced, TOL_50) == 2


def test_greedy_can_match_fewer_pairs_than_optimal_and_the_check_says_so():
    """The case the run reports on, constructed so it definitely exists.

    Labels at 1000 and 1035. Productions at 1030 and 1065.
    Nearest first takes (1035, 1030) at distance 5. Production 1065 is then 30
    from label 1035, which is taken, and 65 from label 1000, out of reach. So
    greedy makes one pair.
    An optimal assignment takes (1000, 1030) at 30 and (1035, 1065) at 30, two
    pairs. The seeded rule is still the rule; this proves the checker can tell.
    """
    labeled = [b(1000), b(1035)]
    produced = [b(1030), b(1065)]
    assert match_boundaries(labeled, produced, TOL_50).n_matched == 1
    assert maximum_matching_size(labeled, produced, TOL_50) == 2


def test_the_optimal_check_respects_kind_and_source_too():
    labeled = [b(1000, "start", "01")]
    produced = [b(1000, "end", "01"), b(1000, "start", "03")]
    assert maximum_matching_size(labeled, produced, {"01": 30, "03": 18}) == 0


# ---------------------------------------------------------------------------
# Pairing marks into spans
# ---------------------------------------------------------------------------


def test_marks_pair_into_spans_by_frame_order():
    marks = [b(100, "start"), b(200, "end"), b(500, "start"), b(600, "end")]
    spans = pair_into_spans(marks)
    assert [(s.start_frame, s.end_frame) for s in spans] == [(100, 200), (500, 600)]


def test_spans_are_paired_within_a_source_never_across_one():
    marks = [
        b(100, "start", "01"), b(200, "end", "01"),
        b(150, "start", "03"), b(250, "end", "03"),
    ]
    spans = pair_into_spans(marks)
    assert {(s.source_ref, s.start_frame, s.end_frame) for s in spans} == {
        ("01", 100, 200), ("03", 150, 250),
    }


def test_an_odd_number_of_marks_raises_rather_than_dropping_one():
    with pytest.raises(ProtocolError, match="odd number"):
        pair_into_spans([b(100, "start"), b(200, "end"), b(300, "start")])


def test_two_starts_in_a_row_raise_rather_than_being_repaired():
    """Every repair here invents a boundary or deletes one, silently."""
    with pytest.raises(ProtocolError, match="alternate"):
        pair_into_spans([b(100, "start"), b(200, "start"), b(300, "end"), b(400, "end")])


def test_an_end_before_its_start_raises():
    with pytest.raises(ProtocolError, match="alternate"):
        pair_into_spans([b(100, "end"), b(200, "start")])


def test_a_span_carries_both_its_boundaries_tagged_with_its_own_id():
    span = pair_into_spans([b(100, "start"), b(200, "end")])[0]
    start, end = span.boundaries()
    assert start.span_id == end.span_id == span.span_id
    assert (start.kind, end.kind) == ("start", "end")


# ---------------------------------------------------------------------------
# The per rally view hard rule 10 requires
# ---------------------------------------------------------------------------


def _labeled_with_spans(marks):
    spans = pair_into_spans(marks)
    boundaries = [x for s in spans for x in s.boundaries()]
    return spans, boundaries


def test_a_rally_with_both_boundaries_found_counts_as_both():
    spans, boundaries = _labeled_with_spans([b(1000, "start"), b(1200, "end")])
    matching = match_boundaries(
        boundaries, [b(1005, "start"), b(1195, "end")], TOL_50
    )
    rollup = rally_rollup(matching, spans)
    assert (rollup.both, rollup.one, rollup.neither, rollup.total) == (1, 0, 0, 1)


def test_a_rally_with_only_its_end_found_counts_as_one():
    spans, boundaries = _labeled_with_spans([b(1000, "start"), b(1200, "end")])
    matching = match_boundaries(boundaries, [b(1195, "end")], TOL_50)
    rollup = rally_rollup(matching, spans)
    assert (rollup.both, rollup.one, rollup.neither) == (0, 1, 0)


def test_a_rally_nothing_matched_is_still_counted():
    """The case a rollup built from the match list alone would drop."""
    spans, boundaries = _labeled_with_spans([b(1000, "start"), b(1200, "end")])
    matching = match_boundaries(boundaries, [b(50000, "start")], TOL_50)
    rollup = rally_rollup(matching, spans)
    assert (rollup.both, rollup.one, rollup.neither, rollup.total) == (0, 0, 1, 1)


def test_the_rollup_totals_the_spans_it_was_given():
    marks = []
    for i in range(5):
        marks += [b(1000 + i * 1000, "start"), b(1200 + i * 1000, "end")]
    spans, boundaries = _labeled_with_spans(marks)
    matching = match_boundaries(boundaries, [b(1005, "start"), b(2205, "end")], TOL_50)
    rollup = rally_rollup(matching, spans)
    assert rollup.total == 5
    assert rollup.both + rollup.one + rollup.neither == 5


# ---------------------------------------------------------------------------
# Strata are views, never re-runs
# ---------------------------------------------------------------------------


def test_strata_sum_to_the_pooled_counts():
    labeled = [
        b(1000, "start", "01"), b(1200, "end", "01"),
        b(1000, "start", "03"), b(1100, "end", "03"),
    ]
    produced = [
        b(1005, "start", "01"), b(1400, "end", "01"),
        b(990, "start", "03"), b(1105, "end", "03"), b(8000, "start", "03"),
    ]
    tolerances = {"01": 30, "03": 18}
    pooled = match_boundaries(labeled, produced, tolerances)

    by_source = [pooled.restricted_to(source_ref=s) for s in ("01", "03")]
    assert sum(v.n_matched for v in by_source) == pooled.n_matched
    assert sum(v.n_labeled for v in by_source) == pooled.n_labeled
    assert sum(v.n_produced for v in by_source) == pooled.n_produced

    by_kind = [pooled.restricted_to(kind=k) for k in ("start", "end")]
    assert sum(v.n_matched for v in by_kind) == pooled.n_matched
    assert sum(v.n_produced for v in by_kind) == pooled.n_produced


def test_a_stratum_is_a_view_and_does_not_rematch():
    """Re-matching a subset can pair boundaries the full assignment gave away.

    Here production 1030 goes to label 1035 in the pooled assignment. Viewed
    through source 01 alone the answer must not change, and it would if the
    stratum re-ran the rule over a filtered input where label 1035 was absent.
    """
    labeled = [b(1000, "start", "01"), b(1035, "start", "01")]
    produced = [b(1030, "start", "01")]
    pooled = match_boundaries(labeled, produced, TOL_50)
    view = pooled.restricted_to(source_ref="01")
    assert view.matches == pooled.matches
    assert view.n_matched == 1


# ---------------------------------------------------------------------------
# Overlap, used for attribution only
# ---------------------------------------------------------------------------


def test_overlap_needs_a_shared_frame_and_a_shared_source():
    span = Span("01", "a", 100, 200)
    assert spans_overlapping(span, [Span("01", "b", 200, 300)]) != ()
    assert spans_overlapping(span, [Span("01", "b", 201, 300)]) == ()
    assert spans_overlapping(span, [Span("03", "b", 100, 200)]) == ()
