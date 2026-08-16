/**
 * The illustrative fit arithmetic. The properties these tests guard:
 *
 *   - a fit exists only where a quadratic is supportable, and everywhere else
 *     the caller falls back to the raw rendering;
 *   - a genuine parabola comes back unchanged, so the fabrication is bounded
 *     by "what a quadratic can express" rather than free-form;
 *   - the input is never mutated and every sample stays inside the segment's
 *     own frame range, so the playhead cut works identically on fitted and
 *     raw points.
 */

import { describe, expect, it } from "vitest";

import {
  GRAVITY_MPS2,
  ISOLATED_JUMP_PX,
  MAX_PLAUSIBLE_SPEED_MPS,
  applyHomography,
  dropIsolated,
  fitArc,
  fitInput,
  smoothTrace,
  splitAtScreenLows,
} from "./arcFit";
import type { PathPoint } from "./trajectory3d";

/** A perfect ballistic-shaped segment: z quadratic in frame, x linear. */
const parabola = (frames: number[]): PathPoint[] =>
  frames.map((frame) => ({
    x: 0.1 * frame,
    y: 0.5,
    z: 1.0 + 0.2 * frame - 0.01 * frame * frame,
    frame,
  }));

describe("fitArc", () => {
  it("returns null below three framed points", () => {
    expect(fitArc([])).toBeNull();
    expect(fitArc(parabola([1]))).toBeNull();
    expect(fitArc(parabola([1, 2]))).toBeNull();
  });

  it("returns null when frames are not three distinct values", () => {
    const twoFrames = [...parabola([1, 2]), ...parabola([2])];
    expect(fitArc(twoFrames)).toBeNull();
  });

  it("ignores points with no frame, and they alone cannot support a fit", () => {
    const unframed: PathPoint[] = [
      { x: 0, y: 0, z: 1, frame: null },
      { x: 1, y: 0, z: 1, frame: null },
      { x: 2, y: 0, z: 1, frame: null },
    ];
    expect(fitArc(unframed)).toBeNull();
  });

  it("reproduces a genuine parabola exactly", () => {
    const points = parabola([4, 5, 6, 7, 8]);
    const fit = fitArc(points)!;
    expect(fit).toHaveLength(points.length);
    for (let i = 0; i < points.length; i++) {
      expect(fit[i].frame).toBe(points[i].frame);
      expect(fit[i].x).toBeCloseTo(points[i].x, 9);
      expect(fit[i].y).toBeCloseTo(points[i].y, 9);
      expect(fit[i].z).toBeCloseTo(points[i].z, 9);
    }
  });

  it("stays well conditioned at broadcast-scale frame numbers", () => {
    const points = parabola([30000, 30001, 30002, 30003, 30004]);
    const fit = fitArc(points)!;
    for (let i = 0; i < points.length; i++) {
      expect(fit[i].z).toBeCloseTo(points[i].z, 6);
    }
  });

  it("samples one point per frame across the segment's own range", () => {
    const fit = fitArc(parabola([10, 11, 12, 13]))!;
    expect(fit.map((s) => s.frame)).toEqual([10, 11, 12, 13]);
  });

  it("does not mutate its input", () => {
    const points = parabola([1, 2, 3]);
    const before = JSON.stringify(points);
    fitArc(points);
    expect(JSON.stringify(points)).toBe(before);
  });

  it("honours a two sided pin exactly at both boundary frames", () => {
    const points = parabola([10, 11, 12, 13, 14]);
    const start = { x: -1, y: 0.4, z: 0.76 };
    const end = { x: 2, y: 0.6, z: 0.76 };
    const fit = fitArc(points, { start, end })!;
    expect(fit[0]).toMatchObject({ ...start, frame: 10 });
    expect(fit[fit.length - 1]).toMatchObject({ ...end, frame: 14 });
  });

  it("honours a one sided pin exactly and still fits the rest", () => {
    const points = parabola([0, 1, 2, 3, 4]);
    const last = points[points.length - 1];
    // A pin near the data, which is what the renderer produces: a bounce
    // placement sits close to the measured points either side of a contact.
    const end = { x: last.x, y: last.y, z: last.z - 0.15 };
    const fit = fitArc(points, { end })!;
    expect(fit[fit.length - 1]).toMatchObject({ ...end, frame: 4 });
    // The unpinned end is still least squares, so it stays near the data
    // rather than being dragged toward the pin.
    expect(Math.abs(fit[0].z - points[0].z)).toBeLessThan(0.15);
  });

  describe("ballistic height", () => {
    /** Points with timestamps, systematically LOW z, as the reconstruction
        really produces (measured median 0.299 m against a 0.76 m table). */
    const lowTimed = (frames: number[], fps: number) =>
      frames.map((frame) => ({
        x: 0.1 * frame,
        y: 0,
        z: 0.3,
        frame,
        t: frame / fps,
      }));

    it("between two pinned contacts the height is gravity and time alone", () => {
      const fps = 50;
      const points = lowTimed([0, 2, 4, 6, 8, 10], fps);
      const pin = { x: 0, y: 0, z: 0.76 };
      const fit = fitArc(points, { start: pin, end: pin }, 1, true)!;
      const T = 10 / fps;
      const apex = (GRAVITY_MPS2 * T * T) / 8;
      // Endpoints on the pins, apex exactly g T^2 / 8 above them, and the
      // measured z (0.3, below the table) ignored entirely.
      expect(fit[0].z).toBeCloseTo(0.76, 9);
      expect(fit[fit.length - 1].z).toBeCloseTo(0.76, 9);
      expect(fit[5].z).toBeCloseTo(0.76 + apex, 6);
      for (const s of fit) expect(s.z).toBeGreaterThanOrEqual(0.76 - 1e-9);
    });

    it("with one pin the curvature is fixed at -g and the pin is honoured", () => {
      const fps = 50;
      const points = lowTimed([0, 1, 2, 3, 4, 5, 6], fps);
      const pin = { x: 0.6, y: 0, z: 0.76 };
      const fit = fitArc(points, { end: pin }, 1, true)!;
      expect(fit[fit.length - 1].z).toBeCloseTo(0.76, 9);
      // Second difference of z over equal frame steps is -g dt^2.
      const dt = 1 / fps;
      const secondDiff = fit[2].z - 2 * fit[1].z + fit[0].z;
      expect(secondDiff).toBeCloseTo(-GRAVITY_MPS2 * dt * dt, 6);
    });

    it("without timestamps or without pins the least squares height stands", () => {
      const noTime = lowTimed([0, 1, 2, 3, 4], 50).map(
        ({ t: _t, ...p }) => p,
      );
      const pin = { x: 0, y: 0, z: 0.76 };
      const timedButUnpinned = lowTimed([0, 1, 2, 3, 4], 50);
      const a = fitArc(noTime, { start: pin, end: pin }, 1, true);
      const b = fitArc(timedButUnpinned, undefined, 1, true)!;
      // No timestamps: the pins are still honoured, by least squares.
      expect(a![0].z).toBeCloseTo(0.76, 9);
      // No pins: the fit follows the (low) data, ballistic or not.
      expect(b[2].z).toBeCloseTo(0.3, 6);
    });
  });

  it("rejects a fit that balloons outside its own data and pins", () => {
    // Constant interior height pinned to the floor at both ends: the least
    // squares quadratic through those pins overshoots far above anything
    // measured, and the fit must refuse rather than draw a curve through
    // empty space. The caller then renders the segment raw.
    const points: PathPoint[] = Array.from({ length: 21 }, (_, f) => ({
      x: 0,
      y: 0,
      z: 4,
      frame: f,
    }));
    const pin = { x: 0, y: 0, z: 0 };
    expect(fitArc(points, { start: pin, end: pin })).toBeNull();
  });

  it("a pin consistent with a genuine parabola leaves it unchanged", () => {
    const points = parabola([5, 6, 7, 8, 9]);
    const fit = fitArc(points, {
      start: { x: points[0].x, y: points[0].y, z: points[0].z },
      end: {
        x: points[points.length - 1].x,
        y: points[points.length - 1].y,
        z: points[points.length - 1].z,
      },
    })!;
    for (let i = 0; i < points.length; i++) {
      expect(fit[i].z).toBeCloseTo(points[i].z, 9);
      expect(fit[i].x).toBeCloseTo(points[i].x, 9);
    }
  });

  it("a fully pinned three point segment degrades to the line between pins", () => {
    // Three points, two of them pinned, leaves one interior point; the fit
    // must still honour both pins whatever the interior point does.
    const wild: PathPoint[] = [
      { x: 0, y: 0, z: 0.76, frame: 1 },
      { x: 5, y: 5, z: 9, frame: 2 },
      { x: 2, y: 0, z: 0.76, frame: 3 },
    ];
    const start = { x: 0, y: 0, z: 0.76 };
    const end = { x: 2, y: 0, z: 0.76 };
    const fit = fitArc(wild, { start, end })!;
    expect(fit[0]).toMatchObject(start);
    expect(fit[2]).toMatchObject(end);
  });

  it("denser sampling keeps the endpoints exactly on the boundary frames", () => {
    const points = parabola([10, 11, 12, 13]);
    const fit = fitArc(points, undefined, 4)!;
    expect(fit).toHaveLength(13);
    expect(fit[0].frame).toBe(10);
    expect(fit[fit.length - 1].frame).toBe(13);
    // Pins are honoured at any density.
    const pinned = fitArc(points, { end: { x: 1, y: 2, z: 0.76 } }, 4)!;
    expect(pinned[pinned.length - 1]).toMatchObject({
      x: 1,
      y: 2,
      z: 0.76,
      frame: 13,
    });
  });

  it("pulls a jittered point toward the quadratic rather than through it", () => {
    const clean = parabola([0, 1, 2, 3, 4, 5, 6]);
    const jittered = clean.map((p, i) =>
      i === 3 ? { ...p, z: p.z + 2.0 } : p,
    );
    const fit = fitArc(jittered)!;
    // The fit must not chase the jump: at the jittered frame it lands far
    // from the outlier and near the clean curve, which is the whole point of
    // the illustrative mode and also why it is fabrication.
    const err = Math.abs(fit[3].z - jittered[3].z);
    const errClean = Math.abs(fit[3].z - clean[3].z);
    expect(errClean).toBeLessThan(err);
  });
});

