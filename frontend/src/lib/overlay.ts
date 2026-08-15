"use client";

/**
 * The arithmetic behind the ball overlay, with no canvas and no React in it.
 *
 * Spec section 9 asks the match page for a trajectory overlay and bounce markers
 * on the video. This is the part of that which can be tested, kept separate
 * from the drawing for exactly that reason.
 *
 * **The rule the whole module is built around: a frame with no detection draws
 * nothing.** Not a held-over previous position, not a point interpolated from
 * its neighbours, not a fade. The detector missed the ball on that frame and
 * the overlay says so by being empty, because the alternative puts an invented
 * ball on real footage where a viewer has no way to tell it from an observed
 * one. A smooth arc across a gap is more convincing than the truth, which is
 * precisely why it is not allowed here.
 *
 * That rule has a second, less obvious consequence, which `trailSegments`
 * exists for: the trail may not be drawn as one polyline through every point it
 * has. Joining frame 40 to frame 44 across four missing frames draws a straight
 * line the ball never travelled. The trail breaks instead.
 */

import type { BallPoint, BounceMark } from "@/lib/api";

/**
 * How many frames of trail to draw behind the ball.
 *
 * At 50 fps this is a fifth of a second, which is long enough to read the
 * direction of travel and short enough not to loop back on itself during a
 * rally. It is a display choice and nothing measures it, so it is a named
 * constant rather than a number inline in the drawing code.
 */
export const TRAIL_FRAMES = 10;

/**
 * How long a bounce marker stays up, in frames either side of the bounce.
 *
 * Symmetric, so the marker appears slightly before the contact and reads as
 * anticipating it rather than reacting to it. About a third of a second at
 * 50 fps.
 */
export const BOUNCE_HOLD_FRAMES = 16;

/** Frames per fetched window. Must not exceed the API's `MAX_SPAN_FRAMES`. */
export const CHUNK_FRAMES = 3000;

/** Which aligned window a frame belongs to. */
export function chunkIndexFor(frame: number): number {
  return Math.floor(Math.max(0, frame) / CHUNK_FRAMES);
}

/** The inclusive frame range of a window. */
export function chunkRange(index: number): { from: number; to: number } {
  const from = index * CHUNK_FRAMES;
  return { from, to: from + CHUNK_FRAMES - 1 };
}

/**
 * The position on exactly this frame, or null.
 *
 * Exact match only. There is deliberately no tolerance parameter: a tolerance
 * is interpolation wearing a different name, and the caller that wanted one
 * would be asking to draw the ball where it was not.
 */
export function pointAtFrame(
  byFrame: Map<number, BallPoint>,
  frame: number,
): BallPoint | null {
  return byFrame.get(frame) ?? null;
}

/**
 * The trail behind `frame`, split wherever the detector missed a frame.
 *
 * Returns runs of frame-adjacent points, oldest first, each of which may be
 * stroked as one polyline. A run of length one is returned rather than dropped,
 * because an isolated detection is a real observation and a caller may want to
 * mark it; it simply has no line to draw.
 */
export function trailSegments(
  byFrame: Map<number, BallPoint>,
  frame: number,
  length: number = TRAIL_FRAMES,
): BallPoint[][] {
  const segments: BallPoint[][] = [];
  let current: BallPoint[] = [];

  for (let f = frame - length; f <= frame; f += 1) {
    const point = byFrame.get(f);
    if (point) {
      current.push(point);
    } else if (current.length) {
      segments.push(current);
      current = [];
    }
  }
  if (current.length) segments.push(current);
  return segments;
}

/** Bounces near enough to `frame` to be on screen, with how near, signed. */
export function activeBounces(
  bounces: BounceMark[],
  frame: number,
  hold: number = BOUNCE_HOLD_FRAMES,
): { bounce: BounceMark; distance: number }[] {
  return bounces
    .filter((b) => Math.abs(b.frame_idx - frame) <= hold)
    .map((bounce) => ({ bounce, distance: bounce.frame_idx - frame }));
}

/**
 * How the source image maps onto the box it is drawn in, `object-contain` style.
 *
 * The canvas sits over a `<video>` whose intrinsic size is 1920x1080 while its
 * box is whatever the layout gives it. Detections are in source pixels, so
 * every drawn position goes through this. Getting it wrong puts the ball near
 * the ball, which looks like a tracking error rather than a bug.
 *
 * Letterboxing is handled rather than assumed away: the corpus is uniformly
 * 16:9 today, but a card that happens to be 16:9 is not a guarantee, and an
 * overlay silently offset by a black bar is a hard thing to see in a screenshot.
 */
export function fitContain(
  sourceWidth: number,
  sourceHeight: number,
  boxWidth: number,
  boxHeight: number,
): { scale: number; offsetX: number; offsetY: number } {
  if (sourceWidth <= 0 || sourceHeight <= 0) {
    return { scale: 1, offsetX: 0, offsetY: 0 };
  }
  const scale = Math.min(boxWidth / sourceWidth, boxHeight / sourceHeight);
  return {
    scale,
    offsetX: (boxWidth - sourceWidth * scale) / 2,
    offsetY: (boxHeight - sourceHeight * scale) / 2,
  };
}

/** A source pixel in box coordinates. */
export function project(
  point: { x_px: number; y_px: number },
  fit: { scale: number; offsetX: number; offsetY: number },
): { x: number; y: number } {
  return {
    x: point.x_px * fit.scale + fit.offsetX,
    y: point.y_px * fit.scale + fit.offsetY,
  };
}

/** Index the fetched points once, so lookup during playback is not a scan. */
export function indexByFrame(points: BallPoint[]): Map<number, BallPoint> {
  return new Map(points.map((p) => [p.frame_idx, p]));
}
