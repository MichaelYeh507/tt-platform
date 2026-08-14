"""Phase 4 against a real schema, executing the queries rather than describing them.

Three defects got through in two days on 2026-08-14 and all three had one shape:
nothing executed the thing. A column name in a query no test ran. A code path no
test reached. A resume rule that looked right until a source had history older
than its own rows. So the tests here run the actual SQL against the actual
migrations, insert the rows the run will meet, and read back what the triggers
did, rather than comparing a list to another list.

The extents are monkeypatched to small ranges. `EXAMINED_EXTENTS` is data
recorded by the labeler, not logic, and inserting 78,953 frame set members per
test would be testing Postgres. The real constant is pinned by its own test
below, which needs no database.
"""

from __future__ import annotations

import json
import uuid

import pytest

from src.eval import frame_set as frame_set_mod
from src.eval import phase4
from src.eval.phase4 import (
    LABEL_SET_NAME,
    OFFSET_METRIC,
    PRECISION_METRIC,
    RECALL_METRIC,
    build_frame_set,
    build_report,
    extent_frame_count,
    load_inputs,
    write_eval_runs,
)
from tests.conftest import make_user, requires_db

pytestmark = requires_db


# ---------------------------------------------------------------------------
# The recorded extents, pinned. No database needed.
# ---------------------------------------------------------------------------


def test_the_examined_extents_are_the_five_the_labeler_reported():
    """A tripwire, in the same spirit as the exact migration tuple.

    These are what a human reported watching, recorded 2026-08-13. Editing one
    silently moves precision's denominator, so editing one has to mean editing
    this assertion too, which is the moment anyone would notice.
    """
    assert phase4.EXAMINED_EXTENTS == {
        "01": (7851, 30000),
        "03": (871, 9000),
        "10": (6301, 15000),
        "301": (0, 30000),
        "301@1200-1800": (0, 9971),
    }


def test_the_extent_frame_count_includes_both_endpoints():
    # 22150 + 8130 + 8700 + 30001 + 9972.
    assert extent_frame_count() == 78953


def test_the_short_extent_is_the_one_that_stops_at_its_last_mark():
    """301@1200-1800 is 9,972 frames of a 30,000 frame source.

    Ending an extent at the last mark helps precision, because it excludes
    exactly the footage where the segmenter might have fired unchecked. It is
    used because it is what the labeler reports happened. This test exists so
    that the asymmetry stays visible in the suite rather than only in prose.
    """
    first, last = phase4.EXAMINED_EXTENTS["301@1200-1800"]
    assert (first, last) == (0, 9971)
    assert last - first + 1 == 9972


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


SMALL_EXTENTS = {"01": (1000, 2000), "03": (0, 500)}


@pytest.fixture
def small_extents(monkeypatch):
    monkeypatch.setattr(phase4, "EXAMINED_EXTENTS", dict(SMALL_EXTENTS))
    return dict(SMALL_EXTENTS)


def _video(conn, owner, source_ref, fps, split="holdout"):
    with conn.cursor() as cur:
        cur.execute(
            "insert into videos (source_kind, source_ref, created_by, "
            "in_tthq_split, fps) values ('tthq', %s, %s, %s, %s) returning id",
            (source_ref, owner, split, fps),
        )
        return cur.fetchone()[0]


def _label_set(conn, owner, name=LABEL_SET_NAME):
    with conn.cursor() as cur:
        cur.execute(
            "insert into label_sets (name, target, protocol_note, origin, created_by) "
            "values (%s, 'rally_boundary', 'a start is the racket contact that "
            "serves the ball into play; an end is the last contact', 'internal', %s) "
            "returning id",
            (name, owner),
        )
        return cur.fetchone()[0]


def _label(conn, label_set_id, video_id, frame_idx, kind, replay=False):
    with conn.cursor() as cur:
        cur.execute(
            "insert into labels (label_set_id, video_id, frame_idx, payload) "
            "values (%s, %s, %s, %s)",
            (label_set_id, video_id, frame_idx,
             json.dumps({"kind": kind, "replay": replay})),
        )


