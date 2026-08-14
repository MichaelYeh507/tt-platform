"use client";

/**
 * Frame arithmetic for an HTML5 `<video>`.
 *
 * The whole labeling measurement is a boundary offset in frames, so the mapping
 * between a frame index and a `currentTime` is load bearing. It was measured
 * rather than assumed, by `backend/scripts/measure_frame_identity.py`, against
 * clips carrying their own index encoded in the picture: over 120 backward
 * single steps at each of six keyframe intervals, Chromium showed the requested
 * frame 720 times out of 720.
 *
 * The offset is half a frame. The same harness swept it from 0.0 to 0.99 and
 * every value landed on the right frame, because a frame occupies its whole
 * presentation interval, so the convention has a full frame of margin either
 * way. Half is the middle of that margin rather than a value that mattered.
 */

/** Middle of the frame's presentation interval. See the module note. */
export const FRAME_CENTRE = 0.5;

export function frameToTime(frame: number, fps: number): number {
  return (frame + FRAME_CENTRE) / fps;
}

export function timeToFrame(time: number, fps: number): number {
  return Math.floor(time * fps);
}

/** Seconds as `M:SS.cc`, which is what a labeler reads while scrubbing. */
export function formatTimecode(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00.00";
  const minutes = Math.floor(seconds / 60);
  const rest = seconds - minutes * 60;
  return `${minutes}:${rest.toFixed(2).padStart(5, "0")}`;
}

/**
 * How long a seek may take before it is treated as never going to finish.
 *
 * A backward seek on a real 1080p labeling copy measures about 59 ms at p50, so
 * this is three orders of magnitude of headroom and is not a latency budget. It
 * is there because the alternative to a timeout is a promise that never
 * settles, which is what this module did until 2026-08-13. See the note on
 * `seekToFrame`.
 */
export const SEEK_TIMEOUT_MS = 2000;

/**
 * Near enough to the target that assigning `currentTime` would do nothing.
 *
 * A quarter of a frame. Two frames are a whole frame apart and a completed seek
 * leaves `currentTime` at the frame's own presentation timestamp, half a frame
 * from the value `frameToTime` asks for, so a quarter frame separates "already
 * showing this frame" from "showing it and asked for it again".
 */
function isAlreadyAt(video: HTMLVideoElement, target: number, fps: number) {
  return Math.abs(video.currentTime - target) < 0.25 / fps;
}

/** What a seek did. `failed` means the frame is not on screen and will not be. */
export type SeekOutcome = "seeked" | "already-there" | "failed";

/**
 * Events that mean the seek in flight will not complete.
 *
 * `error` is a media failure, `emptied` and `abort` are the element being torn
 * down or re-pointed. A 403 on a range request, which is what an expired ticket
 * gives, does not reliably raise any of them, so the timeout is the backstop
 * rather than the exception.
 */
const FAILURE_EVENTS = ["error", "emptied", "abort"] as const;

/**
 * Seek and resolve when the frame is actually on screen, or when it will not be.
 *
 * `seeked` fires when the media has moved, which is the event that matters for
 * stepping: measured p50 8.3 ms and p95 12.8 ms at the keyframe interval the
 * labeling copies use, against a 20 ms frame at 50 fps.
 *
 * **This resolved only on `seeked` until 2026-08-13, and two ordinary things
 * make that event never arrive.** Assigning `currentTime` the value the element
 * is already at is defined to do nothing, so it fires no event at all. And a
 * seek into a region the element cannot fetch, which is what an expired media
 * ticket produces, leaves the element seeking indefinitely. Either one left a
 * promise pending forever, and the caller in `LabelTool` holds a one-at-a-time
 * latch across the await, so a single unresolved seek killed every later seek
 * in the session while the frame counter went on moving. The tool looked alive
 * and would not move, and the only recovery was reloading the page.
 *
 * So it settles three ways rather than one, and says which, because the caller
 * has to be able to tell "the frame is up" from "the media is gone" in order to
 * fetch a fresh ticket rather than silently drop the request.
 */
export function seekToFrame(
  video: HTMLVideoElement,
  frame: number,
  fps: number,
  timeoutMs: number = SEEK_TIMEOUT_MS,
): Promise<SeekOutcome> {
  const target = frameToTime(frame, fps);

  return new Promise((resolve) => {
    if (!video.seeking && isAlreadyAt(video, target, fps)) {
      resolve("already-there");
      return;
    }

    let timer = 0;
    const settle = (outcome: SeekOutcome) => {
      window.clearTimeout(timer);
      video.removeEventListener("seeked", onSeeked);
      for (const event of FAILURE_EVENTS) {
        video.removeEventListener(event, onFailed);
      }
      resolve(outcome);
    };
    const onSeeked = () => settle("seeked");
    const onFailed = () => settle("failed");

    video.addEventListener("seeked", onSeeked);
    for (const event of FAILURE_EVENTS) {
      video.addEventListener(event, onFailed);
    }
    timer = window.setTimeout(() => settle("failed"), timeoutMs);

    video.currentTime = target;
  });
}

export function clampFrame(frame: number, first: number, last: number): number {
  return Math.min(Math.max(frame, first), last);
}
