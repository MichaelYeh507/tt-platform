"""Row level security, tested as an attacker would meet it.

Two claims are being defended.

One: a signed-in user cannot read another user's rows. Not "the API does not
return them", which is a claim about application code, but "the database does not
return them", which holds no matter what a route forgets to filter.

Two: nothing holding a browser session can write eval_runs. That is the reason
the evidence page means anything. If a number can be edited from the UI then the
denominator next to it is decoration.

Both roles have full table grants (migration 0002), so a refusal here is RLS
refusing, not a missing GRANT. Skips entirely without TEST_DATABASE_URL.
"""

from __future__ import annotations

import pytest
from psycopg import errors

from tests.conftest import (  # noqa: F401
    as_anon,
    as_service_role,
    as_user,
    make_frozen_frame_set,
    make_user,
    make_video,
    requires_db,
    switch_role,
)

pytestmark = requires_db


# ------------------------------------------------------------ cross user reads

def test_a_user_reads_their_own_video(conn):
    owner = make_user(conn)
    make_video(conn, owner, "01")
    with as_user(conn, owner) as cur:
        cur.execute("select count(*) from videos")
        assert cur.fetchone()[0] == 1


def test_a_user_cannot_read_another_users_video(conn):
    owner = make_user(conn)
    intruder = make_user(conn)
    make_video(conn, owner, "01")
    with as_user(conn, intruder) as cur:
        cur.execute("select count(*) from videos")
        assert cur.fetchone()[0] == 0


def test_a_user_cannot_read_another_users_video_by_naming_its_id(conn):
    """Selecting by primary key is the case a filter-in-the-route approach
    misses, so it is asserted separately rather than assumed to follow."""
    owner = make_user(conn)
    intruder = make_user(conn)
    video = make_video(conn, owner, "01")
    with as_user(conn, intruder) as cur:
        cur.execute("select count(*) from videos where id = %s", (video,))
        assert cur.fetchone()[0] == 0


def test_a_user_cannot_read_another_users_matches(conn):
    owner = make_user(conn)
    intruder = make_user(conn)
    with conn.cursor() as cur:
        cur.execute(
            "insert into matches (title, created_by) values ('m', %s)", (owner,)
        )
    with as_user(conn, intruder) as cur:
        cur.execute("select count(*) from matches")
        assert cur.fetchone()[0] == 0


def test_a_user_cannot_read_another_users_labels(conn):
    """Labels are reached through their label set, so this exercises the
    ownership hop rather than a created_by column."""
    owner = make_user(conn)
    intruder = make_user(conn)
    video = make_video(conn, owner, "01")
    with conn.cursor() as cur:
        cur.execute(
            "insert into label_sets (name, target, protocol_note, created_by) "
            "values ('s', 'rally_boundary', 'note', %s) returning id",
            (owner,),
        )
        label_set = cur.fetchone()[0]
        cur.execute(
            "insert into labels (label_set_id, video_id, frame_idx, payload) "
            "values (%s, %s, 1, '{}')",
            (label_set, video),
        )
    with as_user(conn, intruder) as cur:
        cur.execute("select count(*) from labels")
        assert cur.fetchone()[0] == 0
    with as_user(conn, owner) as cur:
        cur.execute("select count(*) from labels")
        assert cur.fetchone()[0] == 1


def test_a_user_cannot_read_another_users_detections(conn):
    """Two hops: detection to job to video."""
    owner = make_user(conn)
    intruder = make_user(conn)
    video = make_video(conn, owner, "01")
    with conn.cursor() as cur:
        cur.execute(
            "insert into jobs (video_id, kind) values (%s, 'detect') returning id",
            (video,),
        )
        job = cur.fetchone()[0]
        cur.execute(
            "insert into detections (job_id, frame_idx, x_px, y_px) "
            "values (%s, 1, 100, 200)",
            (job,),
        )
    with as_user(conn, intruder) as cur:
        cur.execute("select count(*) from detections")
        assert cur.fetchone()[0] == 0
    with as_user(conn, owner) as cur:
        cur.execute("select count(*) from detections")
        assert cur.fetchone()[0] == 1