def _freeze(conn, label_set_id):
    with conn.cursor() as cur:
        cur.execute(
            "update label_sets set frozen_at = now() where id = %s", (label_set_id,)
        )


def _rally(conn, video_id, start_frame, end_frame):
    with conn.cursor() as cur:
        cur.execute(
            "insert into rallies (video_id, start_frame, end_frame, source) "
            "values (%s, %s, %s, 'model') returning id",
            (video_id, start_frame, end_frame),
        )
        return cur.fetchone()[0]


@pytest.fixture
def corpus(conn, small_extents):
    """Two sources at two frame rates, two labeled rallies, four produced spans.

    Laid out so every documented behaviour has something to bite on: one span
    matched exactly, one placed inside the tolerance, one false positive, one
    span entirely outside the examined extent, and a replay pair.
    """
    owner = make_user(conn)
    video_01 = _video(conn, owner, "01", 50)
    video_03 = _video(conn, owner, "03", 30)
    label_set_id = _label_set(conn, owner)

    # Two labeled rallies on 01, one on 03.
    _label(conn, label_set_id, video_01, 1100, "start")
    _label(conn, label_set_id, video_01, 1300, "end")
    _label(conn, label_set_id, video_01, 1600, "start")
    _label(conn, label_set_id, video_01, 1800, "end")
    _label(conn, label_set_id, video_03, 100, "start")
    _label(conn, label_set_id, video_03, 200, "end")
    # A replay pair, which is not a rally and reaches neither denominator.
    _label(conn, label_set_id, video_01, 1900, "start", replay=True)
    _label(conn, label_set_id, video_01, 1950, "end", replay=True)
    _freeze(conn, label_set_id)

    _rally(conn, video_01, 1100, 1300)      # exact on both boundaries
    _rally(conn, video_01, 1620, 1790)      # inside tolerance on both
    _rally(conn, video_01, 1400, 1450)      # a false positive pair
    _rally(conn, video_01, 100, 200)        # outside the examined extent
    _rally(conn, video_03, 100, 260)        # start exact, end 60 frames out

    return {
        "owner": owner,
        "label_set_id": label_set_id,
        "video_01": video_01,
        "video_03": video_03,
    }


# ---------------------------------------------------------------------------
# Reading the inputs, through the real queries
# ---------------------------------------------------------------------------


def test_load_inputs_runs_its_queries_against_the_real_schema(conn, corpus):
    inputs = load_inputs(conn)

    assert len(inputs.labeled) == 6
    assert len(inputs.replay_marks) == 2
    assert inputs.ambiguous_labels == 0
    assert {b.kind for b in inputs.labeled} == {"start", "end"}
    assert sorted(inputs.videos) == ["01", "03"]


def test_the_tolerance_comes_from_each_video_own_frame_rate(conn, corpus):
    inputs = load_inputs(conn)
    assert inputs.tolerance_by_source == {"01": 30, "03": 18}


def test_a_span_wholly_outside_the_examined_extent_is_excluded(conn, corpus):
    """Video 10 carries four Phase 2a rallies from three days before its 2b ones.

    All four sit inside the development head Phase 3 was forbidden to label, so
    the extent rule removes them. It is the rule that removes them rather than a
    date filter, which would have to be maintained and would be wrong the first
    time a legitimate rerun produced a newer row.
    """
    inputs = load_inputs(conn)
    excluded = [(s.source_ref, s.start_frame, s.end_frame)
                for s in inputs.produced_outside_extent]
    assert excluded == [("01", 100, 200)]
    assert all(s.start_frame >= 1000 for s in inputs.produced_spans
               if s.source_ref == "01")


