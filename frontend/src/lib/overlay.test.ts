/**
 * The overlay arithmetic.
 *
 * The assertions that matter here are the negative ones. Most of this file is
 * proving that nothing is drawn where nothing was detected, which is a property
 * a screenshot cannot show you: an overlay that interpolates looks *better*
 * than one that does not, right up until someone asks what the ball was doing
 * on a frame the detector missed.
 */

import { describe, expect, it } from "vitest";

import {
  BOUNCE_HOLD_FRAMES,
  CHUNK_FRAMES,
  PLAYERS_DRAWN,
  TRAIL_FRAMES,
  activeBounces,
  chunkIndexFor,
  chunkRange,
  fitContain,
  indexByFrame,
  insideSpan,
  adjacentSpan,
  largestPeople,
  pointAtFrame,
  project,
  stepIntoFrame,
  trailSegments,
} from "./overlay";
import type { BallPoint, BounceMark } from "./api";

const point = (frame: number, x = frame * 10, y = frame * 2): BallPoint => ({
  frame_idx: frame,
  x_px: x,
  y_px: y,
});

const bounce = (frame: number, placeable = true): BounceMark => ({
  frame_idx: frame,
  x_m: 0.5,
  y_m: 1.2,
  side: "near",
  x_px: placeable ? 100 : null,
  y_px: placeable ? 200 : null,
});

describe("pointAtFrame", () => {
  const byFrame = indexByFrame([point(10), point(11), point(13)]);

  it("returns the position on the frame asked for", () => {
    expect(pointAtFrame(byFrame, 11)?.x_px).toBe(110);
  });

  /** The single most important assertion in this file. */
  it("returns null on a frame the detector missed", () => {
    expect(pointAtFrame(byFrame, 12)).toBeNull();
  });

  it("does not fall back to the nearest frame", () => {
    expect(pointAtFrame(byFrame, 12)).toBeNull();
    expect(pointAtFrame(byFrame, 9)).toBeNull();
    expect(pointAtFrame(byFrame, 100)).toBeNull();
  });
});

describe("trailSegments", () => {
  it("returns one run when every frame has a detection", () => {
    const byFrame = indexByFrame([point(8), point(9), point(10)]);
    const segments = trailSegments(byFrame, 10, 4);
    expect(segments).toHaveLength(1);
    expect(segments[0].map((p) => p.frame_idx)).toEqual([8, 9, 10]);
  });

  /**
   * The reason this function exists at all.
   *
   * Frames 40 and 44 both have positions and 41 to 43 do not. Stroking one
   * polyline through both would draw a straight line across four frames of
   * footage where nothing was observed, which is interpolation by another
   * route.
   */
  it("breaks the trail across missing frames rather than joining them", () => {
    const byFrame = indexByFrame([point(40), point(44), point(45)]);
    const segments = trailSegments(byFrame, 45, 6);

    expect(segments).toHaveLength(2);
    expect(segments[0].map((p) => p.frame_idx)).toEqual([40]);
    expect(segments[1].map((p) => p.frame_idx)).toEqual([44, 45]);
  });

  it("keeps an isolated detection as a run of one", () => {
    const byFrame = indexByFrame([point(5)]);
    const segments = trailSegments(byFrame, 8, 5);
    expect(segments).toEqual([[point(5)]]);
  });

  it("returns nothing when the window is empty", () => {
    expect(trailSegments(indexByFrame([]), 100)).toEqual([]);
  });

  it("returns runs oldest first, so alpha can fade along them", () => {
    const byFrame = indexByFrame([point(1), point(2), point(6), point(7)]);
    const segments = trailSegments(byFrame, 7, 8);
    expect(segments[0][0].frame_idx).toBe(1);
    expect(segments[1][0].frame_idx).toBe(6);
  });

  it("looks back exactly `length` frames and no further", () => {
    const byFrame = indexByFrame([point(0), point(10)]);
    const segments = trailSegments(byFrame, 10, 5);
    expect(segments.flat().map((p) => p.frame_idx)).toEqual([10]);
  });

  it("defaults to TRAIL_FRAMES", () => {
    const byFrame = indexByFrame(
      Array.from({ length: 40 }, (_, i) => point(i)),
    );
    const segments = trailSegments(byFrame, 30);
    expect(segments.flat()).toHaveLength(TRAIL_FRAMES + 1);
  });
});

