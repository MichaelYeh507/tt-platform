"""Write the short keyframe interval copy the labeling UI is served.

    python scripts/prepare_labeling_media.py --refs 10,301
    python scripts/prepare_labeling_media.py --all-fetched
    python scripts/prepare_labeling_media.py --refs 10 --force

Why this exists at all is in `src/api/services/media.py`: a browser steps
backwards by decoding from the previous keyframe, and broadcast footage carries
keyframes seconds apart, so J and L would each cost hundreds of frames of decode
on the source file.

The one thing this script must never do is change which frame is which. It
checks the frame count before and after and deletes the output if they disagree,
because a re-encode that dropped one frame would shift every label after it and
the only symptom would be a boundary offset in Phase 4 that nobody could explain.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from src.api.services import media  # noqa: E402
from src.corpus import entries  # noqa: E402
from src.db import _load_dotenv_once  # noqa: E402

_load_dotenv_once()


def fetched_refs(directory: Path) -> list[str]:
    """Every source_ref with media on disk, cuts and ranges alike."""
    refs: list[str] = []
    for key in entries():
        if media.resolve_source(key, directory) is not None:
            refs.append(key)
    for path in sorted(directory.glob("*_r*.mp4")):
        if path.name.endswith(media.LABELING_SUFFIX):
            continue
        key, _, token = path.stem.partition("_r")
        if token:
            refs.append(f"{key}@{token}")
    return refs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refs", help="comma separated source_refs, e.g. 10,01@600-end")
    parser.add_argument("--all-fetched", action="store_true",
                        help="every source with media on disk")
    parser.add_argument("--gop", type=int, default=media.GOP_FRAMES,
                        help=f"keyframe interval in frames (default {media.GOP_FRAMES})")
    parser.add_argument("--force", action="store_true",
                        help="rewrite a labeling copy that already exists")
    args = parser.parse_args()

    directory = media.video_dir()
    if args.refs:
        refs = [r.strip() for r in args.refs.split(",") if r.strip()]
    elif args.all_fetched:
        refs = fetched_refs(directory)
    else:
        return parser.error("pass --refs or --all-fetched")

    if not refs:
        print("nothing to do: no source media found")
        return 1

    print(f"video dir: {directory}")
    print(f"keyframe interval: every {args.gop} frames\n")

    failures = 0
    for ref in refs:
        source = media.resolve_source(ref, directory)
        if source is None:
            print(f"{ref}: no source media, skipping")
            failures += 1
            continue

        # No skip here. `media.prepare` decides whether an existing copy can be
        # kept, because it is the only place that checks the frame count. A
        # second existence test in this script short-circuited that check, so a
        # truncated copy was skipped forever and the fix in `prepare` never ran.
        # Found 2026-08-12 on two real files that were not merely short but
        # unplayable, since an mp4 writes its index last. One rule, one place.
        destination = media.labeling_media_path(ref, directory)
        print(f"{ref}: {source.name} -> {destination.name}", flush=True)
        started = time.monotonic()
        try:
            written = media.prepare(ref, directory, gop=args.gop, force=args.force)
        except (media.MediaError, Exception) as exc:  # noqa: BLE001
            print(f"  FAILED: {exc}")
            failures += 1
            continue

        elapsed = time.monotonic() - started
        frames = media.frame_count(written)
        size_mib = written.stat().st_size / 1024**2
        source_mib = source.stat().st_size / 1024**2
        print(
            f"  {frames} frames, {size_mib:.1f} MiB "
            f"({size_mib / source_mib:.2f}x the source), {elapsed:.1f} s"
        )

    if failures:
        print(f"\n{failures} refs did not produce a labeling copy")
        return 1
    print("\ndone")
    return 0


if __name__ == "__main__":
    sys.exit(main())