def test_a_boundary_is_counted_when_its_own_frame_is_inside_the_extent(conn, corpus):
    """Hard rule 10 read into the extent rule: the unit is the event, not the span."""
    inputs = load_inputs(conn)
    produced = inputs.produced
    # Four spans inside the extents, two boundaries each.
    assert len(produced) == 8
    assert all(
        phase4.EXAMINED_EXTENTS[b.source_ref][0]
        <= b.frame_idx
        <= phase4.EXAMINED_EXTENTS[b.source_ref][1]
        for b in produced
    )


def test_a_span_straddling_the_extent_edge_contributes_only_the_inside_boundary(
    conn, corpus
):
    _rally(conn, corpus["video_01"], 990, 1010)
    inputs = load_inputs(conn)

    straddling = [(s.start_frame, s.end_frame) for s in inputs.partly_outside_extent]
    assert straddling == [(990, 1010)]

    at_990 = [b for b in inputs.produced if b.frame_idx == 990]
    at_1010 = [b for b in inputs.produced if b.frame_idx == 1010]
    assert at_990 == []
    assert len(at_1010) == 1 and at_1010[0].kind == "end"


def test_a_human_rally_is_not_a_production(conn, corpus):
    """`rallies.source` distinguishes a model span from a hand entered one.

    A human rally in this table would be ground truth wearing a production's
    clothes, and counting it would credit the segmenter for a row it did not
    write.
    """
    with conn.cursor() as cur:
        cur.execute(
            "insert into rallies (video_id, start_frame, end_frame, source) "
            "values (%s, 1050, 1080, 'human')",
            (corpus["video_01"],),
        )
    inputs = load_inputs(conn)
    assert all(b.frame_idx != 1050 for b in inputs.produced)


def test_an_unfrozen_label_set_stops_the_run(conn, corpus):
    """Spec section 8 makes freezing the precondition for running the harness."""
    with conn.cursor() as cur:
        cur.execute(
            "update label_sets set frozen_at = null where id = %s",
            (corpus["label_set_id"],),
        )
    with pytest.raises(RuntimeError, match="not frozen"):
        load_inputs(conn)


def test_a_label_outside_the_examined_extent_stops_the_run(conn, corpus, monkeypatch):
    """There is no repair that leaves both denominators honest.

    Widening the extent changes precision's denominator after the fact and
    dropping the label changes recall's, so this raises instead of choosing.
    """
    monkeypatch.setattr(phase4, "EXAMINED_EXTENTS", {"01": (1500, 2000), "03": (0, 500)})
    with pytest.raises(RuntimeError, match="outside the examined extent"):
        load_inputs(conn)


def test_a_source_with_no_recorded_extent_stops_the_run(conn, corpus, monkeypatch):
    """Precision has no denominator on footage nobody reported watching."""
    monkeypatch.setattr(phase4, "EXAMINED_EXTENTS", {"01": (1000, 2000)})
    with pytest.raises(RuntimeError, match="no recorded examined extent"):
        load_inputs(conn)


def test_two_label_sets_of_the_same_name_stop_the_run(conn, corpus):
    with pytest.raises(RuntimeError, match="exactly one"):
        _label_set(conn, corpus["owner"])
        load_inputs(conn)


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


def test_the_report_counts_what_the_fixture_was_built_to_say(conn, corpus):
    report = build_report(load_inputs(conn))
    pooled = report.pooled.matching

    # 6 labeled boundaries, 8 produced. Matched: 01's exact pair, 01's inside
    # tolerance pair, and 03's start. 03's end is 60 frames out at a tolerance
    # of 18.
    assert pooled.n_labeled == 6
    assert pooled.n_produced == 8
    assert pooled.n_matched == 5
    assert report.greedy_size == report.optimal_size == 5


def test_replay_marks_reach_neither_denominator(conn, corpus):
    report = build_report(load_inputs(conn))
    assert report.pooled.matching.n_labeled == 6      # not 8
    assert len(report.inputs.replay_marks) == 2


