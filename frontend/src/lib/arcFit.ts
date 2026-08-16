/**
 * Quadratic least-squares fits for the ILLUSTRATIVE arc mode, with no three.js
 * in it.
 *
 * **Everything this module produces is fabricated for display.** A fitted arc
 * is not the reconstruction: it is a quadratic in time drawn through the
 * measured points of one arc segment so the eye gets a ball-shaped curve
 * where the detector's jitter draws a scribble. It ships under an owner
 * amendment recorded in `docs/PROJECT-STATE.md` (2026-08-15) with three
 * conditions, and this module is built so violating them takes effort:
 *
 *   - the mode defaults off and is a toggle, never the only view;
 *   - the fitted curve renders in its own marked style while every measured
 *     point stays on screen, so nothing is removed (the same property the
 *     raw view holds, tested in `trajectory3d.ts`);
 *   - nothing downstream reads a fitted value. This module is imported by the
 *     scene renderer and by its test, and must never be imported by anything
 *     that computes, stores, or transmits.
 *
 * Fits happen per arc segment as `splitIntoArcs` produced them, so a fit
 * never bridges a detected bounce or a frame gap: the honest breaks stay
 * broken and the fabrication is confined to smoothing within one contiguous
 * run of frames.
 */

import type { PathPoint } from "./trajectory3d";

export interface FitSample {
  x: number;
  y: number;
  z: number;
  frame: number;
}

/**
 * A position the fitted curve is forced through at a segment boundary.
 *
 * Used where a segment ends at a detected bounce: the renderer pins both
 * neighbouring segments to one point at table height, so the illustrative
 * arcs land on and leave from the table the way a bounce reads. The pin's
 * x and y come from the measured points either side of the contact; only z
 * is asserted, and what it asserts is "a bounce touches the table", which
 * is the definition of the event the contact detector reported.
 */
export interface Pin {
  x: number;
  y: number;
  z: number;
}

/**
 * Solve the 3x3 normal equations for a least-squares quadratic. Returns null
 * when the system is singular, which is the "all frames identical" family of
 * degeneracies surfacing as arithmetic rather than as a special case.
 */
function solveQuadratic(
  ts: number[],
  vs: number[],
): [number, number, number] | null {
  let s0 = 0, s1 = 0, s2 = 0, s3 = 0, s4 = 0;
  let m0 = 0, m1 = 0, m2 = 0;
  for (let i = 0; i < ts.length; i++) {
    const t = ts[i];
    const t2 = t * t;
    s0 += 1;
    s1 += t;
    s2 += t2;
    s3 += t2 * t;
    s4 += t2 * t2;
    m0 += vs[i];
    m1 += vs[i] * t;
    m2 += vs[i] * t2;
  }
  // Gaussian elimination with partial pivoting on the symmetric system.
  const a = [
    [s0, s1, s2, m0],
    [s1, s2, s3, m1],
    [s2, s3, s4, m2],
  ];
  for (let col = 0; col < 3; col++) {
    let pivot = col;
    for (let row = col + 1; row < 3; row++) {
      if (Math.abs(a[row][col]) > Math.abs(a[pivot][col])) pivot = row;
    }
    if (Math.abs(a[pivot][col]) < 1e-12) return null;
    [a[col], a[pivot]] = [a[pivot], a[col]];
    for (let row = col + 1; row < 3; row++) {
      const f = a[row][col] / a[col][col];
      for (let k = col; k < 4; k++) a[row][k] -= f * a[col][k];
    }
  }
  const c2 = a[2][3] / a[2][2];
  const c1 = (a[1][3] - a[1][2] * c2) / a[1][1];
  const c0 = (a[0][3] - a[0][1] * c1 - a[0][2] * c2) / a[0][0];
  return [c0, c1, c2];
}

