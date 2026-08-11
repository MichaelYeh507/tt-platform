"""What the database refuses.

Every assertion here is about a rule the schema enforces rather than one the
application remembers to apply. That distinction is the project's premise: gating
lives in the database and the API, not in a notebook.

Skips entirely without TEST_DATABASE_URL. See conftest.py.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from psycopg import errors

from src.eval.frame_set import Member, digest_of

from tests.conftest import (  # noqa: F401
    make_frozen_frame_set,
    make_user,
    make_video,
    requires_db,
)

pytestmark = requires_db


# ------------------------------------------------------------ eval_runs

def _eval_row(cur, frame_set_id, **overrides):
    row = {
        "metric": "rally_boundary_recall",
        "numerator": 90,
        "denominator": 100,
        "eligible_n": 100,
        "point_est": 0.9,
        "ci_low": 0.824,
        "ci_high": 0.947,
    }
    row.update(overrides)
    cur.execute(
        """
        insert into eval_runs (frame_set_id, metric, numerator, denominator,
                               eligible_n, point_est, ci_low, ci_high)
        values (%(fs)s, %(metric)s, %(numerator)s, %(denominator)s,
                %(eligible_n)s, %(point_est)s, %(ci_low)s, %(ci_high)s)
        returning id
        """,
        {"fs": frame_set_id, **row},
    )
    return cur.fetchone()[0]


def test_a_pck_row_without_eligible_n_is_refused(conn):
    """The rule Phase 0.5 bought: PCK divides by what the model flagged visible,
    so a PCK row that records only that divisor is not comparable to anything.

    The set holds 100 frames because `_eval_row` defaults to a denominator of
    100. With a 10 frame set, `eval_runs_need_a_frozen_frame_set` rejects the
    row for exceeding the set before the CHECK constraint is ever evaluated, and
    the test would fail while the rule it names works. BEFORE ROW triggers run
    ahead of CHECK constraints, so reaching a constraint means getting past
    every trigger first.
    """
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    fs = make_frozen_frame_set(conn, video, range(100))

    with conn.cursor() as cur:
        with pytest.raises(errors.CheckViolation) as exc:
            _eval_row(cur, fs, metric="pck_2px", eligible_n=None)
    assert "model_gated_metrics_need_eligible_n" in str(exc.value)


def test_a_pck_row_with_eligible_n_is_accepted(conn):
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    fs = make_frozen_frame_set(conn, video, range(10))
    with conn.cursor() as cur:
        assert _eval_row(cur, fs, metric="pck_2px", numerator=7,
                         denominator=10, eligible_n=10)


def test_a_non_gated_metric_may_omit_eligible_n(conn):
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    fs = make_frozen_frame_set(conn, video, range(10))
    with conn.cursor() as cur:
        assert _eval_row(cur, fs, numerator=9, denominator=10, eligible_n=None)


def test_denominator_cannot_exceed_eligible_n(conn):
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    fs = make_frozen_frame_set(conn, video, range(10))
    with conn.cursor() as cur:
        with pytest.raises(errors.CheckViolation) as exc:
            _eval_row(cur, fs, numerator=5, denominator=11, eligible_n=10)
    assert "denominator_within_eligible" in str(exc.value)


def test_a_row_cannot_claim_more_items_than_the_frame_set_holds(conn):
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    fs = make_frozen_frame_set(conn, video, range(10))
    with conn.cursor() as cur:
        with pytest.raises(errors.RaiseException, match="exceeds the 10 frames"):
            _eval_row(cur, fs, numerator=20, denominator=20, eligible_n=20)


def test_a_number_cannot_name_a_frame_set_that_can_still_change(conn):
    """An unfrozen set is a set someone can still edit after seeing the number."""
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    with conn.cursor() as cur:
        cur.execute(
            "insert into frame_sets (name, purpose, ground_truth) "
            "values ('open', 'evaluation', 'fixture') returning id"
        )
        fs = cur.fetchone()[0]
        cur.execute(
            "insert into frame_set_members values (%s, %s, 1)", (fs, video)
        )
        # Matches the unified message. The trigger deliberately no longer
        # distinguishes "not frozen" from "does not exist": telling them apart
        # made a security definer function into an existence oracle, since a
        # caller who cannot select frame_sets could probe for ids by reading
        # which error came back. The rule under test is unchanged; only the
        # wording is, and this assertion tracked the wording.
        with pytest.raises(
            errors.RaiseException, match="not available as a frozen set"
        ):
            _eval_row(cur, fs, denominator=1, eligible_n=1, numerator=1)


def test_eval_runs_frame_set_id_is_declared_not_null(conn):
    """The constraint is present, read from the catalogue rather than provoked.

    It cannot be provoked. `eval_runs_frame_set_frozen` is a BEFORE ROW trigger
    and those run ahead of NOT NULL, so a null frame_set_id always meets the
    trigger first and no input can produce a NotNullViolation while that trigger
    exists. Asserting the declaration is the honest way to show the backstop is
    there: it is what would reject the row if the trigger were ever reordered,
    disabled or dropped.
    """
    with conn.cursor() as cur:
        cur.execute(
            "select attnotnull from pg_attribute "
            "where attrelid = 'public.eval_runs'::regclass "
            "and attname = 'frame_set_id' and attnum > 0"
        )
        assert cur.fetchone()[0] is True


def test_a_null_frame_set_is_rejected_by_the_trigger(conn):
    """The mechanism that actually rejects it, named as such.

    Paired with the test above: one proves the constraint exists, this proves
    what happens in practice. Neither pretends to be the other.
    """
    with conn.cursor() as cur:
        with pytest.raises(errors.RaiseException) as exc:
            cur.execute(
                "insert into eval_runs (metric, denominator) values ('x', 10)"
            )
    assert "not available as a frozen set" in str(exc.value)


# ------------------------------------------------------------ contamination

def test_a_frame_set_containing_train_footage_cannot_be_evaluated(conn):
    """Hard rule 5, enforced by the database rather than remembered by a script."""
    owner = make_user(conn)
    clean = make_video(conn, owner, "01", split="holdout")
    dirty = make_video(conn, owner, "02", split="train")

    with conn.cursor() as cur:
        cur.execute(
            "insert into frame_sets (name, purpose, ground_truth) "
            "values ('mixed', 'evaluation', 'fixture') returning id"
        )
        fs = cur.fetchone()[0]
        cur.executemany(
            "insert into frame_set_members values (%s, %s, %s)",
            [(fs, clean, 1), (fs, dirty, 1)],
        )
        cur.execute("select freeze_frame_set(%s)", (fs,))
        with pytest.raises(errors.RaiseException, match="train footage"):
            _eval_row(cur, fs, denominator=2, eligible_n=2, numerator=1)


def test_holdout_footage_evaluates_cleanly(conn):
    owner = make_user(conn)
    video = make_video(conn, owner, "01", split="holdout")
    fs = make_frozen_frame_set(conn, video, range(5))
    with conn.cursor() as cur:
        assert _eval_row(cur, fs, denominator=5, eligible_n=5, numerator=4)


# ------------------------------------------------------------ frame sets

def test_the_sql_digest_matches_the_python_digest(conn):
    """Two implementations of the same canonical form. If they disagree, a set
    frozen by the database and a set built in Python are different objects that
    both claim to be the TTHQ test split."""
    owner = make_user(conn)
    v1 = make_video(conn, owner, "01")
    v3 = make_video(conn, owner, "03")

    members = [(v1, 12), (v1, 2), (v3, 7)]
    with conn.cursor() as cur:
        cur.execute(
            "insert into frame_sets (name, purpose, ground_truth) "
            "values ('digest', 'evaluation', 'fixture') returning id"
        )
        fs = cur.fetchone()[0]
        cur.executemany(
            "insert into frame_set_members values (%s, %s, %s)",
            [(fs, v, f) for v, f in members],
        )
        cur.execute("select freeze_frame_set(%s)", (fs,))
        cur.execute("select digest, frame_count from frame_sets where id = %s", (fs,))
        digest, count = cur.fetchone()

    assert count == 3
    assert digest == digest_of(
        [Member("01", 12), Member("01", 2), Member("03", 7)]
    )


def test_membership_cannot_change_after_freeze(conn):
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    fs = make_frozen_frame_set(conn, video, range(5))
    with conn.cursor() as cur:
        with pytest.raises(errors.RaiseException, match="frozen"):
            cur.execute("insert into frame_set_members values (%s, %s, 99)", (fs, video))
    with conn.cursor() as cur:
        with pytest.raises(errors.RaiseException, match="frozen"):
            cur.execute(
                "delete from frame_set_members where frame_set_id = %s and frame_idx = 0",
                (fs,),
            )


def test_a_frozen_frame_sets_digest_cannot_be_rewritten(conn):
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    fs = make_frozen_frame_set(conn, video, range(5))
    with conn.cursor() as cur:
        with pytest.raises(errors.RaiseException, match="frozen"):
            cur.execute("update frame_sets set digest = 'x' where id = %s", (fs,))


def test_an_empty_frame_set_cannot_be_frozen(conn):
    with conn.cursor() as cur:
        cur.execute(
            "insert into frame_sets (name, purpose, ground_truth) "
            "values ('empty', 'evaluation', 'fixture') returning id"
        )
        fs = cur.fetchone()[0]
        with pytest.raises(errors.RaiseException, match="names nothing"):
            cur.execute("select freeze_frame_set(%s)", (fs,))


def test_a_video_named_by_a_frame_set_cannot_be_deleted(conn):
    """Otherwise the set survives and no longer names anything real."""
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    make_frozen_frame_set(conn, video, range(3))
    with conn.cursor() as cur:
        with pytest.raises(errors.ForeignKeyViolation):
            cur.execute("delete from videos where id = %s", (video,))


# ------------------------------------------------------------ label sets

def test_labels_cannot_be_added_after_a_set_is_frozen(conn):
    """Spec test priority 7."""
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    with conn.cursor() as cur:
        cur.execute(
            "insert into label_sets (name, target, protocol_note, created_by) "
            "values ('rb', 'rally_boundary', 'fixture', %s) returning id",
            (owner,),
        )
        label_set = cur.fetchone()[0]
        cur.execute(
            "insert into labels (label_set_id, video_id, frame_idx, payload) "
            "values (%s, %s, 10, '{}')",
            (label_set, video),
        )
        cur.execute("update label_sets set frozen_at = now() where id = %s", (label_set,))
        with pytest.raises(errors.RaiseException, match="frozen"):
            cur.execute(
                "insert into labels (label_set_id, video_id, frame_idx, payload) "
                "values (%s, %s, 11, '{}')",
                (label_set, video),
            )


def test_an_external_label_set_must_cite_its_source(conn):
    """TTHQ ball annotations are ground truth we did not produce. A label set
    that says external without saying where it came from is worse than one that
    does not claim to be external at all."""
    with conn.cursor() as cur:
        with pytest.raises(errors.CheckViolation,
                           match="external_label_sets_cite_their_source"):
            cur.execute(
                "insert into label_sets (name, target, protocol_note, origin) "
                "values ('tthq', 'ball_position', 'published', 'external')"
            )


# ------------------------------------------------------------ claim gates

def test_claim_gates_are_seeded(conn):
    with conn.cursor() as cur:
        cur.execute("select metric, min_n from claim_gates order by metric")
        rows = dict(cur.fetchall())
    assert rows == {
        "ball_detection_rate": 500,
        "bounce_placement_rate": 150,
        "rally_boundary_precision": 100,
        "rally_boundary_recall": 100,
        "stroke_side_accuracy": 200,
    }


def test_every_gate_records_a_rationale(conn):
    """A threshold with no stated reason is a threshold someone can move."""
    with conn.cursor() as cur:
        cur.execute("select count(*) from claim_gates where rationale = ''")
        assert cur.fetchone()[0] == 0


# ------------------------------------------------------------ videos

def test_a_source_cannot_be_registered_twice(conn):
    """fetch.py --register relies on this to be safely re-runnable."""
    owner = make_user(conn)
    make_video(conn, owner, "01")
    with conn.cursor() as cur:
        with pytest.raises(errors.UniqueViolation):
            cur.execute(
                "insert into videos (source_kind, source_ref) values ('tthq', '01')"
            )


def test_in_tthq_split_no_longer_accepts_test(conn):
    """The column is a contamination guard at video grain. Calling a video
    `test` implies it holds only test frames, and videos 01, 03 and 10 hold
    both val and test frames. Frame grain lives in frame_sets."""
    with conn.cursor() as cur:
        with pytest.raises(errors.CheckViolation):
            cur.execute(
                "insert into videos (source_kind, source_ref, in_tthq_split) "
                "values ('tthq', 'x', 'test')"
            )


# ------------------------------------------------------------ the real split, end to end

@pytest.mark.skipif(
    not os.environ.get("TTHQ_ANN_DIR"),
    reason="TTHQ_ANN_DIR is not set, so the annotation archive is unavailable",
)
def test_the_743_frame_test_split_round_trips_through_the_database(conn):
    """The requirement in one test: the exact frames the reproduction scored,
    stored, frozen, and pointed at by the number it produced."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from tthq_split import build_split

    samples = build_split("test", use_invisible=False)
    owner = make_user(conn)
    videos = {ref: make_video(conn, owner, ref) for ref in ("01", "03", "10")}

    with conn.cursor() as cur:
        cur.execute(
            "insert into frame_sets (name, purpose, ground_truth, recipe) "
            "values ('tthq_balldetection_test_v1', 'reproduction', "
            "'TTHQ ball centre annotations', "
            "'{\"shuffle\": \"RandomState(0)\", \"use_invisible\": false}') returning id"
        )
        fs = cur.fetchone()[0]
        cur.executemany(
            "insert into frame_set_members values (%s, %s, %s)",
            [(fs, videos[f"{s.video:02d}"], s.frame) for s in samples],
        )
        cur.execute("select freeze_frame_set(%s)", (fs,))
        cur.execute("select frame_count, digest from frame_sets where id = %s", (fs,))
        count, digest = cur.fetchone()

        assert count == 743
        assert digest == digest_of(
            Member(f"{s.video:02d}", s.frame) for s in samples
        )

        # The measured PCK at 2 px from REPRO-RESULTS.md, with both denominators.
        cur.execute(
            """
            insert into eval_runs (frame_set_id, metric, numerator, denominator,
                                   eligible_n, point_est, ci_low, ci_high,
                                   published_ref)
            values (%s, 'pck_2px', 556, 743, 743, 0.7483, 0.7159, 0.7782, 0.750)
            returning id
            """,
            (fs,),
        )
        assert cur.fetchone()[0]
