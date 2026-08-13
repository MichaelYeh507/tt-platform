"""The labeling copy: how it is named, resolved, and encoded.

The one property that matters is frame identity. The labeling copy is what the
browser is served and what a labeler's `frame_idx` refers to, so if the
re-encode dropped or duplicated a single frame then every label after it would
be off by the same amount, silently, and the only symptom would be a boundary
offset in Phase 4 that nobody could account for.

Most of what follows is naming and resolution, which needs no ffmpeg. The encode
itself is exercised against a real generated clip and skips without ffmpeg.
"""

from __future__ import annotations

import shutil

import pytest

from src.api.services import media


# ------------------------------------------------------------------- naming

@pytest.mark.parametrize(
    "ref, source, labeling",
    [
        ("01", "01_cut.mp4", "01_label.mp4"),
        ("10", "10_cut.mp4", "10_label.mp4"),
        ("301", "301_cut.mp4", "301_label.mp4"),
        ("01@600-end", "01_r600-end.mp4", "01_r600-end_label.mp4"),
        ("10@300-1200", "10_r300-1200.mp4", "10_r300-1200_label.mp4"),
    ],
)
def test_a_source_ref_names_one_source_file_and_one_labeling_file(
    tmp_path, ref, source, labeling
):
    assert media.source_media_name(ref) == source
    assert media.labeling_media_path(ref, tmp_path).name == labeling


def test_two_ranges_of_one_source_do_not_share_a_labeling_copy(tmp_path):
    first = media.labeling_media_path("01@0-600", tmp_path)
    second = media.labeling_media_path("01@600-1182", tmp_path)
    assert first != second


def test_the_labeling_copy_sits_beside_its_source(tmp_path):
    """So deleting a video's footage takes its labeling copy with it, and so
    `fetch.py --verify` reports on the original rather than a derived file."""
    path = media.labeling_media_path("10", tmp_path)
    assert path.parent == tmp_path
    assert path.name.endswith(media.LABELING_SUFFIX)


def test_a_source_ref_that_is_not_in_the_manifest_names_nothing(tmp_path):
    assert media.source_media_name("nope") is None
    assert media.resolve_source("nope", tmp_path) is None


# --------------------------------------------------------------- resolution

def test_the_cut_is_preferred_over_the_head(tmp_path):
    # The cut is a superset of the head, which is the same preference
    # `corpus.resolve` applies.
    (tmp_path / "10_head.mp4").write_bytes(b"head")
    (tmp_path / "10_cut.mp4").write_bytes(b"cut")
    assert media.resolve_source("10", tmp_path).name == "10_cut.mp4"


def test_the_head_is_used_when_the_cut_is_absent(tmp_path):
    (tmp_path / "10_head.mp4").write_bytes(b"head")
    assert media.resolve_source("10", tmp_path).name == "10_head.mp4"


def test_a_range_never_falls_back_to_a_head(tmp_path):
    """A head is the front of the cut and a range is not, so a head is not a
    stand-in for it: they are different footage under different numbering."""
    (tmp_path / "01_head.mp4").write_bytes(b"head")
    (tmp_path / "01_cut.mp4").write_bytes(b"cut")
    assert media.resolve_source("01@600-end", tmp_path) is None


def test_the_labeling_copy_never_falls_back_to_the_source(tmp_path):
    """The refusal is the point.

    Serving the source when the labeling copy is missing would work, slowly,
    and the Phase 3 throughput figure would then depend on which file happened
    to be on disk. A missing copy has to be an error with a command in it.
    """
    (tmp_path / "10_cut.mp4").write_bytes(b"cut")
    assert media.resolve_source("10", tmp_path) is not None
    assert media.resolve_labeling_media("10", tmp_path) is None

    (tmp_path / "10_label.mp4").write_bytes(b"label")
    assert media.resolve_labeling_media("10", tmp_path).name == "10_label.mp4"


# ------------------------------------------------------------------ command

def test_the_encode_pins_the_two_flags_that_protect_frame_identity(tmp_path):
    """`-fps_mode passthrough` and `-sc_threshold 0`, checked by name.

    The first stops ffmpeg inserting or dropping frames to hit a target rate,
    which is the usual way a re-encode silently renumbers everything after it.
    Without the second the interval becomes irregular at a scene change, which
    is exactly where a rally boundary tends to be.
    """
    command = media.Encode(
        source=tmp_path / "in.mp4", destination=tmp_path / "out.mp4", gop=25
    ).command("ffmpeg")
    assert command[command.index("-fps_mode") + 1] == "passthrough"
    assert command[command.index("-sc_threshold") + 1] == "0"
    assert command[command.index("-g") + 1] == "25"
    assert command[command.index("-keyint_min") + 1] == "25"


def test_the_encode_does_not_scale_or_change_the_frame_rate(tmp_path):
    """The labeling copy differs from the source in exactly one way.

    Anything that changes what a labeler can see when deciding is a change to
    the measurement, so a scale filter or a rate argument must not appear.
    """
    command = media.Encode(
        source=tmp_path / "in.mp4", destination=tmp_path / "out.mp4"
    ).command("ffmpeg")
    for banned in ("-vf", "-filter:v", "-s", "-r", "-t", "-ss"):
        assert banned not in command, banned


def test_the_default_interval_is_the_measured_one():
    """25, chosen from the sweep in `scripts/measure_frame_identity.py`.

    One frame at 50 fps is 20 ms and a backward step at this interval measured
    12.8 ms at p95, so it is the largest interval whose step still lands inside
    a frame time. Changing it should mean re-running that measurement.
    """
    assert media.GOP_FRAMES == 25