def test_a_user_cannot_write_a_video_owned_by_someone_else(conn):
    """The WITH CHECK half. Without it a user could insert rows attributed to
    another profile, which reads back as that profile's data."""
    owner = make_user(conn)
    intruder = make_user(conn)
    with as_user(conn, intruder) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute(
                "insert into videos (source_kind, source_ref, created_by) "
                "values ('tthq', '99', %s)",
                (owner,),
            )


def test_an_anonymous_session_reads_nothing(conn):
    owner = make_user(conn)
    make_video(conn, owner, "01")
    with as_anon(conn) as cur:
        cur.execute("select count(*) from videos")
        assert cur.fetchone()[0] == 0


# ------------------------------------------------------------ eval_runs is not writable

@pytest.fixture
def frozen_set(conn):
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    return owner, make_frozen_frame_set(conn, video, range(10))


@pytest.fixture
def open_set(conn):
    """A frame set with members and no freeze.

    For tests about RLS on frame_set_members. A frozen set makes the
    immutability trigger fire before the policy is consulted, so a test using
    one cannot tell the two apart.
    """
    owner = make_user(conn)
    video = make_video(conn, owner, "01")
    with conn.cursor() as cur:
        cur.execute(
            "insert into frame_sets (name, purpose, ground_truth, recipe) "
            "values ('open', 'reproduction', 'test fixture', '{}') returning id"
        )
        frame_set_id = cur.fetchone()[0]
        cur.executemany(
            "insert into frame_set_members (frame_set_id, video_id, frame_idx) "
            "values (%s, %s, %s)",
            [(frame_set_id, video, f) for f in range(10)],
        )
    return owner, frame_set_id, video


def test_an_authenticated_user_cannot_insert_an_eval_run(conn, frozen_set):
    owner, fs = frozen_set
    with as_user(conn, owner) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute(
                "insert into eval_runs (frame_set_id, metric, numerator, "
                "denominator, point_est) values (%s, 'recall', 10, 10, 1.0)",
                (fs,),
            )


def test_an_anonymous_session_cannot_insert_an_eval_run(conn, frozen_set):
    _, fs = frozen_set
    with as_anon(conn) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute(
                "insert into eval_runs (frame_set_id, metric, numerator, "
                "denominator, point_est) values (%s, 'recall', 10, 10, 1.0)",
                (fs,),
            )


def test_an_authenticated_user_cannot_edit_a_number(conn, frozen_set):
    """The one that matters. Reading a number is fine; changing it is not.

    Written so that a zero row update cannot be confused with an absent row.
    RLS filters an UPDATE's USING clause silently, so `rowcount == 0` on its own
    says only that nothing matched, which is equally true if the row was never
    written. The row goes in as service role and is re-read as service role,
    which sees rows regardless of policy, so the assertion is that the value is
    still 0.7 and not that it is merely invisible to the user who tried.
    """
    owner, fs = frozen_set
    with conn.cursor() as cur:
        cur.execute("begin")
        try:
            switch_role(cur, "service_role")
            cur.execute(
                "insert into eval_runs (frame_set_id, metric, numerator, "
                "denominator, point_est) "
                "values (%s, 'rally_boundary_recall', 7, 10, 0.7)",
                (fs,),
            )
            cur.execute("select count(*) from eval_runs")
            assert cur.fetchone()[0] == 1, "setup failed; the rest would be vacuous"

            switch_role(cur, "authenticated", owner)
            cur.execute("update eval_runs set point_est = 0.99")
            assert cur.rowcount == 0  # no UPDATE policy, so no row is visible

            switch_role(cur, "service_role")
            cur.execute("select point_est from eval_runs")
            assert float(cur.fetchone()[0]) == 0.7
        finally:
            cur.execute("rollback")