describe("applyHomography", () => {
  it("applies the projective divide", () => {
    // Scale by 2 with a projective row: w = 0.5 at (2, 0), so the scaled
    // point doubles again.
    const h = [
      [2, 0, 0],
      [0, 2, 0],
      [0, -0, 1],
    ];
    expect(applyHomography(h, 3, 4)).toEqual({ x: 6, y: 8 });
    const projective = [
      [1, 0, 0],
      [0, 1, 0],
      [0.25, 0, 0.5],
    ];
    // w = 0.25*2 + 0.5 = 1, so the point passes through unchanged.
    expect(applyHomography(projective, 2, 1)).toEqual({ x: 2, y: 1 });
  });

  it("returns null on a degenerate w rather than dividing by it", () => {
    const h = [
      [1, 0, 0],
      [0, 1, 0],
      [0, 0, 0],
    ];
    expect(applyHomography(h, 1, 1)).toBeNull();
  });
});

describe("dropIsolated", () => {
  const px = (pairs: [number, number][]) =>
    pairs.map(([x, y], i) => ({ x, y, frame: i }));

  it("drops a point far from BOTH neighbours and keeps their rule's survivors", () => {
    const points = px([
      [0, 0],
      [10, 0],
      [500, 500],
      [20, 0],
      [30, 0],
    ]);
    const kept = dropIsolated(points);
    expect(kept.map((p) => p.frame)).toEqual([0, 1, 3, 4]);
  });

  it("drops interior points of motion faster than the threshold, the rule's known cost", () => {
    // Adopted verbatim, and this is what verbatim costs: consecutive steps
    // of 200 px per frame are a genuine fast ball, and the 80 px rule eats
    // the interior of the run. Their trail breaks on smashes for the same
    // reason. Recorded here so the behaviour is a documented choice rather
    // than a surprise.
    const points = px([
      [0, 0],
      [200, 0],
      [400, 0],
      [600, 0],
    ]);
    expect(
      dropIsolated(points, ISOLATED_JUMP_PX).map((p) => p.frame),
    ).toEqual([0, 3]);
  });

  it("always keeps endpoints", () => {
    const points = px([
      [0, 0],
      [500, 500],
      [1000, 1000],
    ]);
    // Middle is 700+ px from both neighbours and goes; the wild endpoints
    // stay, because one neighbour can never convict an endpoint.
    expect(dropIsolated(points).map((p) => p.frame)).toEqual([0, 2]);
  });
});