# ------------------------------------------------------------- the real thing

@pytest.fixture
def ffmpeg():
    try:
        return media.ffmpeg_binary()
    except media.MediaError:
        pytest.skip("ffmpeg is not available")


@pytest.fixture
def tiny_clip(tmp_path, ffmpeg):
    """120 frames of real encoded video, made here rather than fetched."""
    import subprocess

    source = tmp_path / "10_cut.mp4"
    subprocess.run(
        [ffmpeg, "-nostdin", "-y", "-f", "lavfi",
         "-i", "testsrc=size=320x180:rate=50:duration=2.4",
         "-c:v", "libx264", "-preset", "ultrafast", "-g", "120",
         "-pix_fmt", "yuv420p", str(source)],
        check=True, capture_output=True,
    )
    return source


def test_the_encode_preserves_the_frame_count_exactly(tmp_path, tiny_clip):
    """The safety property, on real frames.

    Not "about the same": exactly. One dropped frame shifts every label after
    it by one and nothing downstream could tell.
    """
    pytest.importorskip("cv2")
    before = media.frame_count(tiny_clip)
    assert before and before > 0

    written = media.prepare("10", tmp_path)
    assert media.frame_count(written) == before


def test_a_copy_that_renumbered_frames_is_deleted_rather_than_kept(
    tmp_path, tiny_clip, monkeypatch
):
    """Checked by mutation: a re-encode that loses a frame must leave nothing.

    A wrong labeling copy left on disk is worse than none, because the next run
    would find it present and skip, and every label taken against it would be
    off by the same amount with no record of why.
    """
    pytest.importorskip("cv2")
    real = media.frame_count

    def short(path):
        # Report the destination as one frame short of the source.
        count = real(path)
        return count - 1 if path.name.endswith(media.LABELING_SUFFIX) else count

    monkeypatch.setattr(media, "frame_count", short)
    with pytest.raises(media.MediaError) as caught:
        media.prepare("10", tmp_path)

    assert "off by the same amount" in str(caught.value)
    assert not media.labeling_media_path("10", tmp_path).exists()


def test_preparing_twice_does_not_re_encode(tmp_path, tiny_clip):
    pytest.importorskip("cv2")
    first = media.prepare("10", tmp_path)
    stamp = first.stat().st_mtime_ns
    assert media.prepare("10", tmp_path).stat().st_mtime_ns == stamp


def test_preparing_without_a_source_says_to_fetch(tmp_path):
    with pytest.raises(media.MediaError) as caught:
        media.prepare("10", tmp_path)
    assert "fetch.py" in str(caught.value)


def test_a_truncated_labeling_copy_is_re_encoded_rather_than_trusted(
    tmp_path, tiny_clip
):
    """Present is not the same as complete.

    An interrupted encode leaves a short file. Skipping on existence alone
    would trust it forever, and the symptom is not an error: the labeler
    reaches the end of a clip early and never sees the rest of the footage.
    Observed on 2026-08-12 when an encode run was killed partway.
    """
    pytest.importorskip("cv2")
    good = media.prepare("10", tmp_path)
    full = media.frame_count(good)

    # Stand in for the interrupted encode: same name, fewer frames.
    truncated = tmp_path / "truncated.mp4"
    import subprocess

    subprocess.run(
        [media.ffmpeg_binary(), "-nostdin", "-y", "-i", str(good),
         "-t", "0.5", "-c", "copy", str(truncated)],
        check=True, capture_output=True,
    )
    truncated.replace(good)
    assert media.frame_count(good) < full

    rebuilt = media.prepare("10", tmp_path)
    assert media.frame_count(rebuilt) == full


def test_a_complete_labeling_copy_is_still_skipped(tmp_path, tiny_clip):
    """The check must not cost a re-encode on every run.

    Preparing a corpus is tens of minutes of encoding, so the common path has
    to stay a skip. Only a count that disagrees triggers the rebuild.
    """
    pytest.importorskip("cv2")
    first = media.prepare("10", tmp_path)
    stamp = first.stat().st_mtime_ns
    assert media.prepare("10", tmp_path).stat().st_mtime_ns == stamp


def test_only_prepare_decides_whether_an_existing_copy_can_be_kept():
    """One rule, one place.

    `media.prepare` is the only code that may skip an existing labeling copy,
    because it is the only code that checks the frame count first. The prepare
    script grew its own existence test, which short-circuited that check, so a
    truncated copy was skipped forever and the guard never ran. Found
    2026-08-12 on two files that were not merely short but unplayable, since an
    mp4 writes its index last: the labeling tool would have served two videos
    no browser can open, on 60,033 labelable frames, and the only symptom would
    have been a video element that silently refused to load.

    Asserted against the script's source because a second skip does not fail
    anything. It just works, on the wrong file.
    """
    import pathlib

    script = (
        pathlib.Path(__file__).resolve().parent.parent
        / "scripts" / "prepare_labeling_media.py"
    ).read_text(encoding="utf-8")

    # `destination.exists()` in the script is the shape that caused this.
    offenders = [
        line.strip()
        for line in script.splitlines()
        if ".exists()" in line and not line.strip().startswith("#")
    ]
    assert offenders == [], (
        "the prepare script must not test the destination itself; "
        f"media.prepare owns that decision. Found: {offenders}"
    )
