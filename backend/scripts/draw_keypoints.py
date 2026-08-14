"""Draw a set of 13 table keypoints onto the frame they describe.

    python scripts/draw_keypoints.py --video 10 --frame 89
    python scripts/draw_keypoints.py --video 301 --frame 5870 --from-manual

**Two uses, and the first is why it exists.** A worked example of a correct
annotation, drawn from TTHQ's own data, is worth more than any description of
where the 13 points go: `keypoint_clicker.py` embeds one beside the frame being
labeled. The naming is the part prose gets wrong. "Close" and "far" are the two
ends and "left" and "right" are the two long edges, but which physical end is
called close is fixed per source by whoever annotated it, and getting it
backwards while getting the edges right is a reflection that a symmetric table
hides. Seeing it drawn removes the ambiguity that a sentence cannot.

The second use is checking our own work after `write_keypoints.py` has written
it, with `--from-manual`.

**The cyan overlay is the table, not decoration.** It joins the four corners,
the net line, and the two posts, so a set with one point on the wrong corner
draws a shape that is visibly not a table. That is a check a reader can run by
eye before any arithmetic.

Writes a PNG next to the keypoints and nothing else. The output is a frame and
is not committed; `.gitignore` excludes it under hard rule 4.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from src.api.services.media import ffmpeg_binary, resolve_source  # noqa: E402
from src.api.services.table_keypoints import load_sets, rally_camera  # noqa: E402
from src.db import _load_dotenv_once  # noqa: E402

_load_dotenv_once()

NAMES = ["close left", "close right", "centre left", "centre right",
         "far left", "far right", "net left bottom", "net right bottom",
         "net centre bottom", "net left top", "net right top",
         "close centre", "far centre"]

# The table outline, the net line across it, and the two posts. Drawing these is
# what turns 13 dots into a shape a reader can accept or reject.
EDGES = [(0, 1), (1, 5), (5, 4), (4, 0),
         (2, 3), (6, 7), (9, 10), (6, 9), (7, 10)]

HELD_OUT = (9, 10)  # barred from both fits, so drawn apart


def render(image_path: Path, points, out_path: Path) -> Path:
    im = Image.open(image_path).convert("RGB")
    d = ImageDraw.Draw(im, "RGBA")
    try:
        font = ImageFont.truetype("arialbd.ttf", 26)
        small = ImageFont.truetype("arial.ttf", 19)
    except OSError:                                   # no Arial off Windows
        font = small = ImageFont.load_default()

    for a, b in EDGES:
        d.line([tuple(points[a]), tuple(points[b])], fill=(0, 220, 255, 170), width=3)

    for i, (x, y) in enumerate(points):
        colour = (255, 210, 0) if i in HELD_OUT else (0, 255, 120)
        d.ellipse([x - 9, y - 9, x + 9, y + 9], outline=colour, width=4)
        d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=colour)
        tx, ty = x + 13, y - 34
        d.rectangle([tx - 4, ty - 2, tx + 13 * len(str(i)) + 4, ty + 30],
                    fill=(0, 0, 0, 205))
        d.text((tx, ty), str(i), fill=colour, font=font)

    d.rectangle([14, 14, 330, 26 + 23 * len(NAMES)], fill=(0, 0, 0, 215))
    for i, name in enumerate(NAMES):
        colour = (255, 210, 0) if i in HELD_OUT else (0, 255, 120)
        d.text((26, 22 + 23 * i), f"{i:>2}  {name}", fill=colour, font=small)

    im.save(out_path)
    return out_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--video", required=True)
    ap.add_argument("--frame", type=int,
                    help="defaults to the rally camera's first annotated frame")
    ap.add_argument("--fps", type=float, default=50.0)
    ap.add_argument("--from-manual", action="store_true",
                    help="read corpus/keypoints/ rather than the TTHQ archive")
    ap.add_argument("--ann-dir", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.from_manual:
        source = BACKEND_DIR / "corpus" / "keypoints" / f"{args.video}_cut_keypoints.csv"
    else:
        import os
        root = args.ann_dir or os.environ.get("TTHQ_ANN_DIR")
        if not root:
            raise SystemExit("set TTHQ_ANN_DIR or pass --ann-dir")
        source = Path(root) / f"{args.video}_cut_keypoints.csv"
    if not source.exists():
        raise SystemExit(f"no keypoints at {source}")

    sets = load_sets(source)
    if not sets:
        raise SystemExit(f"{source} has no frame with all 13 keypoints")

    if args.frame is None:
        frame_no, points = rally_camera(sets)[0]
    else:
        match = [s for s in sets if s[0] == args.frame]
        if not match:
            raise SystemExit(
                f"frame {args.frame} is not fully annotated in {source.name}. "
                f"Annotated frames: {[f for f, _ in sets]}"
            )
        frame_no, points = match[0]

    media = resolve_source(args.video)
    if media is None:
        raise SystemExit(f"no media resolves for {args.video!r}")
    out_dir = BACKEND_DIR / "corpus" / "keypoints"
    out_dir.mkdir(parents=True, exist_ok=True)
    still = out_dir / f"_draw_{args.video}_{frame_no}.png"
    subprocess.run(
        [ffmpeg_binary(), "-y", "-loglevel", "error",
         "-ss", f"{frame_no / args.fps:.4f}", "-i", str(media),
         "-frames:v", "1", str(still)],
        check=True,
    )

    out = Path(args.out) if args.out else (
        out_dir / f"EXAMPLE_{'manual' if args.from_manual else 'tthq'}"
                  f"_source{args.video}_frame{frame_no}.png")
    render(still, points, out)
    still.unlink(missing_ok=True)
    print(f"drew keypoint frame {frame_no} of {args.video} to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