def test_an_authenticated_user_cannot_delete_a_number(conn, frozen_set):
    """Same shape as the edit test, and for the same reason."""
    owner, fs = frozen_set
    with conn.cursor() as cur:
        cur.execute("begin")
        try:
            switch_role(cur, "service_role")
            cur.execute(
                "insert into eval_runs (frame_set_id, metric, numerator, "
                "denominator, point_est) "
                "values (%s, 'rally_boundary_recall', 7, 10, 0.7)",
                (fs,),
            )
            cur.execute("select count(*) from eval_runs")
            assert cur.fetchone()[0] == 1, "setup failed; the rest would be vacuous"

            switch_role(cur, "authenticated", owner)
            cur.execute("delete from eval_runs")
            assert cur.rowcount == 0

            switch_role(cur, "service_role")
            cur.execute("select count(*) from eval_runs")
            assert cur.fetchone()[0] == 1
        finally:
            cur.execute("rollback")


def test_any_signed_in_user_can_read_every_number(conn, frozen_set):
    """Evidence is shared. A number produced by one analyst is readable by all,
    which is what the evidence page needs and what makes it checkable."""
    _, fs = frozen_set
    stranger = make_user(conn)
    with conn.cursor() as cur:
        cur.execute(
            "insert into eval_runs (frame_set_id, metric, numerator, denominator, "
            "point_est) values (%s, 'rally_boundary_recall', 7, 10, 0.7)",
            (fs,),
        )
    with as_user(conn, stranger) as cur:
        cur.execute("select count(*) from eval_runs")
        assert cur.fetchone()[0] == 1


def test_the_harness_can_write_numbers(conn, frozen_set):
    """The other half of the claim: the service role is not merely allowed, it
    is the only writer."""
    _, fs = frozen_set
    with as_service_role(conn) as cur:
        cur.execute(
            "insert into eval_runs (frame_set_id, metric, numerator, denominator, "
            "point_est) values (%s, 'rally_boundary_recall', 7, 10, 0.7) returning id",
            (fs,),
        )
        assert cur.fetchone()[0]


def test_claim_gates_are_readable_and_not_writable(conn):
    """A threshold a user can move is not a threshold. Hard rule 3."""
    owner = make_user(conn)
    with as_user(conn, owner) as cur:
        cur.execute("select count(*) from claim_gates")
        assert cur.fetchone()[0] == 5
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute(
                "insert into claim_gates values ('made_up', 1, 'because')"
            )
    with conn.cursor() as cur:
        cur.execute("select min_n from claim_gates where metric = 'stroke_side_accuracy'")
        before = cur.fetchone()[0]
    assert before == 200, "the seeded value moved; hard rule 3 says it must not"

    with as_user(conn, owner) as cur:
        cur.execute("update claim_gates set min_n = 1")
        assert cur.rowcount == 0

    # The zero above means nothing on its own: an update that matches no rows
    # and an update against an empty table are indistinguishable by rowcount.
    # Read the threshold back outside the policy and assert it did not move.
    with conn.cursor() as cur:
        cur.execute("select min_n from claim_gates where metric = 'stroke_side_accuracy'")
        assert cur.fetchone()[0] == before


def test_frame_sets_are_readable_and_not_writable(conn, frozen_set):
    """A frame set the UI could edit would let someone change what a number was
    computed over without touching the number."""
    owner, _ = frozen_set
    with as_user(conn, owner) as cur:
        cur.execute("select count(*) from frame_sets")
        assert cur.fetchone()[0] == 1
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute(
                "insert into frame_sets (name, purpose, ground_truth) "
                "values ('mine', 'evaluation', 'invented')"
            )


def test_frame_set_members_are_readable_and_not_writable(conn, open_set):
    """RLS is what refuses the write, and this proves it is RLS.

    Deliberately an unfrozen set. With a frozen one,
    `frame_set_members_are_immutable_after_freeze` raises first, because BEFORE
    ROW triggers run ahead of the RLS WITH CHECK, and the test would pass on a
    mechanism it is not describing. Freezing is covered separately by the
    immutability tests; this one is about there being no insert policy.
    """
    owner, fs, video = open_set
    with as_user(conn, owner) as cur:
        cur.execute("select count(*) from frame_set_members")
        assert cur.fetchone()[0] == 10
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute(
                "insert into frame_set_members values (%s, %s, 999)", (fs, video)
            )
