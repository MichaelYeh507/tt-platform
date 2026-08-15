/**
 * The palette, checked rather than asserted.
 *
 * `globals.css` carries a contrast ratio in a comment beside almost every
 * colour. A comment is a claim about a measurement, and this project's whole
 * argument is that a claim without something behind it does not ship, so this
 * file reads the real stylesheet, parses the real hex values and recomputes
 * every ratio. Editing a colour without editing the number beside it fails
 * here.
 *
 * It also pins the two properties the sequential chart ramp has to keep: that
 * it is monotonic in relative luminance in both themes, and that its extreme
 * step is still separable from the page ground it sits on. The dark ground
 * moved on 2026-08-14 and that second property is the reason it did not move
 * further.
 */

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

// Resolved from the vitest root rather than from `import.meta.url`, which vite
// rewrites to a non-file scheme during transform.
const css = readFileSync(resolve(process.cwd(), "src/app/globals.css"), "utf8");

/**
 * The custom properties declared in one selector block.
 *
 * Deliberately naive: it takes the first block whose selector matches, which is
 * the theme block, and stops at the closing brace. `globals.css` declares the
 * chart ramp in a second `:root` block further down, and reading only the first
 * is what keeps this test about the palette.
 */
function block(selector: string, from = 0): Record<string, string> {
  const start = css.indexOf(`${selector} {`, from);
  if (start < 0) throw new Error(`no ${selector} block in globals.css`);
  const end = css.indexOf("\n}", start);
  const body = css.slice(start, end);
  const out: Record<string, string> = {};
  for (const [, name, value] of body.matchAll(/--([\w-]+):\s*([^;]+);/g)) {
    out[name] = value.trim();
  }
  return out;
}

const light = block(":root");
const dark = block(".dark");
// The ramp lives in the second pair of blocks, after the video overlay comment.
const lightRamp = block(":root", css.indexOf("Chart tokens"));
const darkRamp = block(".dark", css.indexOf("Chart tokens"));