describe("activeBounces", () => {
  const bounces = [bounce(100), bounce(400)];

  it("shows a bounce while the playhead is near it", () => {
    expect(activeBounces(bounces, 100)).toHaveLength(1);
    expect(activeBounces(bounces, 100 + BOUNCE_HOLD_FRAMES)).toHaveLength(1);
  });

  it("hides it once the playhead has passed the hold", () => {
    expect(activeBounces(bounces, 100 + BOUNCE_HOLD_FRAMES + 1)).toHaveLength(0);
  });

  it("shows it slightly before the contact as well as after", () => {
    expect(activeBounces(bounces, 100 - BOUNCE_HOLD_FRAMES)).toHaveLength(1);
  });

  it("reports a signed distance so the marker can animate through it", () => {
    const [active] = activeBounces(bounces, 96);
    expect(active.distance).toBe(4);
    const [after] = activeBounces(bounces, 104);
    expect(after.distance).toBe(-4);
  });

  /**
   * A bounce with no pixel still comes back.
   *
   * Filtering it out here would make it invisible to the readout too, and
   * "we found a bounce and cannot place it on the image" is a different
   * statement from "there was no bounce". The drawing code skips it; this
   * function does not.
   */
  it("keeps a bounce that has no pixel to be drawn at", () => {
    const active = activeBounces([bounce(50, false)], 50);
    expect(active).toHaveLength(1);
    expect(active[0].bounce.x_px).toBeNull();
  });
});

describe("insideSpan", () => {
  const spans = [
    { start_frame: 100, end_frame: 200 },
    { start_frame: 400, end_frame: 450 },
  ];

  it("finds the span the playhead is in", () => {
    expect(insideSpan(spans, 150)?.start_frame).toBe(100);
    expect(insideSpan(spans, 420)?.start_frame).toBe(400);
  });

  it("includes both ends", () => {
    expect(insideSpan(spans, 100)).not.toBeNull();
    expect(insideSpan(spans, 200)).not.toBeNull();
  });

  /**
   * The case the suppression exists for.
   *
   * Between points the detector still reports a position, because it never
   * declines to answer, so an overlay that trusted the detection alone would
   * draw a ball skittering around a crowd shot.
   */
  it("returns null between points", () => {
    expect(insideSpan(spans, 250)).toBeNull();
    expect(insideSpan(spans, 300)).toBeNull();
  });

  it("returns null before the first rally and after the last", () => {
    expect(insideSpan(spans, 0)).toBeNull();
    expect(insideSpan(spans, 99)).toBeNull();
    expect(insideSpan(spans, 451)).toBeNull();
    expect(insideSpan(spans, 99999)).toBeNull();
  });

  it("returns null when the video has no produced rallies at all", () => {
    expect(insideSpan([], 150)).toBeNull();
  });
});

describe("stepIntoFrame", () => {
  const byFrame = indexByFrame([
    { frame_idx: 10, x_px: 100, y_px: 100 },
    { frame_idx: 11, x_px: 130, y_px: 140 },
    { frame_idx: 13, x_px: 200, y_px: 200 },
  ]);

  it("measures the move from the previous frame", () => {
    expect(stepIntoFrame(byFrame, 11)).toBeCloseTo(50);
  });

  /** A distance across a gap is not a distance the ball travelled. */
  it("returns null when the previous frame has no detection", () => {
    expect(stepIntoFrame(byFrame, 13)).toBeNull();
  });

  it("returns null when this frame has no detection", () => {
    expect(stepIntoFrame(byFrame, 12)).toBeNull();
  });

  it("returns null at the very first frame it knows about", () => {
    expect(stepIntoFrame(byFrame, 10)).toBeNull();
  });

  /**
   * It reports and does not judge. Naming a pixel distance above which a
   * detection is wrong is a metric definition and belongs to the owner, so the
   * function has no threshold parameter to pass one through.
   */
  it("takes no threshold", () => {
    expect(stepIntoFrame.length).toBe(2);
  });
});

describe("adjacentSpan", () => {
  const spans = [
    { start_frame: 100, end_frame: 200 },
    { start_frame: 400, end_frame: 450 },
    { start_frame: 900, end_frame: 950 },
  ];

  it("finds the next rally forward", () => {
    expect(adjacentSpan(spans, 250, 1)?.start_frame).toBe(400);
  });

  it("finds the previous rally backward", () => {
    expect(adjacentSpan(spans, 500, -1)?.start_frame).toBe(400);
  });

  /** Repeated presses must walk, not stick on the rally already playing. */
  it("steps past the rally the playhead is sitting at the start of", () => {
    expect(adjacentSpan(spans, 400, -1)?.start_frame).toBe(100);
  });

  it("returns null at each end", () => {
    expect(adjacentSpan(spans, 950, 1)).toBeNull();
    expect(adjacentSpan(spans, 0, -1)).toBeNull();
  });

  it("copes with spans arriving out of order", () => {
    const jumbled = [spans[2], spans[0], spans[1]];
    expect(adjacentSpan(jumbled, 250, 1)?.start_frame).toBe(400);
  });

  it("returns null when the video has no produced rallies", () => {
    expect(adjacentSpan([], 100, 1)).toBeNull();
  });
});