/**
 * Least-squares quadratic forced through one point (tp, vp).
 *
 * The model is vp + c1 (t - tp) + c2 (t - tp)^2, so the constraint holds by
 * construction and the two free coefficients minimize the residual over the
 * remaining points. Falls back through a constrained line to a constant, so
 * a pin is always honoured even when the data cannot support curvature.
 */
function solvePinnedOne(
  ts: number[],
  vs: number[],
  tp: number,
  vp: number,
): (t: number) => number {
  let s2 = 0, s3 = 0, s4 = 0, m1 = 0, m2 = 0;
  for (let i = 0; i < ts.length; i++) {
    const d = ts[i] - tp;
    const r = vs[i] - vp;
    s2 += d * d;
    s3 += d * d * d;
    s4 += d * d * d * d;
    m1 += r * d;
    m2 += r * d * d;
  }
  const det = s2 * s4 - s3 * s3;
  if (Math.abs(det) > 1e-12) {
    const c1 = (m1 * s4 - m2 * s3) / det;
    const c2 = (m2 * s2 - m1 * s3) / det;
    return (t) => vp + c1 * (t - tp) + c2 * (t - tp) * (t - tp);
  }
  if (s2 > 1e-12) {
    const c1 = m1 / s2;
    return (t) => vp + c1 * (t - tp);
  }
  return () => vp;
}

/**
 * Least-squares quadratic forced through two points (t0, v0) and (t1, v1).
 *
 * The model is the line through both pins plus c (t - t0)(t - t1), which is
 * zero at both pins whatever c is; c alone is fit to the interior points. No
 * interior points means c = 0 and the fit is the line between the pins.
 */
function solvePinnedTwo(
  ts: number[],
  vs: number[],
  t0: number,
  v0: number,
  t1: number,
  v1: number,
): (t: number) => number {
  const slope = (v1 - v0) / (t1 - t0);
  const line = (t: number) => v0 + slope * (t - t0);
  let num = 0, den = 0;
  for (let i = 0; i < ts.length; i++) {
    const w = (ts[i] - t0) * (ts[i] - t1);
    num += w * (vs[i] - line(ts[i]));
    den += w * w;
  }
  const c = den > 1e-12 ? num / den : 0;
  return (t) => line(t) + c * (t - t0) * (t - t1);
}

/**
 * Fit one arc segment and sample the fit at every integer frame it covers.
 *
 * Returns null when the segment cannot support a quadratic: fewer than three
 * points carrying a frame, or fewer than three distinct frames. The caller
 * renders those segments raw, exactly as the measured view would.
 *
 * `pins` force the fitted curve through a position at the segment's first
 * and/or last frame. The renderer uses them where a segment boundary is a
 * detected bounce, so the two arcs either side of the contact meet at one
 * point on the table instead of ending mid air. A pinned value is honoured
 * exactly; the remaining freedom is least squares over the segment's points.
 *
 * `samplesPerFrame` densifies the polyline the renderer draws. The quadratic
 * is continuous; sampling it only at integer frames makes short arcs read as
 * angular chains. The first and last samples always land exactly on the
 * segment's first and last frame, so the playhead cut and the pins are
 * unaffected by the density.
 *
 * **A fit that leaves its own data is rejected.** A quadratic constrained by
 * little can balloon far outside anything measured, and a fabricated curve
 * sweeping through empty space is worse than the raw scribble it replaced.
 * If any sample strays more than `FIT_SANITY_MARGIN_M` beyond the bounding
 * box of the input points and pins, the whole fit returns null and the
 * caller renders the segment raw.
 *
 * The input is never mutated and every sample's frame lies inside the
 * segment's own frame range, so a fitted arc can be cut at a playhead by the
 * same frame comparison the raw points are cut by.
 */
export const FIT_SANITY_MARGIN_M = 0.75;

/**
 * Standard gravity, for the ballistic height option. There is no drag term,
 * deliberately: adding one would need a drag coefficient, which is a knob,
 * and the whole defensibility of the ballistic height is that it has none.
 */
