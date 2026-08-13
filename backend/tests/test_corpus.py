"""The committed manifest is the only provenance there is.

No media is committed, so if the manifest is wrong there is nothing to fall back
on and a rebuilt corpus is silently different footage. These tests check it
against the two things that can contradict it: the upstream loader's own video
name lists, and the annotation archive on disk.

The contamination guard gets its own test here as well as in the database. Hard
rule 5 is a claim about which footage may be evaluated, and it should fail at the
manifest rather than at insert time.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from src.corpus import entries, entry_for_video, load_manifest, resolve

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

from tthq_split import ADDITIONAL_VIDEO_NAMES, VAL_TEST_VIDS, VIDEO_NAMES  # noqa: E402

MANIFEST = entries()


def test_the_manifest_lists_every_video_list_entry():
    """20, and still 20 after this project added footage of its own.

    The count is a tripwire: video_list.txt names exactly 20 sources and the
    manifest is the only committed record of them, so a missing or invented TTHQ
    entry has to fail here. Adding entry 301 on 2026-08-12 broke it, which is the
    tripwire working. It is fixed by making the two populations separable rather
    than by raising the number, because "21" would assert nothing about either.
    """
    from_list = {k for k, e in MANIFEST.items() if e.from_video_list}
    assert len(from_list) == 20


def test_project_entries_are_not_in_tthq():
    """Hard rule 5, checked at the manifest for footage this project chose.

    The detector trained on TTHQ, so a source that is not one of the 20 ids
    video_list.txt names was never in its training set. This is the whole
    cleanliness argument for a 3xx entry and it is an exact check rather than a
    judgement. It caught two real collisions among search candidates on the day
    it was written.
    """
    tthq_ids = {e.youtube_id for e in MANIFEST.values() if e.from_video_list}
    ours = [e for e in MANIFEST.values() if not e.from_video_list]
    assert ours, "no project entries; this test would otherwise pass vacuously"
    for entry in ours:
        assert entry.youtube_id not in tthq_ids, entry.key


def test_project_entries_claim_no_tthq_relationship():
    for entry in MANIFEST.values():
        if entry.from_video_list:
            continue
        assert entry.annotated is False, entry.key
        assert entry.in_tthq_split == "none", entry.key
        # `holdout` would be the tempting value and it would be wrong: holdout
        # is a statement about TTHQ's split, and TTHQ has no opinion about this
        # footage at all.
        assert entry.frame_alignment_verified is False, entry.key


def test_keys_are_unique_and_match_their_entry():
    for key, entry in MANIFEST.items():
        assert entry.key == key


def test_every_entry_has_a_source_and_a_format():
    for entry in MANIFEST.values():
        assert entry.url.startswith("https://www.youtube.com/watch?v=")
        assert entry.youtube_id in entry.url
        assert entry.format in {"136", "137", "299"}


def test_annotated_entries_are_exactly_the_loaders_two_name_lists():
    """The manifest's `annotated` flag has to agree with what TTHQ actually
    reads, or a train video could be mistaken for corpus filler."""
    annotated = {k for k, e in MANIFEST.items() if e.annotated}
    assert annotated == set(VIDEO_NAMES) | set(ADDITIONAL_VIDEO_NAMES)


def test_entry_206_is_listed_but_is_not_part_of_tthq():
    entry = MANIFEST["206"]
    assert not entry.annotated
    assert entry.in_tthq_split == "none"


def test_the_three_held_out_videos_are_the_ones_the_loader_holds_out():
    holdout = {e.video_number for e in MANIFEST.values() if e.in_tthq_split == "holdout"}
    assert holdout == set(VAL_TEST_VIDS)


def test_every_other_annotated_entry_is_train():
    """Contamination guard, at the manifest. Hard rule 5."""
    for entry in MANIFEST.values():
        if entry.annotated and entry.video_number not in VAL_TEST_VIDS:
            assert entry.in_tthq_split == "train", entry.key


def test_frame_alignment_is_claimed_only_where_it_was_verified():
    """REPRO-RESULTS.md section 1 verified alignment for the three test split
    videos and for nothing else. Claiming more would be writing a result that
    does not exist."""
    verified = {k for k, e in MANIFEST.items() if e.frame_alignment_verified}
    assert verified == {"01", "03", "10"}


def test_alignment_is_only_claimed_for_cuts_that_start_at_zero():
    """A range fetch is exact from 00:00:00. A nonzero start may land a frame or
    two off, which is why those entries are unverified."""
    for entry in MANIFEST.values():
        if entry.frame_alignment_verified:
            assert entry.cut is not None
            assert entry.cut["start"] == "00:00:00", entry.key


def test_expected_frames_agrees_with_duration_times_fps():
    for entry in MANIFEST.values():
        if entry.expected_frames is None:
            assert entry.cut is None  # uncut entries have no declared duration
            continue
        assert entry.expected_frames == round(entry.duration_s * entry.fps), entry.key


def test_cut_ranges_agree_with_the_declared_duration():
    def seconds(stamp: str) -> int:
        h, m, s = (int(part) for part in stamp.split(":"))
        return h * 3600 + m * 60 + s

    for entry in MANIFEST.values():
        if not entry.cut:
            continue
        span = seconds(entry.cut["end"]) - seconds(entry.cut["start"])
        assert span == entry.duration_s, entry.key


def test_lookup_by_tthq_video_number():
    assert entry_for_video(1).key == "01"
    assert entry_for_video(103).key == "103"
    with pytest.raises(KeyError):
        entry_for_video(999)


def test_resolve_returns_none_when_the_corpus_is_empty(tmp_path):
    assert resolve("01", tmp_path) is None


def test_resolve_prefers_the_whole_cut_over_a_head(tmp_path):
    (tmp_path / "01_head.mp4").write_bytes(b"")
    assert resolve("01", tmp_path).name == "01_head.mp4"
    (tmp_path / "01_cut.mp4").write_bytes(b"")
    assert resolve("01", tmp_path).name == "01_cut.mp4"


def test_head_seconds_covers_the_requested_frame():
    entry = MANIFEST["01"]
    # 7573 frames at 50 fps is 151.5 s. The margin makes it 157.
    assert entry.head_seconds(7573) == 157
    assert entry.head_seconds(7573) * entry.fps > 7573


def test_the_manifest_says_it_commits_no_media():
    raw = load_manifest()
    assert raw["annotations"]["not_committed"] is True


@pytest.mark.skipif(
    not os.environ.get("TTHQ_ANN_DIR"),
    reason="TTHQ_ANN_DIR is not set, so the annotation archive is unavailable",
)
def test_every_annotated_entry_has_annotation_files_on_disk():
    ann_dir = Path(os.environ["TTHQ_ANN_DIR"])
    for entry in MANIFEST.values():
        keypoints = ann_dir / f"{entry.key}_cut_keypoints.csv"
        assert keypoints.exists() == entry.annotated, entry.key
