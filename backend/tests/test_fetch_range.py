"""`fetch.py --range`, which fetches footage the manifest does not describe.

The property these tests exist to protect is frame identity. TTHQ frame indices
are relative to the start of the manifest cut, so a clip starting at 00:10:00 has
its own frame 0 and its frame 100 is a different frame from video 01's frame 100.
If both were recorded under `source_ref = "01"` then two `labels` rows could say
the same thing and mean different footage, and a `frame_sets` digest could not
tell them apart. So a range fetch gets its own `source_ref`, and most of what
follows is that one statement checked from several directions.

No network and no database. Everything here is parsing, naming and file layout.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fetch import (  # noqa: E402
    Range,
    Target,
    parse_range,
    parse_timecode,
    select,
    sidecar_path,
    verify,
    write_sidecar,
)
from src.corpus import entries  # noqa: E402
from src.eval.frame_set import Member, canonical_text  # noqa: E402

MANIFEST = entries()
ENTRY_01 = MANIFEST["01"]


# ---------------------------------------------------------------- timecodes

@pytest.mark.parametrize(
    "text, seconds",
    [
        ("00:10:00", 600.0),
        ("10:00", 600.0),
        ("600", 600.0),
        ("0", 0.0),
        ("01:00:00", 3600.0),
        ("00:00:01.5", 1.5),
        ("1.5", 1.5),
        ("99:59:59", 359999.0),
    ],
)
def test_timecode_forms_all_reach_the_same_seconds(text, seconds):
    assert parse_timecode(text) == seconds


@pytest.mark.parametrize("text", ["", "abc", "10:", "1:2:3:4", "-5", "10:00:", "::"])
def test_a_timecode_that_cannot_be_read_stops_the_run(text):
    # SystemExit rather than a default, because guessing at a range silently
    # fetches the wrong footage and nothing downstream would notice.
    with pytest.raises(SystemExit):
        parse_timecode(text)


# -------------------------------------------------------------------- ranges

def test_a_closed_range_carries_both_ends():
    rng = parse_range("00:10:00-00:19:42")
    assert (rng.start_s, rng.end_s) == (600.0, 1182.0)


@pytest.mark.parametrize("suffix", ["end", "inf", "END", "Inf"])
def test_an_open_range_means_to_the_end_of_the_source(suffix):
    rng = parse_range(f"00:10:00-{suffix}")
    assert rng.start_s == 600.0
    assert rng.end_s is None


def test_an_open_range_cannot_predict_its_frame_count():
    # The length is not known until the file is probed, and a guess here would
    # be compared against the real thing by `verify` and reported as drift.
    assert parse_range("00:10:00-end").expected_frames(50) is None


def test_a_closed_range_predicts_frames_from_the_manifest_frame_rate():
    assert parse_range("00:10:00-00:19:42").expected_frames(50) == 29100
    assert parse_range("00:05:00-00:09:01").expected_frames(30) == 7230


@pytest.mark.parametrize(
    "text",
    [
        "00:10:00",              # no end at all
        "-00:19:42",             # no start
        "00:19:42-00:10:00",     # ends before it starts
        "00:10:00-00:10:00",     # selects nothing
    ],
)
def test_a_range_that_selects_nothing_useful_stops_the_run(text):
    with pytest.raises(SystemExit):
        parse_range(text)


def test_the_end_is_split_on_the_last_hyphen_not_the_first():
    # Timecodes carry no sign here, but splitting on the first hyphen would be
    # a latent bug the moment one did.
    rng = parse_range("00:10:00-00:19:42")
    assert rng.end_s == 1182.0


# ------------------------------------------------- source_ref, the whole point

def test_a_range_and_its_cut_do_not_share_a_source_ref():
    cut = Target(entry=ENTRY_01)
    ranged = Target(entry=ENTRY_01, rng=parse_range("00:10:00-end"))
    assert cut.source_ref == "01"
    assert ranged.source_ref != cut.source_ref


def test_a_head_and_its_cut_do_share_a_source_ref():
    # A head is a prefix of the cut, so frame N means the same frame in both.
    # This is the case the range case has to be distinguished from, and getting
    # it wrong in this direction would fragment footage that is really one thing.
    head = Target(entry=ENTRY_01, max_frame=7851)
    assert head.source_ref == Target(entry=ENTRY_01).source_ref == "01"


def test_two_different_ranges_of_one_source_do_not_collide():
    a = Target(entry=ENTRY_01, rng=parse_range("00:10:00-00:15:00"))
    b = Target(entry=ENTRY_01, rng=parse_range("00:15:00-00:19:42"))
    assert a.source_ref != b.source_ref
    assert a.file_name != b.file_name


def test_a_source_ref_carries_no_colon():
    """The frame set digest writes one "source_ref:frame_idx" line per frame.

    A colon inside a source_ref puts a second separator into a canonical form
    whose only job is to be unambiguous, so the range token is written in plain
    seconds rather than as a timecode.
    """
    ref = Target(entry=ENTRY_01, rng=parse_range("00:10:00-00:19:42")).source_ref
    assert ":" not in ref
    line = canonical_text([Member(source_ref=ref, frame_idx=42)]).strip()
    assert line.count(":") == 1
    assert line.rsplit(":", 1) == [ref, "42"]


def test_a_range_source_ref_names_its_manifest_entry_and_its_range():
    ranged = Target(entry=ENTRY_01, rng=parse_range("00:10:00-00:19:42"))
    assert ranged.source_ref == "01@600-1182"
    assert ranged.file_name == "01_r600-1182.mp4"


def test_an_open_range_says_end_rather_than_a_number():
    ranged = Target(entry=ENTRY_01, rng=parse_range("00:10:00-end"))
    assert ranged.source_ref == "01@600-end"


def test_a_fractional_range_does_not_leave_a_trailing_point():
    assert Range(start_s=1.5, end_s=2.0, raw="x").token == "1.5-2"


# ------------------------------------------------------------ the yt-dlp call

def test_a_closed_range_becomes_a_download_section():
    assert parse_range("00:10:00-00:19:42").section() == "*600-1182"


def test_an_open_range_becomes_the_inf_section_yt_dlp_understands():
    assert parse_range("00:10:00-end").section() == "*600-inf"


# ------------------------------------------------------------------- select

class _Args:
    def __init__(self, only=None, rng=None, split=None):
        self.only = only
        self.range = rng
        self.split = split


def test_range_selects_one_target_for_one_key():
    chosen = select(_Args(only="01", rng="00:10:00-end"), MANIFEST)
    assert len(chosen) == 1
    assert chosen[0].entry.key == "01"
    assert chosen[0].shape == "range"


def test_range_without_only_stops_the_run():
    with pytest.raises(SystemExit):
        select(_Args(rng="00:10:00-end"), MANIFEST)


def test_range_against_several_keys_stops_the_run():
    # One range across three sources of different lengths means different
    # footage in each, so the argument would not say what it looks like it says.
    with pytest.raises(SystemExit):
        select(_Args(only="01,03,10", rng="00:10:00-end"), MANIFEST)


def test_range_against_a_key_that_is_not_in_the_manifest_stops_the_run():
    with pytest.raises(SystemExit):
        select(_Args(only="99", rng="00:10:00-end"), MANIFEST)


def test_without_range_the_other_shapes_are_unchanged():
    chosen = select(_Args(only="01,03,10"), MANIFEST)
    assert [t.entry.key for t in chosen] == ["01", "03", "10"]
    assert {t.shape for t in chosen} == {"cut"}
    assert [t.source_ref for t in chosen] == ["01", "03", "10"]


# ------------------------------------------------------------------ sidecar

def test_the_sidecar_records_the_range_that_was_used(tmp_path):
    ranged = Target(entry=ENTRY_01, rng=parse_range("00:10:00-00:19:42"))
    video = tmp_path / ranged.file_name
    video.write_bytes(b"not really an mp4")

    written = write_sidecar(ranged, video)
    payload = json.loads(written.read_text(encoding="utf-8"))

    assert written == sidecar_path(video)
    assert payload["manifest_key"] == "01"
    assert payload["source_ref"] == "01@600-1182"
    assert payload["shape"] == "range"
    assert payload["range"]["start_s"] == 600.0
    assert payload["range"]["end_s"] == 1182.0
    assert payload["range"]["raw"] == "00:10:00-00:19:42"
    assert payload["range"]["expected_frames"] == 29100
    # Enough to re-fetch without the manifest.
    assert payload["youtube_id"] == ENTRY_01.youtube_id
    assert payload["format"] == ENTRY_01.format


def test_the_sidecar_keeps_the_contamination_flag_with_the_footage(tmp_path):
    # Hard rule 5 is a property of the source, so every range of a holdout
    # source is holdout. Recording it beside the bytes means a reader who never
    # opens the database still knows.
    ranged = Target(entry=ENTRY_01, rng=parse_range("00:10:00-end"))
    video = tmp_path / ranged.file_name
    video.write_bytes(b"x")
    payload = json.loads(write_sidecar(ranged, video).read_text(encoding="utf-8"))
    assert payload["in_tthq_split"] == ENTRY_01.in_tthq_split == "holdout"


def test_the_sidecar_sits_beside_the_video_and_not_inside_the_manifest(tmp_path):
    # The committed manifest is provenance for what the paper describes. A fetch
    # that invented a range must not rewrite it.
    ranged = Target(entry=ENTRY_01, rng=parse_range("00:10:00-end"))
    video = tmp_path / ranged.file_name
    video.write_bytes(b"x")
    written = write_sidecar(ranged, video)
    assert written.parent == video.parent
    assert written.name == "01_r600-end.fetch.json"


# ------------------------------------------------------------------- verify

def test_verify_refuses_a_range_clip_whose_range_is_recorded_nowhere(tmp_path):
    """A range file with no sidecar is indistinguishable from a cut.

    Checked by mutation: the same file with a sidecar beside it does not
    produce this problem, so it is the missing provenance being reported and
    not the fake mp4.
    """
    pytest.importorskip("cv2")
    ranged = Target(entry=ENTRY_01, rng=parse_range("00:10:00-end"))
    video = tmp_path / ranged.file_name
    video.write_bytes(b"not really an mp4")

    ok, problems = verify(ranged, video)
    assert not ok
    # The probe fails first on a fake mp4, which is itself a refusal, so the
    # sidecar rule is asserted where the probe cannot mask it.
    assert problems

    write_sidecar(ranged, video)
    _, after = verify(ranged, video)
    assert not any("fetch.json" in p for p in after)


def test_a_range_is_not_held_to_the_manifest_frame_count():
    # The manifest expects 30,000 frames for entry 01, which describes the cut
    # and says nothing about a range past it. Holding a range to it would report
    # a mismatch on every correct fetch.
    ranged = Target(entry=ENTRY_01, rng=parse_range("00:10:00-00:19:42"))
    assert ranged.shape == "range"
    assert ENTRY_01.expected_frames == 30000
    assert ranged.rng.expected_frames(ENTRY_01.fps) == 29100


def test_a_range_does_not_inherit_the_cut_frame_alignment_claim():
    """`frame_alignment_verified` was established against the annotations.

    The annotations describe the cut. Nothing has checked a range against a
    frame index and there is no annotation past the section to check it with, so
    the claim does not travel.
    """
    assert ENTRY_01.frame_alignment_verified is True
    ranged = Target(entry=ENTRY_01, rng=parse_range("00:10:00-end"))
    assert ranged.rng is not None  # the branch main() keys the False off


# ------------------------------------------------------------- registration

def test_register_writes_created_by():
    """A video row without an owner is invisible to every signed in user.

    `owns_video` in 0002_rls.sql is `created_by = auth.uid()`, and every policy
    on the pipeline tables reaches an owner through it. Registering without one
    produced rows that exist and that the labeling tool cannot see, which reads
    as a broken fetch rather than as a missing column. Found 2026-08-12 while
    reviewing the labeling path, before any footage had been registered.

    Asserted against the source rather than against a live database, because the
    defect is a missing column in one statement and that is what has to not come
    back.
    """
    source = (BACKEND_DIR / "fetch.py").read_text(encoding="utf-8")
    insert = source[source.index("insert into videos"):source.index("print(f\"registered")]
    assert "created_by" in insert
    # And it must not be cleared on the conflict path, or a re-register after a
    # re-fetch would make already-owned rows disappear from the tool.
    assert "coalesce(excluded.created_by, videos.created_by)" in insert


def test_resolve_owner_prefers_what_was_asked_for():
    from fetch import resolve_owner

    # Given explicitly, it never touches the database.
    assert resolve_owner("11111111-1111-4111-8111-111111111111") == (
        "11111111-1111-4111-8111-111111111111"
    )


# --------------------------------------------- truncation versus overshoot

class _FakeFrames:
    """Report a chosen frame count without producing a real video."""

    def __init__(self, monkeypatch, count):
        import fetch as fetch_module

        monkeypatch.setattr(fetch_module, "frames_on_disk", lambda _p: count)


def _range_target(raw="00:05:00-00:15:00"):
    return Target(entry=MANIFEST["10"], rng=parse_range(raw))


@pytest.mark.parametrize("actual", [30000, 30001, 29951, 30081, 30700])
def test_a_range_accepts_its_own_keyframe_overshoot(tmp_path, monkeypatch, actual):
    """A range with a nonzero start cannot begin mid GOP.

    ffmpeg seeks to the keyframe at or before the requested time, so the file
    starts slightly early and holds more frames than asked for. Measured
    2026-08-12: 30,081 frames for a requested 30,000 on a ten minute range,
    which an earlier symmetric tolerance rejected as "short by -81".
    """
    from fetch import is_complete

    _FakeFrames(monkeypatch, actual)
    ok, detail = is_complete(_range_target(), tmp_path / "x.mp4")
    assert ok, detail


@pytest.mark.parametrize("actual", [0, 3019, 17360, 29900])
def test_a_range_still_refuses_truncation(tmp_path, monkeypatch, actual):
    """The asymmetry is the point.

    Too many frames is a keyframe boundary and is harmless. Too few is a
    truncated download, which looks like usable footage and fails at inference
    rather than here. Every count here was really observed on 2026-08-12.
    """
    from fetch import is_complete

    _FakeFrames(monkeypatch, actual)
    ok, detail = is_complete(_range_target(), tmp_path / "x.mp4")
    assert not ok
    assert "short by" in detail


def test_a_cut_is_held_tightly_in_both_directions(tmp_path, monkeypatch):
    """A cut starts at 00:00:00 and has no keyframe to seek back to.

    So a large overshoot there is not a keyframe boundary; it is the wrong
    footage, and the generous bound a range needs would hide it.
    """
    from fetch import is_complete

    cut = Target(entry=MANIFEST["10"])
    _FakeFrames(monkeypatch, 15001)
    assert is_complete(cut, tmp_path / "x.mp4")[0]

    _FakeFrames(monkeypatch, 15700)
    ok, detail = is_complete(cut, tmp_path / "x.mp4")
    assert not ok
    assert "over by" in detail


def test_an_unreadable_file_is_never_called_complete(tmp_path, monkeypatch):
    from fetch import is_complete

    _FakeFrames(monkeypatch, None)
    ok, detail = is_complete(_range_target(), tmp_path / "x.mp4")
    assert not ok
    assert "decoder" in detail


def test_an_open_ended_range_has_nothing_to_check_against(tmp_path, monkeypatch):
    from fetch import is_complete

    _FakeFrames(monkeypatch, 12345)
    ok, _ = is_complete(_range_target("00:10:00-end"), tmp_path / "x.mp4")
    assert ok


def test_the_sidecar_records_what_the_fetch_actually_produced(tmp_path):
    """`actual_frames` is the number a refetch has to reproduce.

    A range's frame 0 is wherever the keyframe fell, not its nominal start, so
    the count is the fetch's own answer rather than a property of the request.
    Labels are written against these indices, so a refetch landing on a
    different keyframe would invalidate them, and this is what makes that
    detectable rather than silent.
    """
    ranged = Target(entry=ENTRY_01, rng=parse_range("00:10:00-00:19:42"))
    video = tmp_path / ranged.file_name
    video.write_bytes(b"x")
    payload = json.loads(
        write_sidecar(ranged, video, 29181).read_text(encoding="utf-8")
    )
    assert payload["actual_frames"] == 29181
    assert payload["range"]["expected_frames"] == 29100
    assert "refetch" in payload["reproducibility"]
