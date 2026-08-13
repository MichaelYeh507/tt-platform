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
 * Seek and resolve when the frame is actually on screen.
 *
 * `seeked` fires when the media has moved, which is the event that matters for
 * stepping: measured p50 8.3 ms and p95 12.8 ms at the keyframe interval the
 * labeling copies use, against a 20 ms frame at 50 fps.
 */
export function seekToFrame(
  video: HTMLVideoElement,
  frame: number,
  fps: number,
): Promise<void> {
  return new Promise((resolve) => {
    const done = () => {
      video.removeEventListener("seeked", done);
      resolve();
    };
    video.addEventListener("seeked", done);
    video.currentTime = frameToTime(frame, fps);
  });
}

export function clampFrame(frame: number, first: number, last: number): number {
  return Math.min(Math.max(frame, first), last);
}
