/**
 * The formatter, against the three rows Phase 4 actually wrote.
 *
 * Values come from docs/PHASE4-RESULTS.md and are not invented for the test:
 * recall 0.465 on 93/200, precision 0.195 on 93/476, median offset +12.0 frames
 * on n = 93. If a figure here ever disagrees with that document, the document
 * is right and this file is wrong.
 */

import { describe, expect, it } from "vitest";
import {
  UnknownClaimUnit,
  denominatorIsModelChosen,
  formatClaimN,
  formatInterval,
  formatPointEstimate,
  gateFraction,
  intervalLabel,
  isCensored,
  type GatedClaim,
  type MeasuredClaim,
} from "./claim";

const base = {
  kind: "measured",
  stratum: null,
  eligible_n: null,
  frame_set_id: "e3a56baa-0000-0000-0000-0000000009b33",
  label_set_id: "11111111-1111-1111-1111-111111111111",
  run_at: "2026-08-14T00:00:00Z",
} as const;

const recall: MeasuredClaim = {
  ...base,
  metric: "rally_boundary_recall",
  numerator: 93,
  denominator: 200,
  point_est: 0.465,
  ci_low: 0.397,
  ci_high: 0.534,
  ci_method: "wilson",
  unit: "proportion",
  config: { unit: "proportion" },
};

const precision: MeasuredClaim = {
  ...base,
  metric: "rally_boundary_precision",
  numerator: 93,
  denominator: 476,
  point_est: 0.195,
  ci_low: 0.162,
  ci_high: 0.233,
  ci_method: "wilson",
  unit: "proportion",
  config: {
    unit: "proportion",
    denominator_is_model_chosen: true,
    eligible_set: "the frames named by frame_set_id",
  },
};

const offset: MeasuredClaim = {
  ...base,
  metric: "rally_boundary_median_offset_frames",
  // Null on purpose. phase4.py declines to write one so nobody divides it.
  numerator: null,
  denominator: 93,
  point_est: 12.0,
  ci_low: 8,
  ci_high: 15,
  ci_method: "order_statistic",
  unit: "frames",
  config: { unit: "frames", censored_at_tolerance: true },
};

describe("the failure this module exists to prevent", () => {
  it("does not render a median in frames as a percentage", () => {
    const rendered = formatPointEstimate(offset);
    expect(rendered).toBe("+12.0 frames");
    expect(rendered).not.toContain("%");
    expect(rendered).not.toContain("1200");
  });

  it("does not render a frames interval as a percentage", () => {
    const rendered = formatInterval(offset);
    expect(rendered).toBe("+8 to +15 frames");
    expect(rendered).not.toContain("%");
  });

  it("refuses an unknown unit rather than falling back to percent", () => {
    const rogue = { ...offset, unit: "seconds" } as unknown as MeasuredClaim;
    expect(() => formatPointEstimate(rogue)).toThrow(UnknownClaimUnit);
    expect(() => formatInterval(rogue)).toThrow(UnknownClaimUnit);
  });
});

describe("proportions", () => {
  it("formats recall as a percentage", () => {
    expect(formatPointEstimate(recall)).toBe("46.5%");
    expect(formatInterval(recall)).toBe("39.7% to 53.4%");
  });

  it("formats precision as a percentage", () => {
    expect(formatPointEstimate(precision)).toBe("19.5%");
    expect(formatInterval(precision)).toBe("16.2% to 23.3%");
  });
});

describe("denominators", () => {
  it("shows both parts of a proportion", () => {
    expect(formatClaimN(recall)).toBe("93 / 200");
    expect(formatClaimN(precision)).toBe("93 / 476");
  });

  it("shows n alone for a median, because there is no numerator", () => {
    expect(formatClaimN(offset)).toBe("n = 93");
  });

  it("never omits the denominator for any variant", () => {
    for (const claim of [recall, precision, offset]) {
      expect(formatClaimN(claim)).toContain(String(claim.denominator));
    }
  });
});

describe("interval naming reads ci_method rather than assuming Wilson", () => {
  it("names a Wilson interval", () => {
    expect(intervalLabel(recall)).toBe("95% Wilson");
  });

  it("names an order statistic interval", () => {
    expect(intervalLabel(offset)).toBe("95% order statistic");
  });
});

describe("caveats the rows carry in config", () => {
  it("flags precision's model chosen denominator", () => {
    expect(denominatorIsModelChosen(precision)).toBe(true);
    expect(denominatorIsModelChosen(recall)).toBe(false);
  });

  it("flags the offset as censored at the tolerance", () => {
    expect(isCensored(offset)).toBe(true);
    expect(isCensored(recall)).toBe(false);
  });
});

describe("gated claims", () => {
  const ungated: GatedClaim = {
    kind: "gated",
    metric: "stroke_side_accuracy",
    stratum: null,
    have: 0,
    need: 200,
    rationale: "Two-class with real ambiguity at the boundary",
  };

  it("reports progress toward the threshold without producing a rate", () => {
    expect(gateFraction(ungated)).toBe(0);
    expect(gateFraction({ ...ungated, have: 100 })).toBe(0.5);
  });

  it("clamps rather than exceeding one when a gate is over subscribed", () => {
    expect(gateFraction({ ...ungated, have: 400 })).toBe(1);
  });
});