export const GRAVITY_MPS2 = 9.81;

export function fitArc(
  points: readonly (PathPoint & { t?: number })[],
  pins?: { start?: Pin; end?: Pin },
  samplesPerFrame = 1,
  ballisticZ = false,
): FitSample[] | null {
  const framed = points.filter(
    (p): p is PathPoint & { frame: number; t?: number } => p.frame !== null,
  );
  if (framed.length < 3) return null;
  const distinct = new Set(framed.map((p) => p.frame));
  if (distinct.size < 3) return null;

  // Time is re-origined to the first frame so the normal equations stay well
  // conditioned; frame numbers in the tens of thousands otherwise put s4 near
  // the limits of a double.
  const f0 = framed[0].frame;
  const last = framed[framed.length - 1].frame;
  const t1 = last - f0;
  const ts = framed.map((p) => p.frame - f0);

  const axis = (
    vs: number[],
    startV: number | undefined,
    endV: number | undefined,
  ): ((t: number) => number) | null => {
    if (startV !== undefined && endV !== undefined) {
      return solvePinnedTwo(ts, vs, 0, startV, t1, endV);
    }
    if (startV !== undefined) return solvePinnedOne(ts, vs, 0, startV);
    if (endV !== undefined) return solvePinnedOne(ts, vs, t1, endV);
    const c = solveQuadratic(ts, vs);
    return c ? (t) => c[0] + c[1] * t + c[2] * t * t : null;
  };

  const qx = axis(framed.map((p) => p.x), pins?.start?.x, pins?.end?.x);
  const qy = axis(framed.map((p) => p.y), pins?.start?.y, pins?.end?.y);
  let qz = axis(framed.map((p) => p.z), pins?.start?.z, pins?.end?.z);
  if (!qx || !qy || !qz) return null;

  // The ballistic height. The reconstruction's z is measured to be
  // systematically low (median 0.299 m against a 0.76 m table surface), so
  // in this mode the height carries NO measurement at all: between two
  // pinned contacts it is the gravity parabola determined entirely by the
  // pin heights and the measured flight time, apex g T^2 / 8 above the
  // chord, no free parameter anywhere. With one pin the curvature is fixed
  // at -g/2 and only the launch slope is fit to the data. Needs the points'
  // own timestamps; without them, or without any pin, the least squares z
  // stands.
  let zIsBallistic = false;
  if (ballisticZ) {
    const tStart = framed[0].t;
    const tEnd = framed[framed.length - 1].t;
    if (tStart !== undefined && tEnd !== undefined && tEnd > tStart) {
      const secondsPerFrame = (tEnd - tStart) / t1;
      const g = GRAVITY_MPS2;
      if (pins?.start && pins?.end) {
        const z0 = pins.start.z;
        const z1 = pins.end.z;
        const T = tEnd - tStart;
        qz = (tf) => {
          const s = tf * secondsPerFrame;
          return z0 + ((z1 - z0) / T + (g * T) / 2) * s - (g / 2) * s * s;
        };
        zIsBallistic = true;
      } else if (pins?.start || pins?.end) {
        const pinT = pins?.start ? 0 : t1;
        const zp = (pins?.start ?? pins?.end)!.z;
        let num = 0;
        let den = 0;
        for (let i = 0; i < ts.length; i++) {
          const d = (ts[i] - pinT) * secondsPerFrame;
          const r = framed[i].z - zp + (g / 2) * d * d;
          num += d * r;
          den += d * d;
        }
        const v0 = den > 1e-12 ? num / den : 0;
        qz = (tf) => {
          const d = (tf - pinT) * secondsPerFrame;
          return zp + v0 * d - (g / 2) * d * d;
        };
        zIsBallistic = true;
      }
    }
  }

  const steps = Math.max(1, Math.round(t1 * samplesPerFrame));
  const samples: FitSample[] = [];
  for (let i = 0; i <= steps; i++) {
    const t = (i / steps) * t1;
    samples.push({ x: qx(t), y: qy(t), z: qz(t), frame: f0 + t });
  }

  // The sanity bound: the fabrication must stay near what informed it. The
  // box covers the input points and any pins, expanded by the margin. The z
  // axis is exempt when its curve is ballistic: that curve is bounded by
  // construction (pins plus g T^2 / 8) and is SUPPOSED to leave the broken
  // measured heights behind, which is its whole purpose.
  const anchors: { x: number; y: number; z: number }[] = [...framed];
  if (pins?.start) anchors.push(pins.start);
  if (pins?.end) anchors.push(pins.end);
  const checked: ("x" | "y" | "z")[] = zIsBallistic
    ? ["x", "y"]
    : ["x", "y", "z"];
  for (const axis of checked) {
    const values = anchors.map((p) => p[axis]);
    const lo = Math.min(...values) - FIT_SANITY_MARGIN_M;
    const hi = Math.max(...values) + FIT_SANITY_MARGIN_M;
    for (const s of samples) {
      if (s[axis] < lo || s[axis] > hi) return null;
    }
  }
  return samples;
}