describe("splitAtScreenLows", () => {
  /** yPx grows downward, so a hop is up-then-down in image terms: yPx falls
      toward the apex and rises back toward the table. This shape has its
      apex (yPx minimum) at `peakAt` and no interior screen low. */
  const vee = (peakAt: number, length: number) =>
    Array.from({ length }, (_, i) => ({
      yPx: 300 + 10 * Math.abs(i - peakAt),
      frame: i,
    }));

  it("cuts at the screen low and chains the hops at it", () => {
    // Two hops meeting at a low: yPx rises to a max at index 10 then falls.
    const run = Array.from({ length: 21 }, (_, i) => ({
      yPx: 300 + 10 * (10 - Math.abs(i - 10)),
      frame: i,
    }));
    const hops = splitAtScreenLows(run, 3);
    expect(hops).toHaveLength(2);
    expect(hops[0][hops[0].length - 1].frame).toBe(10);
    expect(hops[1][0].frame).toBe(10);
  });

  it("returns one segment when there is no interior low", () => {
    const hops = splitAtScreenLows(vee(5, 11), 3);
    expect(hops).toHaveLength(1);
    expect(hops[0]).toHaveLength(11);
  });

  it("handles empty input", () => {
    expect(splitAtScreenLows([], 3)).toEqual([]);
  });
});

