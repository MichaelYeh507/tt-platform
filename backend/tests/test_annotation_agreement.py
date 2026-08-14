"""The three way comparison that says whether the labeler or the model moved.

Phase 4 found the segmenter's boundaries displaced from the frozen labels. A
displacement between two annotations says nothing on its own about which one
moved, and this script is what separates the two by bringing in a third
annotation nobody here produced.

The properties worth pinning are the sign convention, which decides the reading,
and the window, which decides whether the offsets are censored. Both are silent
failures: a flipped sign inverts the conclusion and a narrow window pulls every
median toward zero without anything looking wrong.

The database tests execute the loader's query against the real migrations rather
than describing it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import annotation_agreement as aa  # noqa: E402

from src.eval import phase4  # noqa: E402
from src.eval.harness import Boundary  # noqa: E402
from tests.conftest import make_user, requires_db  # noqa: E402


def b(frame: int, kind: str = "start", source: str = "01") -> Boundary:
    return Boundary(source_ref=source, frame_idx=frame, kind=kind)


# ---------------------------------------------------------------------------
# The sign convention, which is the whole reading
# ---------------------------------------------------------------------------


def test_a_later_other_gives_a_positive_offset():
    """`other` minus `reference`. Getting this backwards inverts every
    conclusion in the analysis while every number keeps its magnitude."""
    assert aa.offsets_between([b(1000)], [b(1015)], 250, "start") == [15]


def test_an_earlier_other_gives_a_negative_offset():
    assert aa.offsets_between([b(1000)], [b(985)], 250, "start") == [-15]


def test_the_comparison_is_per_kind():
    reference = [b(1000, "start"), b(2000, "end")]
    other = [b(1010, "start"), b(2030, "end")]
    assert aa.offsets_between(reference, other, 250, "start") == [10]
    assert aa.offsets_between(reference, other, 250, "end") == [30]


def test_one_source_can_be_singled_out():
    reference = [b(1000, source="01"), b(1000, source="03")]
    other = [b(1010, source="01"), b(1040, source="03")]
    assert aa.offsets_between(reference, other, 250, "start", "01") == [10]
    assert aa.offsets_between(reference, other, 250, "start", "03") == [40]


def test_a_source_the_other_side_never_annotated_returns_nothing():
    """TTHQ covers three of the five sources. The honest answer for the other
    two is no overlap, not a zero."""
    assert aa.offsets_between([b(1000, source="301")], [], 250, "start") == []
    assert aa.offsets_between([], [b(1000)], 250, "start") == []


# ---------------------------------------------------------------------------
# The window, which decides whether the medians are censored
# ---------------------------------------------------------------------------


def test_the_default_window_is_far_wider_than_the_seeded_tolerance():
    """The point of this script is an **uncensored** offset.

    Phase 4's seeded tolerance is 30 frames at 50 fps. Pairing at that width
    here would clip the distribution at the tolerance and pull every median
    toward zero, which is exactly the artifact the analysis exists to remove.
    """
    assert aa.DEFAULT_WINDOW >= 200


def test_an_offset_past_the_seeded_tolerance_is_still_reported():
    """The behaviour the wide window buys, stated as a case.

    A boundary 46 frames out is beyond Phase 4's tolerance and would be a miss
    there. Here it has to appear, because a displacement larger than the
    tolerance is the finding rather than a non observation.
    """
    assert aa.offsets_between([b(1000)], [b(954)], aa.DEFAULT_WINDOW, "start") == [-46]


def test_the_window_still_bounds_the_pairing():
    """Wide is not unbounded. Two boundaries a thousand frames apart are not
    the same event under any reading."""
    assert aa.offsets_between([b(1000)], [b(2500)], 250, "start") == []


# ---------------------------------------------------------------------------
# The loader, executed against the real schema
# ---------------------------------------------------------------------------


@pytest.fixture
def small_extents(monkeypatch):
    monkeypatch.setattr(
        phase4, "EXAMINED_EXTENTS", {"01": (1000, 2000), "03": (0, 500)}
    )
    monkeypatch.setattr(
        aa, "EXAMINED_EXTENTS", {"01": (1000, 2000), "03": (0, 500)}
    )


def _external_set(conn, owner, name="TTHQ boundaries"):
    with conn.cursor() as cur:
        cur.execute(
            "insert into label_sets (name, target, protocol_note, origin, "
            "source_ref, created_by) values (%s, 'rally_boundary', "
            "'their annotation', 'external', 'TTHQ', %s) returning id",
            (name, owner),
        )
        return cur.fetchone()[0]


def _label(conn, label_set_id, video_id, frame_idx, kind):
    with conn.cursor() as cur:
        cur.execute(
            "insert into labels (label_set_id, video_id, frame_idx, payload) "
            "values (%s, %s, %s, %s)",
            (label_set_id, video_id, frame_idx, json.dumps({"kind": kind})),
        )


def _video(conn, owner, source_ref, fps):
    with conn.cursor() as cur:
        cur.execute(
            "insert into videos (source_kind, source_ref, created_by, "
            "in_tthq_split, fps) values ('tthq', %s, %s, 'holdout', %s) returning id",
            (source_ref, owner, fps),
        )
        return cur.fetchone()[0]


@requires_db
def test_the_loader_runs_its_query_against_the_real_schema(conn, small_extents):
    owner = make_user(conn)
    video = _video(conn, owner, "01", 50)
    external = _external_set(conn, owner)
    _label(conn, external, video, 1100, "start")
    _label(conn, external, video, 1300, "end")

    boundaries = aa.load_external_boundaries(conn)
    assert {(x.frame_idx, x.kind) for x in boundaries} == {
        (1100, "start"), (1300, "end")
    }


@requires_db
def test_a_source_with_no_recorded_extent_is_left_out(conn, small_extents):
    """TTHQ annotates footage outside the examined extents. Those boundaries
    have no place in a comparison scoped to what a human watched."""
    owner = make_user(conn)
    inside = _video(conn, owner, "01", 50)
    outside = _video(conn, owner, "10", 50)
    external = _external_set(conn, owner)
    _label(conn, external, inside, 1100, "start")
    _label(conn, external, outside, 8000, "start")

    boundaries = aa.load_external_boundaries(conn)
    assert [x.source_ref for x in boundaries] == ["01"]


@requires_db
def test_no_external_set_refuses_rather_than_comparing_nothing(conn, small_extents):
    with pytest.raises(RuntimeError, match="0 external"):
        aa.load_external_boundaries(conn)


@requires_db
def test_two_external_sets_refuse_rather_than_picking_one(conn, small_extents):
    """Two external annotations are two different answers to "who else marked
    this", and choosing one silently makes the comparison unreproducible."""
    owner = make_user(conn)
    video = _video(conn, owner, "01", 50)
    first = _external_set(conn, owner, "TTHQ boundaries")
    second = _external_set(conn, owner, "someone else")
    _label(conn, first, video, 1100, "start")
    _label(conn, second, video, 1105, "start")

    with pytest.raises(RuntimeError, match="2 external"):
        aa.load_external_boundaries(conn)


@requires_db
def test_an_external_set_with_nothing_usable_refuses(conn, small_extents):
    owner = make_user(conn)
    outside = _video(conn, owner, "10", 50)
    external = _external_set(conn, owner)
    _label(conn, external, outside, 8000, "start")

    with pytest.raises(RuntimeError, match="no usable boundaries"):
        aa.load_external_boundaries(conn)