/**
 * One point through a 3x3 homography, image pixels to table metres.
 *
 * The matrix is the pipeline's own calibration (fitted on the coplanar table
 * keypoints; see backend `calibration.py`), so this is a geometric transform
 * of measured data, not an estimate. Returns null on a degenerate w, which a
 * real calibration never produces for an on-image point.
 */
export function applyHomography(
  h: readonly (readonly number[])[],
  xPx: number,
  yPx: number,
): { x: number; y: number } | null {
  const w = h[2][0] * xPx + h[2][1] * yPx + h[2][2];
  if (Math.abs(w) < 1e-9) return null;
  return {
    x: (h[0][0] * xPx + h[0][1] * yPx + h[0][2]) / w,
    y: (h[1][0] * xPx + h[1][1] * yPx + h[1][2]) / w,
  };
}

/**
 * The competitor's outlier rule, adopted verbatim by owner direction
 * (2026-08-15, "last resort"): a point more than this far from BOTH
 * neighbours, in image pixels, is dropped from the trace before projection.
 * Unlike `fitInput` this deletes from the drawn line, which is their move;
 * the unfiltered detections still draw on the video overlay, so the raw data
 * remains one glance away in the product.
 */
export const ISOLATED_JUMP_PX = 80;

export function dropIsolated<T extends { x: number; y: number }>(
  points: readonly T[],
  maxDist: number = ISOLATED_JUMP_PX,
): T[] {
  const d = (a: T, b: T) => Math.hypot(a.x - b.x, a.y - b.y);
  return points.filter((p, i) => {
    if (i === 0 || i === points.length - 1) return true;
    return !(d(points[i - 1], p) > maxDist && d(p, points[i + 1]) > maxDist);
  });
}

/**
 * Split a run at screen-space low points, which is the competitor's own
 * bounce definition: image y grows downward, so a local maximum of `yPx` is
 * the ball at its lowest on screen, i.e. nearest the table. Each returned
 * segment is one visual hop; the display arches each hop with a decorative
 * parabola. A cut index ends one segment and starts the next, so hops chain
 * at the low points. The window suppresses per-frame noise: an index is a
 * cut only if it is the strict-or-equal maximum of its neighbourhood.
 */
export function splitAtScreenLows<T extends { yPx: number }>(
  run: readonly T[],
  window = 5,
): T[][] {
  if (run.length === 0) return [];
  const cuts: number[] = [];
  for (let i = window; i < run.length - window; i++) {
    let isMax = true;
    for (let j = i - window; j <= i + window; j++) {
      if (run[j].yPx > run[i].yPx) {
        isMax = false;
        break;
      }
    }
    if (isMax) {
      cuts.push(i);
      i += window; // a plateau is one low, not several
    }
  }
  const out: T[][] = [];
  let start = 0;
  for (const cut of cuts) {
    out.push(run.slice(start, cut + 1));
    start = cut;
  }
  out.push(run.slice(start));
  return out.filter((segment) => segment.length > 1 || out.length === 1);
}

