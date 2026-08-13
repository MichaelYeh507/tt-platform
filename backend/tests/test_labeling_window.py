"""Which frames Phase 3 may label, and the trap the rule exists to close.

Rally segmentation's thresholds that are not physical were chosen by looking at
the head clips of videos 01, 03 and 10. `PROJECT-STATE.md` records each one: the
25 frame exit gap was fitted to dropouts measured on those clips, the support
rule of half a span was added after seeing spans held up by a third of their
frames, and `MIN_SPAN_FRAMES` was deliberately left alone because the argument
for raising it came from seeing which spans it removed.

A frozen label set drawn from those frames would therefore have Phase 4 report a
rule on the data that produced it, optimistic by an amount nothing could recover
afterwards. Neither the count nor the interval would show it.

No database and no torch. This is arithmetic over source refs.
"""

from __future__ import annotations

import pytest

from src.api.services.labeling import (
    DEVELOPMENT_HEAD_FRAMES,
    DevelopmentFrameError,
    check_labelable,
    is_range_ref,
    label_window,
    manifest_key_of,
)


@pytest.mark.parametrize("key, head", sorted(DEVELOPMENT_HEAD_FRAMES.items()))
def test_the_last_development_frame_is_refused_and_the_next_is_allowed(key, head):
    """The boundary itself, from both sides.

    An off-by-one here is the difference between a clean frozen set and one
    holding a single development frame, and nothing downstream would report it.
    """
    with pytest.raises(DevelopmentFrameError):
        check_labelable(key, head - 1)
    check_labelable(key, head)


@pytest.mark.parametrize("key, head", sorted(DEVELOPMENT_HEAD_FRAMES.items()))
def test_frame_zero_is_refused_for_every_development_source(key, head):
    with pytest.raises(DevelopmentFrameError):
        check_labelable(key, 0)


def test_the_head_frame_counts_are_what_the_clips_decode_to():
    """Not computed from fps, and that distinction is load bearing.

    These are the frame counts the head clips on disk actually decode to, as
    recorded in PROJECT-STATE. Deriving them from `head_seconds` would give a
    different, larger number, because the fetch adds a margin, and the extra
    frames would be treated as labelable when they are development data.
    """
    assert DEVELOPMENT_HEAD_FRAMES == {"01": 7851, "03": 871, "10": 6301}


def test_the_refusal_says_why_rather_than_just_no():
    with pytest.raises(DevelopmentFrameError) as caught:
        check_labelable("10", 100)
    message = str(caught.value)
    assert "development data" in message
    assert "6301" in message  # where labeling may start


# ------------------------------------------------------------------- ranges

def test_a_range_fetch_is_labelable_from_its_own_frame_zero():
    """`01@600-end` begins 30,000 frames into the source.

    Its frame 0 is not video 01's frame 0, which is the whole reason a range
    carries its own source_ref. Applying video 01's head to it would discard
    7,851 frames of footage for a reason that does not apply.
    """
    check_labelable("01@600-end", 0)
    assert label_window("01@600-end").first_labelable_frame == 0
    assert label_window("01@600-end").reason is None


@pytest.mark.parametrize(
    "ref, key",
    [("01", "01"), ("01@600-1182", "01"), ("10@300-end", "10"), ("301", "301")],
)
def test_a_source_ref_reports_the_manifest_entry_it_came_from(ref, key):
    assert manifest_key_of(ref) == key


@pytest.mark.parametrize("ref", ["01@600-end", "10@300-1200", "301@0.5-2"])
def test_a_range_ref_is_recognised(ref):
    assert is_range_ref(ref)


@pytest.mark.parametrize("ref", ["01", "10", "301", "101"])
def test_a_plain_key_is_not_a_range_ref(ref):
    assert not is_range_ref(ref)


# ----------------------------------------------------- sources with no head

def test_a_source_this_project_chose_is_labelable_from_zero():
    """Entry 301 is not TTHQ footage and no threshold was chosen on it."""
    check_labelable("301", 0)
    assert label_window("301").first_labelable_frame == 0


def test_an_unknown_source_is_not_silently_restricted():
    # A source with no development head has none, and inventing one would cost
    # footage for no reason.
    assert label_window("nonexistent").first_labelable_frame == 0


def test_only_the_three_tthq_clean_sources_carry_a_restriction():
    """The heads are the development set, and nothing else is.

    Videos 02 and 04 through 205 are excluded from evaluation entirely by hard
    rule 5, because the detector trained on them, so they never reach a label
    set and do not need a window.
    """
    restricted = {k for k in ("01", "02", "03", "04", "10", "101", "301")
                  if label_window(k).first_labelable_frame > 0}
    assert restricted == {"01", "03", "10"}


# ------------------------------------------------------------------ window

def test_the_window_allows_exactly_what_check_labelable_allows():
    """Two ways of asking the same question must not be able to disagree."""
    for ref in ("01", "03", "10", "301", "01@600-end"):
        window = label_window(ref)
        for frame in (0, 500, 871, 6301, 7851, 20_000):
            allowed = window.allows(frame)
            try:
                check_labelable(ref, frame)
            except DevelopmentFrameError:
                assert not allowed, (ref, frame)
            else:
                assert allowed, (ref, frame)
