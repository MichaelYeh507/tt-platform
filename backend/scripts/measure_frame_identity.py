"""Does the browser show frame N when asked for frame N, and what does a step cost?

Phase 3's measurement unit is a boundary offset in frames, so the labeling UI is
only usable if the frame the labeler is looking at is the frame the label gets
written against. The chosen delivery mechanism is an HTML5 `<video>` seeked by
`currentTime`, and browsers are not obliged to land on the frame you had in mind:
they seek to a presentation timestamp, and the mapping from a time to a frame
index is a convention rather than a guarantee.

So it is measured rather than assumed, which is the whole point.

**How the frame is identified.** Each frame carries its own index encoded as a
row of black and white blocks along the top: bit 0 on the left, most significant
bit on the right, plus a fixed marker pair so a frame that is not a test frame
cannot be mistaken for frame 0. The browser draws the video to a canvas and reads
the blocks back from pixel data. That is exact. Optical character recognition of
a burned in number would introduce a second thing that can be wrong, and when the
answer disagreed there would be no way to tell which half failed.

**What it reports.** For each candidate keyframe interval:

    exact      how often the frame shown is the frame requested
    off by k   the distribution of the error when it is not
    seek ms    how long a backward single step takes, which is what J costs

Nothing here decides anything on its own. It produces the numbers that decide
the keyframe interval and the seek strategy.

    python scripts/measure_frame_identity.py
    python scripts/measure_frame_identity.py --gops 5,10,25,50 --frames 3000
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from src.api.services import media  # noqa: E402
from src.db import _load_dotenv_once  # noqa: E402

_load_dotenv_once()

# Geometry of the marker strip. Blocks are large because video compression
# smears small high contrast detail, and the point is to read the index back
# without any tolerance at all.
BLOCK = 24
BITS = 16
MARKER_BLOCKS = 2  # one forced black then one forced white, at the left edge
STRIP_HEIGHT = BLOCK
WIDTH, HEIGHT = 960, 540
FPS = 50


def frame_bytes(index: int):
    """One frame stating its own index, as raw RGB."""
    import numpy as np

    frame = np.empty((HEIGHT, WIDTH, 3), dtype=np.uint8)
    # Mid grey body, so neither marker colour occurs by accident and the encoder
    # has something to do rather than emitting a trivially small stream.
    frame[:] = 110

    # Marker: black then white. A frame that is not one of ours lacks it, which
    # is what stops an unreadable frame being counted as frame 0.
    frame[0:BLOCK, 0:BLOCK] = 0
    frame[0:BLOCK, BLOCK:2 * BLOCK] = 255

    for bit in range(BITS):
        left = (MARKER_BLOCKS + bit) * BLOCK
        frame[0:BLOCK, left:left + BLOCK] = 255 if (index >> bit) & 1 else 0
    return frame.tobytes()


def encode_video(count: int, out_path: Path, gop: int) -> None:
    """Encode with exactly the flags the labeling copy uses, plus the interval.

    Frames are piped in rather than staged on disk. At this size a raw
    intermediate is 4.7 GB for 3,000 frames, which is both slow and the largest
    thing in the repository tree, and it buys nothing because each frame is
    generated in a few microseconds.
    """
    command = [
        media.ffmpeg_binary(), "-nostdin", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
        "-i", "pipe:0",
        "-fps_mode", "passthrough",
        "-sc_threshold", "0",
        "-g", str(gop), "-keyint_min", str(gop),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart",
        str(out_path),
    ]
    process = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for index in range(count):
            process.stdin.write(frame_bytes(index))
    finally:
        process.stdin.close()
        if process.wait() != 0:
            raise RuntimeError(f"ffmpeg failed encoding {out_path.name}")


class _RangeHandler(BaseHTTPRequestHandler):
    """Static file serving with byte ranges, because `<video>` needs them.

    Deliberately not the API's own media route: that one needs a database, an
    identity and a `videos` row, and none of that is part of what is being
    measured here.

    Threading is not optional. A `<video>` element holds one connection open for
    the media stream and opens another to seek, so a single threaded server
    deadlocks: the second request waits for the first, the first waits for a
    player that is waiting for the second. Observed as a run that hung with no
    output rather than as an error.
    """

    directory: Path = Path()

    def log_message(self, *args) -> None:  # noqa: D102
        pass

    def do_GET(self) -> None:  # noqa: N802
        name = self.path.lstrip("/").split("?")[0]
        if name in ("", "index.html"):
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        path = self.directory / name
        if not path.exists() or path.parent != self.directory:
            self.send_error(404)
            return

        size = path.stat().st_size
        header = self.headers.get("Range")
        start, end = 0, size - 1
        partial = False
        if header and header.startswith("bytes="):
            first, _, last = header[6:].partition("-")
            if first:
                start = int(first)
                end = int(last) if last else size - 1
                partial = True

        end = min(end, size - 1)
        length = end - start + 1
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", "video/mp4" if name.endswith(".mp4") else "text/html")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                chunk = handle.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                self.wfile.write(chunk)


PAGE = """
<!doctype html><meta charset=utf-8>
<video id=v muted playsinline preload=auto></video>
<canvas id=c></canvas>
"""

# Reads the marker strip back out of a drawn frame. Kept in one place so the
# encoder above and the decoder here are obviously the same convention.
READER_JS = """
(config) => {
  const video = document.getElementById('v');
  const canvas = document.getElementById('c');
  canvas.width = config.width; canvas.height = config.block;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });

  window.__readIndex = () => {
    ctx.drawImage(video, 0, 0, config.width, config.block,
                        0, 0, config.width, config.block);
    const px = ctx.getImageData(0, 0, config.width, config.block).data;
    const sample = (blockIndex) => {
      const x = Math.floor((blockIndex + 0.5) * config.block);
      const y = Math.floor(config.block / 2);
      const o = (y * config.width + x) * 4;
      return (px[o] + px[o + 1] + px[o + 2]) / 3;
    };
    if (sample(0) > 96 || sample(1) < 160) return null;  // marker absent
    let value = 0;
    for (let bit = 0; bit < config.bits; bit++) {
      if (sample(config.marker + bit) > 128) value |= (1 << bit);
    }
    return value;
  };

  window.__seekTo = (time) => new Promise((resolve) => {
    const started = performance.now();
    const done = () => {
      video.removeEventListener('seeked', done);
      resolve(performance.now() - started);
    };
    video.addEventListener('seeked', done);
    video.currentTime = time;
  });

  window.__loaded = false;
  window.__error = null;
  video.addEventListener('loadeddata', () => { window.__loaded = true; });
  video.addEventListener('error', () => {
    window.__error = video.error ? video.error.message : 'unknown media error';
  });

  video.src = config.src;
  video.load();
  return true;
}
"""


def measure(page, base: str, name: str, fps: int, targets: list[int],
            offset: float) -> list[dict]:
    # The page is served over http rather than set as content on about:blank.
    # Chromium refuses a media load from an opaque origin, and the symptom is
    # not an error: `loadeddata` simply never fires and the run hangs.
    page.goto(f"{base}/index.html")
    page.evaluate(
        READER_JS,
        {"src": f"{base}/{name}", "width": WIDTH, "block": BLOCK, "bits": BITS,
         "marker": MARKER_BLOCKS},
    )
    # Bounded, so a video that never loads fails with a message rather than
    # hanging until somebody notices.
    page.wait_for_function("() => window.__loaded === true", timeout=30_000)

    results = []
    for target in targets:
        seek_ms = page.evaluate(
            "(t) => window.__seekTo(t)", (target + offset) / fps
        )
        shown = page.evaluate("() => window.__readIndex()")
        results.append({"target": target, "shown": shown, "seek_ms": seek_ms})
    return results


def summarise(label: str, results: list[dict]) -> dict:
    readable = [r for r in results if r["shown"] is not None]
    exact = [r for r in readable if r["shown"] == r["target"]]
    errors = [r["shown"] - r["target"] for r in readable]
    seeks = [r["seek_ms"] for r in results]
    spread: dict[int, int] = {}
    for error in errors:
        spread[error] = spread.get(error, 0) + 1
    return {
        "label": label,
        "n": len(results),
        "unreadable": len(results) - len(readable),
        "exact": len(exact),
        "offsets": dict(sorted(spread.items())),
        "seek_p50_ms": round(statistics.median(seeks), 1) if seeks else None,
        "seek_p95_ms": round(sorted(seeks)[int(0.95 * (len(seeks) - 1))], 1) if seeks else None,
        "seek_max_ms": round(max(seeks), 1) if seeks else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gops", default="5,10,25,50",
                        help="keyframe intervals to compare, in frames")
    parser.add_argument("--frames", type=int, default=3000)
    parser.add_argument("--offsets", default="0.5",
                        help="fractions of a frame to add before seeking")
    parser.add_argument("--out", default=None,
                        help="write the measurement as JSON here")
    args = parser.parse_args()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not installed: pip install playwright "
              "&& python -m playwright install chromium")
        return 1

    work = BACKEND_DIR / "corpus" / "frame_identity"
    work.mkdir(parents=True, exist_ok=True)
    gops = [int(g) for g in args.gops.split(",")]
    offsets = [float(o) for o in args.offsets.split(",")]

    # A stale clip from a run with a different frame count would be seeked at
    # indices it does not contain, so the count is part of the name.
    for gop in gops:
        target = work / f"counter_g{gop}_n{args.frames}.mp4"
        if not target.exists():
            print(f"encoding {args.frames} identifiable frames at gop {gop}", flush=True)
            encode_video(args.frames, target, gop)

    _RangeHandler.directory = work
    server = ThreadingHTTPServer(("127.0.0.1", 0), _RangeHandler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    # Backward single steps, which is what J does and the case a long keyframe
    # interval punishes. Walked backwards from the far end so every seek has to
    # decode from a keyframe rather than continue forwards from the last frame.
    targets = list(range(args.frames - 50, args.frames - 50 - 120, -1))

    base = f"http://127.0.0.1:{port}"
    summaries = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        for gop in gops:
            name = f"counter_g{gop}_n{args.frames}.mp4"
            for offset in offsets:
                started = time.monotonic()
                results = measure(page, base, name, FPS, targets, offset)
                summary = summarise(f"gop {gop}, offset {offset}", results)
                summary["gop"] = gop
                summary["offset"] = offset
                summary["wall_s"] = round(time.monotonic() - started, 1)
                summaries.append(summary)
                print(
                    f"{summary['label']:<22} exact {summary['exact']}/{summary['n']}"
                    f"  unreadable {summary['unreadable']}"
                    f"  offsets {summary['offsets']}"
                    f"  seek p50 {summary['seek_p50_ms']} ms"
                    f"  p95 {summary['seek_p95_ms']} ms",
                    flush=True,
                )
        browser.close()
    server.shutdown()

    if args.out:
        Path(args.out).write_text(json.dumps(summaries, indent=2), encoding="utf-8")
        print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
