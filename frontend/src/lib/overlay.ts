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

/** A produced rally span, as the segmenter drew it. Inclusive at both ends. */
export interface Span {
  start_frame: number;
  end_frame: number;
}

/**
 * Whether the playhead is inside a produced rally.
 *
 * **The overlay is suppressed outside one, and that is a correctness fix rather
 * than a cosmetic one.** The detector emits a position on every frame it
 * processes and never declines to answer: measured 2026-08-14 over all 80,936
 * rows, there are no null coordinates and no `visible = false`. So between
 * points, on a crowd shot, on a replay wipe or on an empty table, it still
 * reports a ball somewhere, and the marker skitters around the frame tracking
 * whatever the model found most ball-like.
 *
 * Drawing that is worse than useless. It asserts a ball is at a position when
 * there is no ball in the picture at all, on the one surface where a viewer
 * cannot check, and it makes a working tracker look broken.
 *
 * What the suppression costs, stated rather than hidden: the spans come from the
 * segmenter, whose boundary recall is 0.465 and precision 0.195. So the overlay
 * is now shown where a model believes a rally is. The UI says so. It is a
 * smaller claim than the one it replaces, which was that a ball was wherever
 * the detector pointed.
 */
export function insideSpan(spans: Span[], frame: number): Span | null {
  for (const span of spans) {
    if (frame >= span.start_frame && frame <= span.end_frame) return span;
  }
  return null;
}

/** Which aligned window a frame belongs to. */
export function chunkIndexFor(frame: number): number {
  return Math.floor(Math.max(0, frame) / CHUNK_FRAMES);
}

/**
 * How many people the skeleton layer draws per frame. A display filter, not
 * a detection change: the pose model reports everyone it sees, umpire and
 * background included, and this corpus is singles, so the two largest
 * figures by keypoint bounding box are the players. The readout states how
 * many more the model found, so the filter is disclosed rather than silent.
 * Doubles footage would need 4; there is none in the corpus.
 */
export const PLAYERS_DRAWN = 2;

/** The `count` largest people by keypoint bounding-box area, largest first. */
export function largestPeople<
  T extends { keypoints: readonly (readonly number[])[] },
>(people: readonly T[], count: number = PLAYERS_DRAWN): T[] {
  const area = (person: T): number => {
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const [x, y] of person.keypoints) {
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
    }
    return maxX <= minX || maxY <= minY ? 0 : (maxX - minX) * (maxY - minY);
  };
  return [...people].sort((a, b) => area(b) - area(a)).slice(0, count);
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

/**
 * How far the detected position moved between the previous frame and this one.
 *
 * Null when either frame has no detection, because a distance across a gap is
 * not a distance the ball travelled.
 *
 * **This is disclosure, not a filter.** The detector is measured at 87.9 percent
 * within one ball diameter, so roughly one frame in eight the marker is not on
 * the ball, and a viewer has no way to tell which frame they are looking at.
 * Showing the step lets them see it: a ball crossing the table moves tens of
 * pixels per frame, and a marker that jumped hundreds has almost certainly
 * latched onto something else. `FAILURE-MODES.md` section 2 records what it
 * latches onto, arena LEDs and a white object at a player's hip.
 *
 * Deliberately no threshold and no colour change here. Naming a number above
 * which a detection is "wrong" is a metric definition, it belongs to the project
 * owner, and it would have to be seeded before anyone looked at the
 * distribution. Reporting the quantity needs neither.
 */
export function stepIntoFrame(
  byFrame: Map<number, BallPoint>,
  frame: number,
): number | null {
  const here = byFrame.get(frame);
  const before = byFrame.get(frame - 1);
  if (!here || !before) return null;
  return Math.hypot(here.x_px - before.x_px, here.y_px - before.y_px);
}

/**
 * The span nearest to `frame` in `direction`, for jumping between rallies.
 *
 * Returns the span the playhead would land in, or null at either end. Used by
 * the `[` and `]` keys, matching what those keys do in the labeling tool, where
 * they step between marks.
 */
export function adjacentSpan(
  spans: Span[],
  frame: number,
  direction: 1 | -1,
): Span | null {
  const ordered = [...spans].sort((a, b) => a.start_frame - b.start_frame);
  if (direction === 1) {
    return ordered.find((s) => s.start_frame > frame) ?? null;
  }
  // Going back means the start of the span before this one, so that repeatedly
  // pressing it walks backwards rather than sticking at the current rally.
  const earlier = ordered.filter((s) => s.start_frame < frame - 1);
  return earlier.length ? earlier[earlier.length - 1] : null;
}

/** Index the fetched points once, so lookup during playback is not a scan. */
export function indexByFrame(points: BallPoint[]): Map<number, BallPoint> {
  return new Map(points.map((p) => [p.frame_idx, p]));
}

/**
 * COCO 17 skeleton edges by keypoint index, mirroring `SKELETON_EDGES` in
 * `backend/src/api/services/pose_track.py`. Data, not policy: which joints to
 * draw at which heatmap score is a display decision nothing has measured, so
 * there is no score threshold here and none should be added without one.
 */
export const SKELETON_EDGES: readonly [number, number][] = [
  [5, 7], [7, 9],
  [6, 8], [8, 10],
  [5, 6],
  [5, 11], [6, 12],
  [11, 12],
  [11, 13], [13, 15],
  [12, 14], [14, 16],
  [0, 5], [0, 6],
];

/** Index fetched pose frames once, so lookup during playback is not a scan. */
export function indexPosesByFrame<T extends { frame_idx: number }>(
  frames: T[],
): Map<number, T> {
  return new Map(frames.map((f) => [f.frame_idx, f]));
}