def test_a_false_positive_on_a_labeled_replay_is_attributed_but_not_forgiven(
    conn, corpus
):
    """A replay is not a rally, so this stays a false positive.

    The count exists because the replay marks were collected for exactly this
    attribution, and because PROJECT-STATE records the segmenter firing inside
    replays as expected behaviour from one with no shot change signal.
    """
    _rally(conn, corpus["video_01"], 1905, 1945)
    report = build_report(load_inputs(conn))
    assert report.replay_attributed == 2
    # And precision is unchanged by the attribution: both are still unmatched.
    assert report.pooled.matching.n_produced == 10
    assert report.pooled.matching.n_matched == 5


def test_the_per_rally_rollup_is_reported_beside_the_pooled_rate(conn, corpus):
    """Hard rule 10: a start and its end are not independent draws."""
    report = build_report(load_inputs(conn))
    rollup = report.pooled.rollup
    assert rollup.total == 3
    assert rollup.both == 2      # both 01 rallies
    assert rollup.one == 1       # 03, start only
    assert rollup.neither == 0


def test_every_stratum_carries_its_own_denominator(conn, corpus):
    report = build_report(load_inputs(conn))
    for stratum in report.strata:
        m = stratum.matching
        assert m.n_labeled == m.n_matched + len(m.unmatched_labeled)
        assert m.n_produced == m.n_matched + len(m.unmatched_produced)


def test_the_source_strata_sum_to_the_pooled_counts(conn, corpus):
    report = build_report(load_inputs(conn))
    by_source = [s for s in report.strata
                 if s.name and s.name.startswith("source=") and "," not in s.name]
    pooled = report.pooled.matching
    assert sum(s.matching.n_labeled for s in by_source) == pooled.n_labeled
    assert sum(s.matching.n_produced for s in by_source) == pooled.n_produced
    assert sum(s.matching.n_matched for s in by_source) == pooled.n_matched


# ---------------------------------------------------------------------------
# What the false positives are made of
# ---------------------------------------------------------------------------


def test_the_false_positive_identity_always_holds(conn, corpus):
    """surplus + placement == false positives, by construction.

    The identity is the whole point: it separates the part of precision a
    boundary definition could ever recover from the part it could not. If it
    ever stopped holding, one of the two terms would be silently wrong and
    nothing in a rate would show it.
    """
    report = build_report(load_inputs(conn))
    a = report.anatomy
    assert a.surplus + a.placement == len(report.matching.unmatched_produced)


def test_the_surplus_goes_negative_when_fewer_are_produced_than_labeled(
    conn, corpus
):
    """In the real corpus, video 03 produced 70 boundaries against 80 labeled.

    A negative surplus means fewer productions than labels, so the precision
    ceiling is not binding and the failure is merging rather than invention.
    Clamping it at zero would hide the one source of five that behaves the
    opposite way to the others, and would do it without changing any rate.

    Asserted on `anatomy.surplus` itself rather than on the subtraction
    recomputed here, because a test that redoes the arithmetic passes whatever
    the code does with it.
    """
    with conn.cursor() as cur:
        # Leave one produced span against three labeled rallies.
        cur.execute(
            "delete from rallies where video_id = %s or start_frame = 100",
            (corpus["video_01"],),
        )

    report = build_report(load_inputs(conn))
    a = report.anatomy
    assert report.matching.n_produced < report.matching.n_labeled
    assert a.surplus < 0
    assert a.surplus == report.matching.n_produced - report.matching.n_labeled
    # The identity holds either side of zero.
    assert a.surplus + a.placement == len(report.matching.unmatched_produced)

    by_ref = {c.source_ref: c for c in report.coverage}
    assert by_ref["01"].span_ratio < 1.0


def test_the_precision_ceiling_is_labels_over_productions(conn, corpus):
    """Placement work cannot pass this and neither can a redefinition."""
    report = build_report(load_inputs(conn))
    m = report.matching
    assert report.precision_ceiling == m.n_labeled / m.n_produced
    assert m.n_matched / m.n_produced <= report.precision_ceiling