function luminance(hex: string): number {
  const h = hex.replace("#", "");
  const channels = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
  const linear = channels.map((c) =>
    c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4,
  );
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/** Round the way the comments in `globals.css` are written. */
const to2 = (n: number) => Math.round(n * 100) / 100;

/**
 * Text roles and the surfaces each is allowed to appear on.
 *
 * A role that reads at 4.5:1 on the page and 4.2:1 on a raised card is a role
 * that fails wherever it is most used, so every pairing is checked rather than
 * the headline one.
 */
const TEXT_ROLES = ["ink", "ink-muted", "ink-faint", "accent", "caution", "alarm"];

/** The three elevations, in order. Higher is lighter in both themes. */
const ELEVATIONS = ["surface-0", "surface-1", "surface-2"];

/** Every ground text can land on. `fill` is not an elevation, but text sits on it. */
const GROUNDS = [...ELEVATIONS, "fill"];

describe.each([
  ["light", light],
  ["dark", dark],
])("%s palette", (_theme, palette) => {
  it("declares every role the token layer maps", () => {
    for (const role of [...TEXT_ROLES, ...GROUNDS, "line", "line-strong"]) {
      expect(palette[role], role).toMatch(/^#[0-9a-f]{6}$/);
    }
  });

  it.each(TEXT_ROLES)("%s clears 4.5:1 on every ground", (role) => {
    for (const ground of GROUNDS) {
      expect(
        contrast(palette[role], palette[ground]),
        `${role} on ${ground}`,
      ).toBeGreaterThanOrEqual(4.5);
    }
  });

  /**
   * Elevation is monotonic, and it points the same way in both themes.
   *
   * This assertion failed on its first run against a palette where
   * `surface-2` was darker than `surface-1` in the light theme, which is what
   * exposed the real error: a tinted fill had been numbered as though it were
   * an elevation step. The fill moved out to its own role rather than this
   * check being relaxed to admit it.
   */
  it("raises every elevation step above the one below it", () => {
    const steps = ELEVATIONS.map((s) => luminance(palette[s]));
    expect(steps.every((v, i) => i === 0 || v > steps[i - 1])).toBe(true);
  });

  /**
   * The fill goes the direction that recedes on its own ground.
   *
   * Darker than the panel on light, lighter than the panel on dark. It has no
   * position in the elevation order and asserting one would be asserting
   * something false.
   */
  it("tints the fill away from the panel in the receding direction", () => {
    const panel = luminance(palette["surface-1"]);
    const fill = luminance(palette["fill"]);
    const isDark = luminance(palette["surface-0"]) < 0.5;
    expect(isDark ? fill > panel : fill < panel).toBe(true);
  });
});

describe("the contrast ratios written into globals.css", () => {
  /**
   * Every `/* n.nn:1 ... ` comment sitting beside a colour, matched back to the
   * colour it annotates and recomputed against that theme's page ground.
   *
   * The one exception is `--viz-series-1`, whose comments name a different
   * ground on purpose, so those two are checked separately below.
   */
  /**
   * Each annotated line makes two claims: the ratio against the page ground,
   * and in brackets the worst the role reaches on any ground it is used on.
   * Both are recomputed.
   */
  const stated = new Map<string, { onGround: number; worst: number }>();
  for (const [, name, hex, onGround, worst] of css.matchAll(
    /--([\w-]+):\s*(#[0-9a-f]{6});\s*\/\*\s*([\d.]+):1\s*\(\s*([\d.]+) worst\)/g,
  )) {
    // Both themes annotate the same role names, so the key has to carry the hex
    // the comment actually sits beside. Keying on the theme's own value instead
    // let the dark block overwrite the light one, which made this test compare
    // light `ink` against the ratio written for dark `ink`.
    stated.set(`${name}:${hex}`, {
      onGround: Number(onGround),
      worst: Number(worst),
    });
  }

  it("annotates every text role in both themes", () => {
    for (const palette of [light, dark]) {
      for (const role of TEXT_ROLES) {
        expect(stated.has(`${role}:${palette[role]}`), role).toBe(true);
      }
    }
  });

  it.each([
    ["light", light],
    ["dark", dark],
  ])("%s: each stated ratio is the computed one", (_theme, palette) => {
    for (const role of TEXT_ROLES) {
      const claimed = stated.get(`${role}:${palette[role]}`);
      if (claimed === undefined) continue;
      expect(to2(contrast(palette[role], palette["surface-0"])), role).toBe(
        claimed.onGround,
      );
      const worst = Math.min(
        ...GROUNDS.map((g) => contrast(palette[role], palette[g])),
      );
      expect(to2(worst), `${role} worst case`).toBe(claimed.worst);
    }
  });

  /**
   * The series fill is stated against white and against the dark ground rather
   * than against the page token, because a chart draws it on its own plot area.
   *
   * Both numbers here were wrong in the file until 2026-08-14 and were found by
   * this test on its first run: the light fill was written as 3.64:1 and is
   * 4.42:1, the dark as 4.55:1 and is 5.47:1. Both understated, so nothing had
   * rendered less legibly than claimed, and the colours did not move.
   */
  it("states viz-series-1 against the ground it names, not the page", () => {
    expect(to2(contrast(lightRamp["viz-series-1"], "#ffffff"))).toBe(4.42);
    expect(to2(contrast(darkRamp["viz-series-1"], "#09090b"))).toBe(5.47);
    expect(to2(contrast(darkRamp["viz-series-1"], dark["surface-0"]))).toBe(5.47);
  });
});

describe("the sequential chart ramp", () => {
  const steps = (ramp: Record<string, string>) =>
    [1, 2, 3, 4, 5, 6, 7].map((i) => luminance(ramp[`viz-seq-${i}`]));

  it("runs light to dark in the light theme", () => {
    const values = steps(lightRamp);
    expect(values.every((v, i) => i === 0 || v < values[i - 1])).toBe(true);
    expect(to2(values[0] * 1000) / 1000).toBeCloseTo(0.743, 3);
    expect(to2(values[6] * 1000) / 1000).toBeCloseTo(0.038, 3);
  });

  it("runs dark to light in the dark theme", () => {
    const values = steps(darkRamp);
    expect(values.every((v, i) => i === 0 || v > values[i - 1])).toBe(true);
    expect(to2(values[0] * 1000) / 1000).toBeCloseTo(0.038, 3);
    expect(to2(values[6] * 1000) / 1000).toBeCloseTo(0.537, 3);
  });

  /**
   * The reason the dark ground is #08090c and not darker.
   *
   * A near zero cell is drawn in `viz-seq-1`. If that step and the page ground
   * are indistinguishable, a measured zero looks like an unmeasured cell, which
   * is the one confusion `--viz-empty` exists to prevent.
   */
  it("keeps its darkest step separable from the dark ground", () => {
    expect(to2(contrast(darkRamp["viz-seq-1"], dark["surface-0"]))).toBe(1.67);
    expect(to2(contrast(darkRamp["viz-seq-7"], dark["surface-0"]))).toBe(11.14);
  });

  it("never reuses the accent, which is chrome rather than a series", () => {
    for (const theme of [lightRamp, darkRamp]) {
      const ramp = [1, 2, 3, 4, 5, 6, 7].map((i) => theme[`viz-seq-${i}`]);
      expect(ramp).not.toContain(light["accent"]);
      expect(ramp).not.toContain(dark["accent"]);
    }
  });
});

describe("the radius scale", () => {
  it("has exactly three named radii", () => {
    const named = [...css.matchAll(/--radius-([\w-]+):/g)].map((m) => m[1]);
    expect(named.sort()).toEqual(["card", "control", "panel"]);
  });
});
