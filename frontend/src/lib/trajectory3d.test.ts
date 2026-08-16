/**
 * The segmentation arithmetic. The property every test guards: breaking is
 * allowed, removing is not. Every input point must appear in the output, and
 * the count assertions are what would catch a "simplification" that starts
 * dropping stray points, which is the competitor behaviour this module's
 * docstring names.
 */

import { describe, expect, it } from "vitest";

import {
  breaksBetween,
  splitByFloor,
  splitIntoArcs,
  type PathPoint,
} from "./trajectory3d";

const p = (frame: number | null, z = 1.0): PathPoint => ({
  x: frame ?? 0,
  y: 0,
  z,
  frame,
});

describe("breaksBetween", () => {
  it("connects adjacent frames with no bounce between", () => {
    expect(breaksBetween(p(10), p(11), [])).toBe(false);
  });

  it("breaks across a frame gap, which must render as a gap", () => {
    expect(breaksBetween(p(10), p(12), [])).toBe(true);
  });

  it("breaks when either frame is unknown, because a stroke asserts adjacency", () => {
    expect(breaksBetween(p(null), p(11), [])).toBe(true);
    expect(breaksBetween(p(10), p(null), [])).toBe(true);
  });

  it("breaks after the point carrying the bounce frame", () => {
    // Bounce at 10: the arc ends at the contact, so 10 -> 11 breaks and
    // 9 -> 10 does not.
    expect(breaksBetween(p(10), p(11), [10])).toBe(true);
    expect(breaksBetween(p(9), p(10), [10])).toBe(false);
  });

  it("ignores bounces outside the pair", () => {
    expect(breaksBetween(p(10), p(11), [5, 40])).toBe(false);
  });
});

describe("splitIntoArcs", () => {
  it("keeps a clean run whole", () => {
    const points = [p(1), p(2), p(3)];
    expect(splitIntoArcs(points, [])).toEqual([points]);
  });

  it("splits at a gap without bridging or dropping", () => {
    const arcs = splitIntoArcs([p(1), p(2), p(9), p(10)], []);
    expect(arcs.map((a) => a.map((q) => q.frame))).toEqual([
      [1, 2],
      [9, 10],
    ]);
  });

  it("splits at a bounce so the contact ends its arc", () => {
    const arcs = splitIntoArcs([p(1), p(2), p(3), p(4)], [2]);
    expect(arcs.map((a) => a.map((q) => q.frame))).toEqual([
      [1, 2],
      [3, 4],
    ]);
  });

  it("a detector-jump shaped input yields a stray point, not a stroke", () => {
    // Frames 5..7 continuous, then a lone point after a gap, then more.
    const arcs = splitIntoArcs([p(5), p(6), p(7), p(20), p(30), p(31)], []);
    expect(arcs.map((a) => a.length)).toEqual([3, 1, 2]);
  });

  it("never loses a point, whatever the breaks", () => {
    const points = [p(null), p(1), p(2), p(7), p(null), p(9)];
    const arcs = splitIntoArcs(points, [1]);
    expect(arcs.flat()).toHaveLength(points.length);
    expect(arcs.flat()).toEqual(points);
  });
});

describe("splitByFloor", () => {
  it("keeps one side in one run", () => {
    const runs = splitByFloor([p(1, 0.5), p(2, 0.6)]);
    expect(runs).toHaveLength(1);
    expect(runs[0].below).toBe(false);
  });

  it("duplicates the junction so the colours meet at the crossing", () => {
    const runs = splitByFloor([p(1, 0.5), p(2, -0.2), p(3, 0.4)]);
    expect(runs.map((r) => r.below)).toEqual([false, true, false]);
    // The crossing points appear at the end of one run and the start of the
    // next; total length grows by one per crossing, nothing is lost.
    expect(runs.flatMap((r) => r.run)).toHaveLength(3 + 2);
  });

  it("a lone sub floor point survives as a singleton run", () => {
    const runs = splitByFloor([p(1, -0.5)]);
    expect(runs).toEqual([{ run: [p(1, -0.5)], below: true }]);
  });
});