def test_a_false_positive_is_attributed_to_the_footage_its_span_sits_in(conn, corpus):
    """Overlap, not tolerance. Deliberately looser than the matching rule,
    because the question is what footage the segmenter fired on rather than
    whether it hit a boundary."""
    report = build_report(load_inputs(conn))
    a = report.anatomy
    assert a.total == len(report.matching.unmatched_produced)
    # The 1400-1450 span in the fixture overlaps neither a labeled rally
    # (1100-1300, 1600-1800) nor the replay (1900-1950).
    assert a.on_neither >= 2


def test_a_span_overlapping_a_labeled_replay_is_attributed_to_the_replay(
    conn, corpus
):
    _rally(conn, corpus["video_01"], 1905, 1945)
    report = build_report(load_inputs(conn))
    assert report.anatomy.on_labeled_replay == 2


def test_spans_that_overlap_nothing_a_human_marked_are_counted(conn, corpus):
    report = build_report(load_inputs(conn))
    a = report.anatomy
    assert a.spans_total == len(report.inputs.produced_spans)
    assert 0 < a.spans_on_neither <= a.spans_total
    assert a.frames_on_neither > 0


# ---------------------------------------------------------------------------
# Coverage, which is the completeness check on the labeling
# ---------------------------------------------------------------------------


def test_coverage_reports_every_examined_source(conn, corpus, small_extents):
    report = build_report(load_inputs(conn))
    assert [c.source_ref for c in report.coverage] == sorted(small_extents)


def test_coverage_shares_are_frames_over_the_extent_not_over_the_source(
    conn, corpus
):
    """Precision's denominator is the examined extent, so the completeness
    check has to use the same denominator or the two do not describe the same
    footage."""
    report = build_report(load_inputs(conn))
    for c in report.coverage:
        first, last = phase4.EXAMINED_EXTENTS[c.source_ref]
        assert c.extent_frames == last - first + 1
        assert c.labeled_share == c.labeled_frames / c.extent_frames
        assert c.produced_share == c.produced_frames / c.extent_frames


def test_the_span_ratio_is_productions_per_labeled_rally(conn, corpus):
    """Above 1 the source over produces, below 1 it merges.

    01 has two labeled rallies and three produced spans inside the extent, so
    1.5x. 03 has one of each, so exactly 1.0, which is the boundary the sign
    turns on and therefore the case worth pinning.
    """
    report = build_report(load_inputs(conn))
    by_ref = {c.source_ref: c for c in report.coverage}
    assert by_ref["01"].span_ratio == 1.5
    assert by_ref["03"].span_ratio == 1.0


def test_a_source_with_no_labeled_rallies_reports_a_ratio_of_zero(conn, corpus):
    """Division by the labeled count, so the empty case has to be decided.

    Zero rather than an exception or an infinity: a stratum with nothing labeled
    has no ratio to report, and the surrounding table is a description rather
    than a rate.
    """
    from src.eval.phase4 import Coverage

    empty = Coverage("x", 100, 0, 50, 0, 3)
    assert empty.span_ratio == 0.0


def test_the_external_rally_share_is_the_one_measured_before_phase_4(conn):
    """10.7 percent, measured 2026-08-11 for the Phase 2 footage budget.

    It is carried in code so the completeness check lands near a number from
    outside this measurement rather than being compared against itself. Changing
    it means changing this assertion, which is the moment anyone would notice.
    """
    assert phase4.RALLY_SHARE_OF_BROADCAST == 0.107


# ---------------------------------------------------------------------------
# The frame set
# ---------------------------------------------------------------------------


def test_the_frame_set_holds_every_frame_of_every_extent(conn, corpus):
    inputs = load_inputs(conn)
    frame_set_id = build_frame_set(conn, inputs, name="phase 4 test set")

    with conn.cursor() as cur:
        cur.execute(
            "select frame_count, frozen_at, purpose from frame_sets where id = %s",
            (frame_set_id,),
        )
        frame_count, frozen_at, purpose = cur.fetchone()

    assert frame_count == 1001 + 501
    assert frozen_at is not None
    assert purpose == "evaluation"


