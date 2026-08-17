/**
 * The hero's assembly table, asserted rather than eyeballed.
 *
 * This exists because one mistake was made three times. Each destination was
 * chosen by what the CAMERA happened to offer rather than by what the TABLE
 * needs, so the table inherited the camera's asymmetries: the three lens rings
 * became a lens-sized wheel standing on the net, the two strap lugs put collars
 * on two legs of four, and the single advance lever became a single bar under a
 * table that needs a frame. The owner caught all three by eye, which is exactly
 * the wrong place for a mirror-symmetry check to live.
 *
 * A table tennis table is symmetric about both axes: about its centre line
 * because that is what the net divides, and about its long axis because both
 * players get the same table. So every part of the assembled state must either
 * sit ON an axis or have a partner mirrored across it. That is checkable, and
 * checked here.
 *
 * These tests say nothing about whether the hero LOOKS right. They say the
 * geometry is not lopsided, which is the only part of "looks right" that can be
 * mechanised.
 */

import { describe, expect, it } from "vitest";

import { MAX_DELAY, PARTS, SPREAD, T, TRAVEL, type Part } from "./HeroThree";

/** Where a part ends up, once assembled. */
function seat(part: Part): [number, number, number] {
  return part.tab.p;
}

const EPS = 1e-6;

/** Parts whose seat is off an axis, and therefore need a mirrored partner. */
function offAxis(axis: 0 | 2): Part[] {
  return PARTS.filter((part) => Math.abs(seat(part)[axis]) > EPS);
}

function hasMirror(part: Part, axis: 0 | 2): boolean {
  const [x, y, z] = seat(part);
  const target: [number, number, number] =
    axis === 0 ? [-x, y, z] : [x, y, -z];
  return PARTS.some(
    (other) =>
      other !== part &&
      Math.abs(seat(other)[0] - target[0]) < EPS &&
      Math.abs(seat(other)[1] - target[1]) < EPS &&
      Math.abs(seat(other)[2] - target[2]) < EPS,
  );
}

describe("the hero's assembled table", () => {
  it("is mirror-symmetric about the centre line (the net axis)", () => {
    const lonely = offAxis(0)
      .filter((part) => !hasMirror(part, 0))
      .map((part) => `${part.name} at x=${seat(part)[0]}`);
    expect(lonely, "every off-centre part needs a partner across x=0").toEqual(
      [],
    );
  });

  it("is mirror-symmetric about the long axis", () => {
    const lonely = offAxis(2)
      .filter((part) => !hasMirror(part, 2))
      .map((part) => `${part.name} at z=${seat(part)[2]}`);
    expect(lonely, "every off-axis part needs a partner across z=0").toEqual([]);
  });

  it("stands on exactly four legs, one at each corner", () => {
    const legs = PARTS.filter(
      (part) => Math.abs(seat(part)[1] - T.legY) < EPS,
    );
    expect(legs).toHaveLength(4);
    const corners = new Set(legs.map((l) => `${seat(l)[0]},${seat(l)[2]}`));
    expect(corners.size, "no two legs may share a corner").toBe(4);
    for (const leg of legs) {
      expect(Math.abs(seat(leg)[0])).toBeCloseTo(T.len / 2 - 0.5);
      expect(Math.abs(seat(leg)[2])).toBeCloseTo(T.depth / 2 - 0.42);
    }
  });

  it("gives every leg a collar", () => {
    const legSeats = PARTS.filter(
      (part) => Math.abs(seat(part)[1] - T.legY) < EPS,
    ).map((l) => `${seat(l)[0]},${seat(l)[2]}`);
    const collars = PARTS.filter((part) => part.name.startsWith("collar"));
    expect(collars).toHaveLength(4);
    for (const collar of collars) {
      expect(legSeats).toContain(`${seat(collar)[0]},${seat(collar)[2]}`);
    }
  });

  it("splits the top into two halves that meet at the net", () => {
    const halves = PARTS.filter(
      (part) =>
        Math.abs(seat(part)[1]) < EPS && Math.abs(seat(part)[2]) < EPS,
    );
    expect(halves).toHaveLength(2);
    const xs = halves.map((h) => seat(h)[0]).sort((a, b) => a - b);
    expect(xs[0]).toBeCloseTo(-T.len / 4);
    expect(xs[1]).toBeCloseTo(T.len / 4);
  });

  /**
   * Every part must finish travelling by progress 1. A part still in flight at
   * the end is not a visual nit: the rally only begins once progress passes
   * 0.98, so it would sit frozen mid-air for the life of the page.
   */
  it("delays every part inside the assembly's headroom", () => {
    for (const part of PARTS) {
      expect(part.delay, `${part.name} delay`).toBeGreaterThanOrEqual(0);
      expect(part.delay, `${part.name} delay`).toBeLessThanOrEqual(MAX_DELAY);
    }
  });

  /**
   * The choreography budget. Starts are spread across SPREAD and each part takes
   * TRAVEL, so the two must sum to no more than the timeline or the last part
   * gets cut off. This is the constraint that replaced the stepped ease: the
   * mechanical read now comes from staggered fast snaps rather than from
   * quantising the clock, which at 18 steps over 3000 ms was 6 fps and read as
   * lag.
   */
  it("finishes the last part exactly as the assembly completes", () => {
    expect(SPREAD + TRAVEL).toBeLessThanOrEqual(1 + 1e-9);
    const latest = Math.max(...PARTS.map((p) => p.delay));
    const lastStart = (latest / MAX_DELAY) * SPREAD;
    expect(lastStart + TRAVEL).toBeLessThanOrEqual(1 + 1e-9);
    // And something must actually start at zero, or the stage sits empty.
    expect(Math.min(...PARTS.map((p) => p.delay))).toBe(0);
  });

  it("names every part uniquely, since names are React keys", () => {
    const names = PARTS.map((part) => part.name);
    expect(new Set(names).size).toBe(names.length);
  });
});
