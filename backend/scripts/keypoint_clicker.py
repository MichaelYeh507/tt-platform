"""Build a self contained page for hand labeling one frame's 13 table keypoints.

    python scripts/keypoint_clicker.py --video 301 --frame 5870
    # open the printed path in a browser, click 13 points, paste the result into
    python scripts/write_keypoints.py --video 301 --frame 5870 --points "..."

**Why this exists.** Table calibration needs 13 annotated keypoints and TTHQ
ships them for its own 20 videos only. Source 301 is a WTT broadcast added to the
corpus in Phase 3 and has no annotation of any kind, so `rally.py` cannot run on
it at all: all four of its vetoes need a camera pose. One set is enough, because
301's rallies are all shot on one fixed wide camera, checked on four rally spans
spread across the source on 2026-08-14.

**Why a page rather than a coordinate list by hand.** The pose is sensitive: the
measurement in `PROJECT-STATE.md` puts about 26 mm of placement error on 1 px of
keypoint noise, and reading pixel coordinates off a screenshot in an image editor
is a several pixel operation. The page magnifies the region under the cursor at
8x against the native resolution image, so a click lands where the eye says it
does. Nothing here is a product surface and none of it belongs in the Next.js
app: it is a one off for a source the corpus needs.

**This does not touch the frozen label set.** That set's target is
`rally_boundary`. Camera geometry is not the quantity Phase 4 measures, so
labeling it now carries no contamination path, and the output is written outside
the TTHQ annotation directory so our keypoints can never be mistaken for theirs.
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from src.api.services.media import ffmpeg_binary, resolve_source  # noqa: E402
from src.db import _load_dotenv_once  # noqa: E402

_load_dotenv_once()

# The 13 points in `calibration.KEYPOINTS_3D` order, described for a side on
# broadcast camera where the table's long axis runs across the image and the net
# stands in the middle.
#
# **The mapping below is read off TTHQ's own annotation of source 10 frame 89**,
# whose camera has the same geometry, rather than chosen. There "close" is the
# RIGHT end of the image and "left" is the NEAR edge, and that combination is not
# arbitrary even though either one alone looks it: the table is symmetric under a
# 180 degree turn, so swapping the ends AND the edges together is the same
# camera, but swapping only one of them is a reflection and puts the camera under
# the floor. `write_keypoints.py` refuses that, and the fix is to swap the ends.
POINTS = [
    ("close left", "RIGHT end of the table, on the NEAR edge (lower edge, nearest the camera)"),
    ("close right", "RIGHT end of the table, on the FAR edge (upper edge)"),
    ("centre left", "where the NET line meets the NEAR edge"),
    ("centre right", "where the NET line meets the FAR edge"),
    ("far left", "LEFT end of the table, on the NEAR edge"),
    ("far right", "LEFT end of the table, on the FAR edge"),
    ("net left bottom", "foot of the NEAR net post. The net overhangs by 15 cm, so this is OUTSIDE the table edge, not the corner"),
    ("net right bottom", "foot of the FAR net post, outside the table edge"),
    ("net centre bottom", "the bottom of the net at the centre of the table"),
    ("net left top", "TOP of the NEAR net post, directly above point 6"),
    ("net right top", "TOP of the FAR net post, directly above point 7"),
    ("close centre", "middle of the RIGHT end line"),
    ("far centre", "middle of the LEFT end line"),
]

PAGE = """<!doctype html>
<meta charset="utf-8">
<title>Table keypoints: __VIDEO__ frame __FRAME__</title>
<style>
  :root { color-scheme: dark; }
  body { margin:0; background:#111; color:#eee;
         font:14px/1.5 ui-sans-serif,system-ui,sans-serif; }
  header { padding:10px 16px; background:#1b1b1b; border-bottom:1px solid #333;
           position:sticky; top:0; z-index:5; }
  #target { font-size:18px; font-weight:600; color:#7dd3fc; }
  #hint { color:#bbb; }
  #wrap { position:relative; display:inline-block; margin:12px 16px; }
  img { display:block; max-width:100%; height:auto; cursor:crosshair; }
  svg { position:absolute; inset:0; width:100%; height:100%; pointer-events:none; }
  #loupe { position:fixed; width:220px; height:220px; border:2px solid #7dd3fc;
           border-radius:50%; overflow:hidden; pointer-events:none; display:none;
           box-shadow:0 4px 24px #000; z-index:10; }
  #loupe canvas { position:absolute; inset:0; }
  #loupe .cx, #loupe .cy { position:absolute; background:#7dd3fc; opacity:.9; }
  #loupe .cx { left:0; right:0; top:109px; height:2px; }
  #loupe .cy { top:0; bottom:0; left:109px; width:2px; }
  button { background:#333; color:#eee; border:1px solid #555; border-radius:5px;
           padding:5px 11px; cursor:pointer; font:inherit; }
  button:hover { background:#444; }
  #out { width:calc(100% - 32px); margin:0 16px 20px; height:110px; background:#000;
         color:#7fdd7f; border:1px solid #333; border-radius:5px; padding:9px;
         font:12px/1.5 ui-monospace,monospace; display:none; }
  table.pts { border-collapse:collapse; margin:0 16px 16px; font-size:12px; }
  table.pts td { padding:1px 9px 1px 0; color:#aaa; }
  table.pts td.done { color:#7fdd7f; }
  table.pts td.now { color:#7dd3fc; font-weight:600; }
</style>
<header>
  <div><span id="target"></span> &nbsp; <span id="count"></span></div>
  <div id="hint"></div>
  <div style="margin-top:7px">
    <button onclick="undo()">Undo last (or press u)</button>
    <button onclick="finish()">Finish</button>
    <span style="color:#888">click precisely; the loupe shows native pixels at 8x</span>
  </div>
</header>
<div id="wrap">
  <img id="im" src="data:image/png;base64,__B64__">
  <svg id="ov" viewBox="0 0 __W__ __H__" preserveAspectRatio="none"></svg>
</div>
<div id="refbox" style="margin:0 16px 16px">
  <button onclick="const r=document.getElementById('ref');
    r.style.display = r.style.display==='none' ? 'block' : 'none';">
    Show / hide the worked example
  </button>
  <div id="ref" style="display:none; margin-top:9px">
    <div style="color:#bbb; margin-bottom:5px">
      TTHQ's own annotation of source 10 frame 89, the same camera geometry.
      Yellow are 9 and 10, held out of both fits.
    </div>
    <img src="data:image/png;base64,__REF__" style="max-width:100%; border:1px solid #333">
  </div>
</div>
<div id="loupe"><canvas width="220" height="220"></canvas><div class="cx"></div><div class="cy"></div></div>
<table class="pts" id="list"></table>
<textarea id="out" readonly></textarea>
<script>
const POINTS = __POINTS__, W = __W__, H = __H__;
const im = document.getElementById('im'), ov = document.getElementById('ov');
const loupe = document.getElementById('loupe'), lctx = loupe.querySelector('canvas').getContext('2d');
let clicks = [];

function toNative(e) {
  const r = im.getBoundingClientRect();
  return { x: (e.clientX - r.left) * W / r.width, y: (e.clientY - r.top) * H / r.height };
}
function render() {
  document.getElementById('count').textContent = clicks.length + ' of ' + POINTS.length;
  const i = clicks.length;
  document.getElementById('target').textContent =
    i < POINTS.length ? (i + '. ' + POINTS[i][0]) : 'all 13 placed';
  document.getElementById('hint').textContent = i < POINTS.length ? POINTS[i][1] : 'press Finish';
  ov.innerHTML = clicks.map((p, n) =>
    `<circle cx="${p.x}" cy="${p.y}" r="5" fill="none" stroke="#7fdd7f" stroke-width="2"/>` +
    `<circle cx="${p.x}" cy="${p.y}" r="1.5" fill="#7fdd7f"/>` +
    `<text x="${p.x + 9}" y="${p.y - 7}" fill="#7fdd7f" font-size="17">${n}</text>`).join('');
  document.getElementById('list').innerHTML = POINTS.map((p, n) => {
    const cls = n < clicks.length ? 'done' : (n === clicks.length ? 'now' : '');
    const at = n < clicks.length ? `${clicks[n].x.toFixed(1)}, ${clicks[n].y.toFixed(1)}` : '';
    return `<tr><td class="${cls}">${n}</td><td class="${cls}">${p[0]}</td><td class="${cls}">${at}</td></tr>`;
  }).join('');
}
im.addEventListener('click', e => {
  if (clicks.length >= POINTS.length) return;
  clicks.push(toNative(e)); render();
});
im.addEventListener('mousemove', e => {
  const p = toNative(e);
  loupe.style.display = 'block';
  loupe.style.left = (e.clientX + 26) + 'px';
  loupe.style.top = (e.clientY - 240) + 'px';
  lctx.fillStyle = '#000'; lctx.fillRect(0, 0, 220, 220);
  lctx.imageSmoothingEnabled = false;
  lctx.drawImage(im, p.x - 13.75, p.y - 13.75, 27.5, 27.5, 0, 0, 220, 220);
});
im.addEventListener('mouseleave', () => loupe.style.display = 'none');
function undo() { clicks.pop(); render(); }
window.addEventListener('keydown', e => { if (e.key === 'u') undo(); });
function finish() {
  const out = document.getElementById('out');
  out.style.display = 'block';
  out.value = clicks.map(p => p.x.toFixed(1) + ',' + p.y.toFixed(1)).join(' ');
  out.select();
}
render();
</script>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--video", required=True, help="source_ref, e.g. 301")
    ap.add_argument("--frame", type=int, required=True)
    ap.add_argument("--fps", type=float, default=50.0)
    ap.add_argument("--out-dir", default=str(BACKEND_DIR / "corpus" / "keypoints"))
    ap.add_argument(
        "--reference",
        default=str(BACKEND_DIR / "corpus" / "keypoints"
                    / "EXAMPLE_tthq_source10_frame89.png"),
        help="a worked example to embed beside the frame. A correct set drawn on "
             "the camera closest to this one is worth more than any description",
    )
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    png = out_dir / f"{args.video}_{args.frame:06d}.png"

    src = resolve_source(args.video)
    if src is None:
        raise SystemExit(f"no media resolves for {args.video!r}")
    subprocess.run(
        [ffmpeg_binary(), "-y", "-loglevel", "error",
         "-ss", f"{args.frame / args.fps:.4f}", "-i", str(src),
         "-frames:v", "1", str(png)],
        check=True,
    )

    # Native size from the PNG's own IHDR, read back rather than assumed. Going
    # via ffprobe needed the binary's name substituted into its path, and this
    # ffmpeg lives in a directory that also contains the string "ffmpeg".
    raw = png.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR":
        raise SystemExit(f"{png} is not a PNG, so its size cannot be read")
    width = int.from_bytes(raw[16:20], "big")
    height = int.from_bytes(raw[20:24], "big")

    reference = Path(args.reference)
    if not reference.exists():
        raise SystemExit(
            f"no worked example at {reference}. Build one with "
            "scripts/draw_keypoints.py, or pass --reference"
        )

    b64 = base64.b64encode(raw).decode("ascii")
    html = (PAGE
            .replace("__REF__", base64.b64encode(reference.read_bytes()).decode("ascii"))
            .replace("__B64__", b64)
            .replace("__POINTS__", json.dumps(POINTS))
            .replace("__VIDEO__", args.video)
            .replace("__FRAME__", str(args.frame))
            .replace("__W__", str(width))
            .replace("__H__", str(height)))
    page = out_dir / f"{args.video}_{args.frame:06d}_click.html"
    page.write_text(html, encoding="utf-8")

    print(f"frame  {png}  ({width}x{height})")
    print(f"page   {page}")
    print("\nOpen the page, click the 13 points in the order it prompts, press "
          "Finish, and paste the line it produces into:")
    print(f"  python scripts/write_keypoints.py --video {args.video} "
          f"--frame {args.frame} --points \"<paste>\"")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