describe("smoothTrace", () => {
  const line = (frames: number[]): PathPoint[] =>
    frames.map((frame) => ({ x: 0.2 * frame, y: 1 - 0.1 * frame, z: 0.3, frame }));

  it("passes through every input point exactly at its own frame", () => {
    const points = line([0, 1, 2, 3, 4]);
    const trace = smoothTrace(points, 4);
    for (const p of points) {
      const hit = trace.find((s) => s.frame === p.frame)!;
      expect(hit.x).toBeCloseTo(p.x, 9);
      expect(hit.y).toBeCloseTo(p.y, 9);
    }
  });

  it("samples densely with monotonic frames and both endpoints included", () => {
    const trace = smoothTrace(line([10, 11, 12]), 4);
    expect(trace[0].frame).toBe(10);
    expect(trace[trace.length - 1].frame).toBe(12);
    expect(trace).toHaveLength(9);
    for (let i = 1; i < trace.length; i++) {
      expect(trace[i].frame).toBeGreaterThan(trace[i - 1].frame);
    }
  });

  it("handles empty, single point, and unframed input", () => {
    expect(smoothTrace([])).toEqual([]);
    const single = smoothTrace(line([7]));
    expect(single).toHaveLength(1);
    expect(single[0].frame).toBe(7);
    expect(single[0].x).toBeCloseTo(1.4, 9);
    expect(single[0].y).toBeCloseTo(0.3, 9);
    expect(
      smoothTrace([{ x: 1, y: 2, z: 3, frame: null }]),
    ).toEqual([]);
  });
});

describe("fitInput", () => {
  type Timed = PathPoint & { t: number };
  const at30fps = (frames: number[]): Timed[] =>
    frames.map((frame) => ({
      x: 0.1 * frame,
      y: 0,
      z: 1,
      frame,
      t: frame / 30,
    }));

  it("keeps every plausible point", () => {
    const points = at30fps([0, 1, 2, 3, 4]);
    expect(fitInput(points)).toEqual(points);
  });

  it("excludes a point that is impossibly fast to BOTH neighbours", () => {
    const points = at30fps([0, 1, 2, 3, 4]);
    // A detector jump: 3 m sideways and back inside one frame either side,
    // which at 30 fps is 90 m/s, far over the bound.
    const jumped = points.map((p, i) => (i === 2 ? { ...p, y: 3 } : p));
    const kept = fitInput(jumped);
    expect(kept).toHaveLength(4);
    expect(kept.some((p) => p.y === 3)).toBe(false);
  });

  it("keeps a genuinely fast ball, because the bound sits above any real smash", () => {
    // 33 m/s, the fastest recorded smash, is below the 40 m/s bound, so a
    // real ball at the limit of the sport is never excluded.
    const smash: Timed[] = [0, 1, 2, 3].map((frame) => ({
      x: (frame * 33) / 30,
      y: 0,
      z: 1,
      frame,
      t: frame / 30,
    }));
    expect(33).toBeLessThan(MAX_PLAUSIBLE_SPEED_MPS);
    expect(fitInput(smash)).toEqual(smash);
  });

  it("keeps the innocent neighbours of a jump, which each have one plausible step", () => {
    const points = at30fps([0, 1, 2, 3, 4]);
    const jumped = points.map((p, i) => (i === 2 ? { ...p, y: 3 } : p));
    const kept = fitInput(jumped);
    // Only the jumped point goes; the points either side of it stay.
    expect(kept.map((p) => p.frame)).toEqual([0, 1, 3, 4]);
  });

  it("always keeps the endpoints, which have one neighbour each", () => {
    // Wild endpoints make the honest middle point the one with an impossible
    // step on both sides: it goes, and the endpoints stay, because a single
    // neighbour can never establish that an endpoint is the jumped one.
    const points = at30fps([0, 1, 2]);
    const jumpyEnds = [
      { ...points[0], y: 9 },
      points[1],
      { ...points[2], y: -9 },
    ];
    expect(fitInput(jumpyEnds).map((p) => p.frame)).toEqual([0, 2]);
  });

  it("keeps points that carry no time, which cannot imply a speed", () => {
    const untimed: PathPoint[] = [
      { x: 0, y: 0, z: 1, frame: 0 },
      { x: 99, y: 0, z: 1, frame: 1 },
      { x: 0.2, y: 0, z: 1, frame: 2 },
    ];
    expect(fitInput(untimed)).toHaveLength(3);
  });
});