/**
 * A Catmull-Rom trace THROUGH the cleaned points, for the table-plane view.
 *
 * Unlike `fitArc`, which averages a segment into one quadratic, this passes
 * through every input point and only rounds the corners between them, so it
 * follows the ball as closely as the detector does. It is the competitor's
 * real-data move (spline the track, claim no height) built on our cleaned
 * input instead of their deleted one. Only x and y come out; the caller
 * chooses the display height, because the whole point of this view is that
 * the measured heights are not usable and no height is being claimed.
 */
export function smoothTrace(
  points: readonly PathPoint[],
  samplesPerFrame = 4,
): { frame: number; x: number; y: number }[] {
  const framed = points.filter(
    (p): p is PathPoint & { frame: number } => p.frame !== null,
  );
  if (framed.length === 0) return [];
  if (framed.length === 1) {
    return [{ frame: framed[0].frame, x: framed[0].x, y: framed[0].y }];
  }

  const cr = (p0: number, p1: number, p2: number, p3: number, u: number) =>
    0.5 *
    (2 * p1 +
      (-p0 + p2) * u +
      (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u +
      (-p0 + 3 * p1 - 3 * p2 + p3) * u * u * u);

  const out: { frame: number; x: number; y: number }[] = [];
  for (let i = 0; i < framed.length - 1; i++) {
    const p0 = framed[Math.max(0, i - 1)];
    const p1 = framed[i];
    const p2 = framed[i + 1];
    const p3 = framed[Math.min(framed.length - 1, i + 2)];
    for (let s = 0; s < samplesPerFrame; s++) {
      const u = s / samplesPerFrame;
      out.push({
        frame: p1.frame + (p2.frame - p1.frame) * u,
        x: cr(p0.x, p1.x, p2.x, p3.x, u),
        y: cr(p0.y, p1.y, p2.y, p3.y, u),
      });
    }
  }
  const last = framed[framed.length - 1];
  out.push({ frame: last.frame, x: last.x, y: last.y });
  return out;
}

/**
 * The one idea worth taking from the competitor's filter, applied honestly:
 * exclude a physically impossible point from INFORMING the fit while still
 * drawing it. They delete such points from the display; here the measured
 * dot stays on screen and only the fabricated curve declines to chase it.
 *
 * A point is excluded when the speed implied to BOTH neighbours exceeds
 * `MAX_PLAUSIBLE_SPEED_MPS`, a bound above any recorded smash, so a step
 * over it is impossible on its own terms and no real ball is ever excluded.
 * Both neighbours, not either: a jump's innocent neighbours each carry one
 * impossible step (into or out of the jump) and one plausible one, and they
 * must stay; the jumped point itself is impossible in both directions.
 * Endpoints have one neighbour and are always kept. Points without `t`
 * cannot imply a speed and are kept.
 */
export const MAX_PLAUSIBLE_SPEED_MPS = 40; // above any recorded smash (~32-35 m/s)

export function fitInput<T extends PathPoint & { t?: number }>(
  points: readonly T[],
): T[] {
  const speed = (a: T, b: T): number | null => {
    if (a.t === undefined || b.t === undefined) return null;
    const dt = Math.abs(b.t - a.t);
    if (dt <= 0) return null;
    return (
      Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z) / dt
    );
  };
  return points.filter((p, i) => {
    if (i === 0 || i === points.length - 1) return true;
    const toPrev = speed(points[i - 1], p);
    const toNext = speed(p, points[i + 1]);
    if (toPrev === null || toNext === null) return true;
    return !(
      toPrev > MAX_PLAUSIBLE_SPEED_MPS && toNext > MAX_PLAUSIBLE_SPEED_MPS
    );
  });
}