def test_the_database_digest_and_the_python_digest_agree(conn, corpus):
    """Two implementations of one definition, applied to the same membership.

    `src/eval/frame_set.py` and `frame_set_digest` in migration 0001 must agree
    byte for byte or the digest identifies nothing. This is the first membership
    large enough for a collation or ordering difference to show.
    """
    inputs = load_inputs(conn)
    frame_set_id = build_frame_set(conn, inputs, name="phase 4 test set")

    with conn.cursor() as cur:
        cur.execute("select digest from frame_sets where id = %s", (frame_set_id,))
        digest = cur.fetchone()[0]

    members = [
        frame_set_mod.Member(source_ref, frame)
        for source_ref, (first, last) in SMALL_EXTENTS.items()
        for frame in range(first, last + 1)
    ]
    assert digest == frame_set_mod.digest_of(members)


def test_building_the_frame_set_twice_refuses(conn, corpus):
    """Two sets naming the same footage leave a reader unable to say which is it."""
    inputs = load_inputs(conn)
    build_frame_set(conn, inputs, name="phase 4 test set")
    with pytest.raises(RuntimeError, match="already exists"):
        build_frame_set(conn, inputs, name="phase 4 test set")


def test_the_frame_set_records_the_extents_it_was_built_from(conn, corpus):
    inputs = load_inputs(conn)
    frame_set_id = build_frame_set(conn, inputs, name="phase 4 test set")
    with conn.cursor() as cur:
        cur.execute("select recipe, ground_truth from frame_sets where id = %s",
                    (frame_set_id,))
        recipe, ground_truth = cur.fetchone()
    assert recipe["examined_extents"]["01"] == {"first_frame": 1000, "last_frame": 2000}
    assert recipe["endpoints"] == "inclusive"
    assert LABEL_SET_NAME in ground_truth


# ---------------------------------------------------------------------------
# Writing the rows
# ---------------------------------------------------------------------------


def test_every_row_written_carries_a_denominator_and_an_interval(conn, corpus):
    inputs = load_inputs(conn)
    report = build_report(inputs)
    frame_set_id = build_frame_set(conn, inputs, name="phase 4 test set")
    written = write_eval_runs(conn, report, frame_set_id)

    with conn.cursor() as cur:
        cur.execute(
            "select metric, stratum, numerator, denominator, point_est, ci_low, "
            "ci_high, ci_method, config from eval_runs order by metric, stratum"
        )
        rows = cur.fetchall()

    assert len(rows) == written > 0
    for metric, _stratum, numerator, denominator, point, low, high, method, config in rows:
        assert denominator is not None and denominator > 0
        assert point is not None
        assert config["tolerance_s"] == 0.6
        if metric in (RECALL_METRIC, PRECISION_METRIC):
            assert method == "wilson"
            assert numerator is not None
            assert low is not None and high is not None
            assert 0 <= low <= point <= high <= 1
        else:
            assert metric == OFFSET_METRIC
            assert method == "order_statistic"
            assert numerator is None


def test_the_pooled_rows_are_the_ones_with_a_null_stratum(conn, corpus):
    inputs = load_inputs(conn)
    report = build_report(inputs)
    frame_set_id = build_frame_set(conn, inputs, name="phase 4 test set")
    write_eval_runs(conn, report, frame_set_id)

    with conn.cursor() as cur:
        cur.execute(
            "select metric, numerator, denominator from eval_runs "
            "where stratum is null order by metric"
        )
        rows = {metric: (n, d) for metric, n, d in cur.fetchall()}

    assert rows[RECALL_METRIC] == (5, 6)
    assert rows[PRECISION_METRIC] == (5, 8)