describe("chunking", () => {
  it("puts a frame in its aligned window", () => {
    expect(chunkIndexFor(0)).toBe(0);
    expect(chunkIndexFor(CHUNK_FRAMES - 1)).toBe(0);
    expect(chunkIndexFor(CHUNK_FRAMES)).toBe(1);
  });

  it("floors a negative frame into the first window", () => {
    expect(chunkIndexFor(-5)).toBe(0);
  });

  it("returns an inclusive range that tiles without gaps or overlap", () => {
    const first = chunkRange(0);
    const second = chunkRange(1);
    expect(first).toEqual({ from: 0, to: CHUNK_FRAMES - 1 });
    expect(second.from).toBe(first.to + 1);
  });

  /** The API refuses a window wider than 6000 frames, so this must stay under. */
  it("requests a window the API will accept", () => {
    expect(CHUNK_FRAMES).toBeLessThanOrEqual(6000);
  });
});

describe("fitContain", () => {
  it("maps a 16:9 source into a 16:9 box with no letterbox", () => {
    const fit = fitContain(1920, 1080, 960, 540);
    expect(fit.scale).toBeCloseTo(0.5);
    expect(fit.offsetX).toBe(0);
    expect(fit.offsetY).toBe(0);
  });

  it("letterboxes top and bottom in a taller box", () => {
    const fit = fitContain(1920, 1080, 960, 1000);
    expect(fit.scale).toBeCloseTo(0.5);
    expect(fit.offsetX).toBe(0);
    expect(fit.offsetY).toBeCloseTo(230);
  });

  it("pillarboxes left and right in a wider box", () => {
    const fit = fitContain(1920, 1080, 2000, 540);
    expect(fit.scale).toBeCloseTo(0.5);
    expect(fit.offsetY).toBe(0);
    expect(fit.offsetX).toBeCloseTo(520);
  });

  it("degrades to identity rather than dividing by zero", () => {
    expect(fitContain(0, 0, 100, 100)).toEqual({
      scale: 1,
      offsetX: 0,
      offsetY: 0,
    });
  });

  it("puts a source corner on the box corner", () => {
    const fit = fitContain(1920, 1080, 960, 540);
    expect(project({ x_px: 0, y_px: 0 }, fit)).toEqual({ x: 0, y: 0 });
    expect(project({ x_px: 1920, y_px: 1080 }, fit)).toEqual({
      x: 960,
      y: 540,
    });
  });

  it("puts a centred source pixel at the centre of a letterboxed box", () => {
    const fit = fitContain(1920, 1080, 960, 1000);
    const centre = project({ x_px: 960, y_px: 540 }, fit);
    expect(centre.x).toBeCloseTo(480);
    expect(centre.y).toBeCloseTo(500);
  });
});

describe("largestPeople", () => {
  /** A person as a square of the given side, anchored at (x, y). */
  const person = (x: number, y: number, side: number) => ({
    keypoints: [
      [x, y, 0.5],
      [x + side, y, 0.5],
      [x + side, y + side, 0.5],
      [x, y + side, 0.5],
    ],
  });

  it("keeps the two largest figures, the players in singles footage", () => {
    const players = [person(100, 100, 300), person(1400, 100, 280)];
    const umpire = person(800, 300, 120);
    const crowd = person(50, 20, 40);
    const kept = largestPeople([crowd, players[0], umpire, players[1]]);
    expect(kept).toHaveLength(PLAYERS_DRAWN);
    expect(kept).toEqual([players[0], players[1]]);
  });

  it("returns everyone when the model found no more than the cap", () => {
    const two = [person(0, 0, 100), person(500, 0, 90)];
    expect(largestPeople(two)).toEqual(two);
    expect(largestPeople([])).toEqual([]);
  });

  it("does not mutate the input order", () => {
    const people = [person(0, 0, 10), person(0, 0, 200), person(0, 0, 100)];
    const before = [...people];
    largestPeople(people);
    expect(people).toEqual(before);
  });
});
