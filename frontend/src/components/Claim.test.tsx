/**
 * The render level guard.
 *
 * `claim.test.ts` proves the formatter is right. This proves the component
 * actually calls it, which is the defect class the handoff lists as the one a
 * green suite is structurally unable to see: nothing executes the thing.
 */

import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { ClaimCard } from "./Claim";
import type {
  GatedClaim,
  MeasuredClaim,
  NoIntervalClaim,
} from "@/lib/claim";

afterEach(cleanup);

const base = {
  kind: "measured",
  stratum: null,
  eligible_n: null,
  frame_set_id: "e3a56baa-0000-0000-0000-0000000009b33",
  label_set_id: null,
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
  config: {},
};

const offset: MeasuredClaim = {
  ...base,
  metric: "rally_boundary_median_offset_frames",
  numerator: null,
  denominator: 93,
  point_est: 12.0,
  ci_low: 8,
  ci_high: 15,
  ci_method: "order_statistic",
  unit: "frames",
  config: { censored_at_tolerance: true },
};

const gated: GatedClaim = {
  kind: "gated",
  metric: "stroke_side_accuracy",
  stratum: null,
  have: 0,
  need: 200,
  rationale: "Two-class with real ambiguity at the boundary",
};

describe("a measured card", () => {
  it("always shows the denominator beside the estimate", () => {
    const { container } = render(<ClaimCard claim={recall} />);
    expect(container.textContent).toContain("46.5%");
    expect(container.textContent).toContain("93 / 200");
  });

  it("names the interval method rather than assuming Wilson", () => {
    const { container } = render(<ClaimCard claim={offset} />);
    expect(container.textContent).toContain("95% order statistic");
    expect(container.textContent).not.toContain("Wilson");
  });

  it("renders a frames median in frames, through the component", () => {
    const { container } = render(<ClaimCard claim={offset} />);
    expect(container.textContent).toContain("+12.0 frames");
    expect(container.textContent).toContain("+8 to +15 frames");
    expect(container.textContent).not.toContain("1200");
  });

  it("surfaces the censoring caveat the row carries", () => {
    const { container } = render(<ClaimCard claim={offset} />);
    expect(container.textContent).toContain("censored at the match tolerance");
  });
});

describe("a card with no interval", () => {
  const none: NoIntervalClaim = {
    kind: "no_interval",
    metric: "rally_boundary_median_offset_frames",
    stratum: "source=03,kind=start",
    n: 1,
    unit: "frames",
    ci_method: "order_statistic",
    rationale: "no order statistic interval exists at n = 1",
  };

  it("shows n where the estimate would be", () => {
    const { container } = render(<ClaimCard claim={none} />);
    expect(container.textContent).toContain("n = 1");
  });

  it("publishes no point estimate, which is the whole point", () => {
    const { container } = render(<ClaimCard claim={none} />);
    // -18.0 is the real value of this row in the production table. A median of
    // one observation with nothing around it must not reach a card.
    expect(container.textContent).not.toContain("-18");
    expect(container.textContent).not.toContain("%");
  });

  it("says why no interval exists", () => {
    const { container } = render(<ClaimCard claim={none} />);
    expect(container.textContent).toContain(
      "no order statistic interval exists at n = 1",
    );
  });
});

describe("a gated card", () => {
  it("renders as gated rather than being left out", () => {
    const { container } = render(<ClaimCard claim={gated} />);
    expect(container.textContent).toContain("Gated");
    expect(container.textContent).toContain("of 200 labels");
  });

  it("emits no percentage anywhere, because it has no rate to emit", () => {
    const { container } = render(<ClaimCard claim={gated} />);
    expect(container.textContent).not.toContain("%");
  });

  it("carries the seeded rationale for the threshold", () => {
    const { container } = render(<ClaimCard claim={gated} />);
    expect(container.textContent).toContain(
      "Two-class with real ambiguity at the boundary",
    );
  });
});