def test_the_rows_name_the_frozen_label_set_they_were_scored_against(conn, corpus):
    inputs = load_inputs(conn)
    report = build_report(inputs)
    frame_set_id = build_frame_set(conn, inputs, name="phase 4 test set")
    write_eval_runs(conn, report, frame_set_id)

    with conn.cursor() as cur:
        cur.execute(
            "select distinct label_set_id, frame_set_id from eval_runs"
        )
        pairs = cur.fetchall()
    assert pairs == [(corpus["label_set_id"], uuid.UUID(frame_set_id))]


def test_a_partial_write_leaves_no_rows_at_all(conn, corpus, monkeypatch):
    """A reader finding recall without precision cannot tell an unfinished run
    from a metric that was left out."""
    inputs = load_inputs(conn)
    report = build_report(inputs)
    frame_set_id = build_frame_set(conn, inputs, name="phase 4 test set")

    good = phase4._rate_rows(report)

    def with_a_bad_row(_report):
        broken = dict(good[0])
        broken["denominator"] = None      # not null in the schema
        return good + [broken]

    monkeypatch.setattr(phase4, "_rate_rows", with_a_bad_row)
    with pytest.raises(Exception):
        write_eval_runs(conn, report, frame_set_id)

    with conn.cursor() as cur:
        cur.execute("select count(*) from eval_runs")
        assert cur.fetchone()[0] == 0


def test_an_unfrozen_frame_set_cannot_carry_a_number(conn, corpus):
    """The trigger, not the code, is what refuses. Executed rather than assumed."""
    inputs = load_inputs(conn)
    report = build_report(inputs)
    with conn.cursor() as cur:
        cur.execute(
            "insert into frame_sets (name, purpose, ground_truth) "
            "values ('unfrozen', 'evaluation', 'test') returning id::text"
        )
        unfrozen = cur.fetchone()[0]

    with pytest.raises(Exception, match="not available as a frozen set"):
        write_eval_runs(conn, report, unfrozen)


def test_train_footage_in_the_frame_set_blocks_every_row(conn, corpus, small_extents):
    """Hard rule 5, enforced by the database and executed here.

    The guard is `security definer` because under RLS its join returns nothing
    and it would read that as clean. This test runs as the owner, so what it
    proves is that the guard fires at all on a set this run could build.
    """
    with conn.cursor() as cur:
        cur.execute(
            "update videos set in_tthq_split = 'train' where source_ref = '03'"
        )
    inputs = load_inputs(conn)
    report = build_report(inputs)
    frame_set_id = build_frame_set(conn, inputs, name="phase 4 test set")

    with pytest.raises(Exception, match="contaminated"):
        write_eval_runs(conn, report, frame_set_id)

    with conn.cursor() as cur:
        cur.execute("select count(*) from eval_runs")
        assert cur.fetchone()[0] == 0


# ---------------------------------------------------------------------------
# The gates, which were seeded and are read rather than chosen
# ---------------------------------------------------------------------------


def test_the_two_rally_gates_are_seeded_at_a_hundred(conn):
    """If a threshold looks wrong, say so and stop. This is the reading of it."""
    with conn.cursor() as cur:
        cur.execute(
            "select metric, min_n from claim_gates where metric = any(%s) "
            "order by metric",
            ([RECALL_METRIC, PRECISION_METRIC],),
        )
        assert cur.fetchall() == [
            (PRECISION_METRIC, 100),
            (RECALL_METRIC, 100),
        ]


def test_the_median_offset_has_no_gate_and_is_not_given_one(conn):
    """Spec section 11 asks for it; `claim_gates` does not seed it.

    Adding one now would be seeding a threshold after the number exists, which
    is what hard rule 3 forbids. It is recorded as absent instead.
    """
    with conn.cursor() as cur:
        cur.execute("select count(*) from claim_gates where metric = %s",
                    (OFFSET_METRIC,))
        assert cur.fetchone()[0] == 0
