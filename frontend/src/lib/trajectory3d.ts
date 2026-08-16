/**
 * The 3D path's segmentation arithmetic, with no three.js in it.
 *
 * The problem it solves: the scene drew each trajectory as one continuous
 * polyline, so a single detector jump became a dramatic stroke across the
 * scene, and the line happily drew *through* bounces, as if the ball ignored
 * the table. Both are artifacts of connecting, not of the data.
 *
 * The rule, and the honesty constraint it lives under: **breaking is allowed,
 * removing is not.** These functions decide which points get connected by a
 * stroke; every point stays in the output, and a point that ends up alone in
 * its run is the renderer's job to draw as a point rather than to drop. This
 * is the display-layer half of what a certain competitor does silently with
 * deletion and splines; here the same points always reach the screen.
 *
 * A line breaks between two adjacent points when, and only when:
 *
 *   - either point has no frame index, because adjacency in time cannot be
 *     established without one and a stroke asserts adjacency;
 *   - their frames are more than one apart, which is a real gap in the
 *     reconstruction and must render as a gap, never be bridged; or
 *   - a detected bounce lies between them (a bounce at frame f breaks after
 *     the point at f), because a contact is where an arc ends by definition.
 *
 * No thresholds anywhere: frame delta > 1 is the definition of a gap, and the
 * bounces come from the contact detector, not from a knob here.
 */

export interface PathPoint {
  x: number;
  y: number;
  z: number;
  frame: number | null;
}

/** True when the stroke from `a` to `b` must not be drawn. */
export function breaksBetween(
  a: PathPoint,
  b: PathPoint,
  bounceFrames: readonly number[],
): boolean {
  if (a.frame === null || b.frame === null) return true;
  if (b.frame - a.frame > 1) return true;
  // A bounce at frame f ends the arc at the point carrying f, so the break
  // sits after a when a.frame <= f < b.frame.
  return bounceFrames.some((f) => a.frame! <= f && f < b.frame!);
}

/**
 * Points into runs of connectable strokes. Every input point appears in
 * exactly one run; runs of length one are stray points the renderer must
 * still draw.
 */
export function splitIntoArcs<T extends PathPoint>(
  points: readonly T[],
  bounceFrames: readonly number[],
): T[][] {
  const arcs: T[][] = [];
  let run: T[] = [];
  for (const point of points) {
    if (run.length > 0 && breaksBetween(run[run.length - 1], point, bounceFrames)) {
      arcs.push(run);
      run = [];
    }
    run.push(point);
  }
  if (run.length > 0) arcs.push(run);
  return arcs;
}

/**
 * One arc into colour runs at crossings of z = 0.
 *
 * The junction point is duplicated into both runs so the two colours meet at
 * the crossing instead of leaving a gap; that is a rendering seam, not a new
 * point. Every point appears in at least one run, singletons included.
 */
export function splitByFloor<T extends PathPoint>(
  points: readonly T[],
): { run: T[]; below: boolean }[] {
  const runs: { run: T[]; below: boolean }[] = [];
  let run: T[] = [];
  let runBelow: boolean | null = null;

  for (const point of points) {
    const isBelow = point.z < 0;
    if (runBelow === null) runBelow = isBelow;
    if (isBelow !== runBelow) {
      runs.push({ run, below: runBelow });
      run = [run[run.length - 1]];
      runBelow = isBelow;
    }
    run.push(point);
  }
  if (run.length > 0 && runBelow !== null) runs.push({ run, below: runBelow });
  return runs;
}
