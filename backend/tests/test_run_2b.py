"""Phase 2b's run script: the parts that decide what a Phase 4 rate is over.

Most of this file is not about the pipeline, which the handler tests cover. It
is about the four decisions the script encodes that a reader cannot check by
running it:

  * the five examined extents, which are a record of what a human watched and
    are precision's denominator;
  * the two pass order, which decides what survives a crash;
  * the resume rule, so a 134 minute detect job is never repeated;
  * the battery refusal, which is a measured 2.8x that no job row records.

No database and no torch. `already_done` and the job loop are exercised through
a stubbed `connect`.
"""

import sys
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_2b  # noqa: E402


class TestTheExaminedExtents:
    """Changing one of these changes what a Phase 4 rate means."""

    def test_the_five_sources_are_the_frozen_sets_sources(self):
        assert set(run_2b.EXTENTS) == {
            "01", "03", "10", "301", "301@1200-1800"}

    @pytest.mark.parametrize("ref,lo,hi", [
        ("01", 7851, 30000),
        ("03", 871, 9000),
        ("10", 6301, 15000),
        ("301", 0, 30000),
        ("301@1200-1800", 0, 9971),
    ])
    def test_each_extent_is_what_the_labeler_reported(self, ref, lo, hi):
        assert run_2b.EXTENTS[ref] == (lo, hi)

    def test_the_part_labeled_source_stops_at_the_last_mark(self):
        # 301@1200-1800 was labeled to frame 9,971 of 30,000 because the 200th
        # boundary landed there. Extending it to the end of the source would
        # count segmenter output in footage nobody watched as false positives.
        lo, hi = run_2b.EXTENTS["301@1200-1800"]
        assert hi == 9971, "not the end of the source, and that is deliberate"

    def test_the_total_is_the_recorded_denominator(self):
        assert sum(hi - lo for lo, hi in run_2b.EXTENTS.values()) == 78948


class TestPassOrder:
    def test_the_critical_path_runs_before_the_reconstruction(self):
        # detect and rally produce the boundaries both seeded rally gates are
        # computed from. If the machine dies overnight, this order leaves two
        # measurable numbers rather than a complete pipeline on two sources.
        assert run_2b.PASS_ONE == ("detect", "rally")
        assert run_2b.PASS_TWO == ("uplift", "bounce")

    def test_detection_precedes_segmentation_within_the_first_pass(self):
        assert run_2b.PASS_ONE.index("detect") < run_2b.PASS_ONE.index("rally")


class TestBatteryGuard:
    def _with_output(self, text):
        return mock.patch.object(
            run_2b.subprocess, "run",
            return_value=mock.Mock(stdout=text))

    def test_status_1_is_discharging(self):
        with mock.patch.object(run_2b.os, "name", "nt"), self._with_output("1\n"):
            assert run_2b.on_battery() is True

    def test_status_2_is_ac(self):
        with mock.patch.object(run_2b.os, "name", "nt"), self._with_output("2\n"):
            assert run_2b.on_battery() is False

    def test_no_battery_device_is_unknown_not_false(self):
        # A desktop reports nothing. Unknown must not be reported as a safe
        # state, so the caller can tell "on AC" from "could not tell".
        with mock.patch.object(run_2b.os, "name", "nt"), self._with_output("\n"):
            assert run_2b.on_battery() is None

    def test_a_failing_query_is_unknown_rather_than_raising(self):
        with mock.patch.object(run_2b.os, "name", "nt"), \
             mock.patch.object(run_2b.subprocess, "run", side_effect=OSError):
            assert run_2b.on_battery() is None

    def test_a_charging_state_counts_as_plugged_in(self):
        # Anything that is not 1 is a state reached while on the adapter.
        with mock.patch.object(run_2b.os, "name", "nt"), self._with_output("6\n"):
            assert run_2b.on_battery() is False


class FakeConn:
    def __init__(self, rows):
        self._rows = rows

    def execute(self, *_args, **_kwargs):
        return self

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def commit(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class TestResume:
    def rows(self, rows):
        return mock.patch.object(run_2b, "connect", lambda: FakeConn(rows))

    def test_a_succeeded_job_over_the_same_range_is_skipped(self):
        with self.rows([("job-1", {"start_frame": 7851, "end_frame": 30000})]):
            assert run_2b.already_done("v", "detect", 7851, 30000) == "job-1"

    def test_a_succeeded_job_over_a_different_range_does_not_count(self):
        # The failure this prevents: a 300 frame smoke test satisfying a 22,149
        # frame extent, so `rally` reads detections for 300 frames and Phase 4
        # is denominated over footage that was never processed.
        with self.rows([("job-1", {"start_frame": 0, "end_frame": 300})]):
            assert run_2b.already_done("v", "detect", 7851, 30000) is None

    def test_a_job_with_no_range_in_its_config_does_not_count_for_detect(self):
        with self.rows([("job-1", {})]):
            assert run_2b.already_done("v", "detect", 7851, 30000) is None

    def test_uplift_and_bounce_ignore_job_history_entirely(self):
        """The defect this replaced, which reached production.

        Video 10 carried `uplift` and `bounce` jobs from Phase 2a, three days
        before Phase 2b produced its rallies. Matching on job history skipped it
        and left 16 of its 20 rallies with no trajectory. A job that ran before
        the rallies existed cannot have processed them, so history is not the
        question: work remaining is. Here nothing is left, so both skip.
        """
        with self.rows([(0,)]):
            assert run_2b.already_done("v", "uplift", 0, 100) == "nothing left for uplift"
            assert run_2b.already_done("v", "bounce", 0, 100) == "nothing left for bounce"

    def test_uplift_runs_when_a_rally_has_no_trajectory(self):
        # 16 rallies outstanding, exactly video 10's state after pass one.
        with self.rows([(16,)]):
            assert run_2b.already_done("v", "uplift", 0, 100) is None

    def test_bounce_runs_when_a_trajectory_has_no_bounces(self):
        with self.rows([(3,)]):
            assert run_2b.already_done("v", "bounce", 0, 100) is None

    def test_the_remaining_queries_match_what_the_handlers_select_on(self, conn):
        # Executed, not compared to a string. If a handler's selection changes
        # shape or a column is renamed, this fails rather than the skip rule
        # quietly answering a different question from the handler.
        for sql in run_2b.REMAINING_SQL.values():
            conn.execute(sql, ("00000000-0000-0000-0000-000000000000",))

    def test_no_job_at_all_is_not_done(self):
        with self.rows([]):
            assert run_2b.already_done("v", "detect", 0, 100) is None


class TestDescribe:
    def test_a_stall_is_named(self):
        line = run_2b.describe({
            "wall_clock_s": 900, "compute_s": 800, "compute_n": 300,
            "compute_p50_ms": 265, "compute_p95_ms": 280,
            "compute_max_ms": 128292})
        assert "STALL" in line

    def test_a_throttled_run_is_named(self):
        # The whole distribution moved and the max sits near the median. This is
        # what an unplugged run looks like after the fact.
        line = run_2b.describe({
            "wall_clock_s": 900, "compute_s": 800, "compute_n": 300,
            "compute_p50_ms": 789, "compute_p95_ms": 814,
            "compute_max_ms": 1178})
        assert "SLOW" in line
        assert "STALL" not in line

    def test_a_clean_run_is_flagged_as_neither(self):
        line = run_2b.describe({
            "wall_clock_s": 90, "compute_s": 80, "compute_n": 300,
            "compute_p50_ms": 265, "compute_p95_ms": 280,
            "compute_max_ms": 305})
        assert "STALL" not in line and "SLOW" not in line

    def test_a_handler_reporting_no_distribution_still_prints(self):
        assert "wall_clock_s" in run_2b.describe(
            {"wall_clock_s": 12, "compute_p50_ms": None})


class TestReportColumns:
    """Every column the run script reads back must exist.

    This is here because it did not. `report()` selected a `result` column that
    `jobs` has never had, and the script crashed on it **after** a 38 minute
    detect job had already succeeded, on 2026-08-14. Nothing else in the suite
    could see it: the failure is a string in a query that no unit test executed.
    """

    def test_status_is_first_because_the_caller_unpacks_it(self):
        assert run_2b.REPORT_COLUMNS[0] == "status"

    def test_the_query_executes_against_the_real_jobs_table(self, conn):
        # The whole point is executing it rather than asserting a list against
        # another list. A column removed by a future migration fails here.
        conn.execute(
            f"select {', '.join(run_2b.REPORT_COLUMNS)} from jobs limit 0"
        )

    def test_the_distribution_columns_are_all_read(self):
        # compute_s alone cannot tell a stall from a throttle, which is the
        # reason migration 0003 added these. Reading only some of them back
        # would put that distinction out of reach of the run's own output.
        for column in ("compute_n", "compute_p50_ms", "compute_p95_ms",
                       "compute_max_ms"):
            assert column in run_2b.REPORT_COLUMNS


class TestPlan:
    def test_only_filters_and_keeps_the_recorded_bounds(self):
        rows = run_2b.plan_rows(["03"])
        assert rows == [("03", 871, 9000, 8129)]

    def test_no_filter_is_every_extent(self):
        assert len(run_2b.plan_rows(None)) == len(run_2b.EXTENTS)

    def test_frame_counts_are_the_extent_width(self):
        for ref, lo, hi, n in run_2b.plan_rows(None):
            assert n == hi - lo
