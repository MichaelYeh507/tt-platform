/**
 * `Stat` is the one primitive with a rule inside it rather than only styling.
 *
 * The rule is hard rule 1 pushed down to the component layer: a rate with no
 * denominator beside it does not render. `ClaimCard` already makes that
 * impossible for measured claims, because `lib/claim.ts` is a union with nowhere
 * to put a bare number. `Stat` is the other door into the same building, since
 * it takes a free `value`, and this is the lock on it.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { RateWithoutDenominator, Stat, assertNotABareRate } from "./stat";

afterEach(cleanup);

describe("assertNotABareRate", () => {
  it("refuses a percentage with no denominator", () => {
    expect(() => assertNotABareRate("Recall", "46.5%", undefined)).toThrow(
      RateWithoutDenominator,
    );
  });

  it("allows a percentage that names what it was computed over", () => {
    expect(() =>
      assertNotABareRate("Rally coverage", "11.5%", "9,108 of 78,953 frames"),
    ).not.toThrow();
  });

  it("allows a count, which is not a rate", () => {
    expect(() => assertNotABareRate("Rallies", "242", undefined)).not.toThrow();
  });

  /**
   * The median offset is +12.0 **frames**. A signed value in a unit that is not
   * a proportion has to pass, or the guard would push a legitimate number
   * toward being formatted as a percentage to get through, which is the exact
   * failure `lib/claim.ts` exists to prevent.
   */
  it("allows a signed value in frames", () => {
    expect(() =>
      assertNotABareRate("Median offset", "+12.0 frames", undefined),
    ).not.toThrow();
  });

  it("names the label and the value so the message locates the call site", () => {
    expect(() => assertNotABareRate("Precision", "19.5%", undefined)).toThrow(
      /Precision[\s\S]*19\.5%/,
    );
  });
});

describe("<Stat>", () => {
  it("renders a count with its label", () => {
    render(<Stat label="Rallies" value={242} />);
    expect(screen.getByText("Rallies")).toBeTruthy();
    expect(screen.getByText("242")).toBeTruthy();
  });

  it("formats a number with thousands separators", () => {
    render(<Stat label="Detections" value={80936} />);
    expect(screen.getByText("80,936")).toBeTruthy();
  });

  it("shows the denominator beside the value when given one", () => {
    render(<Stat label="Matched" value="93" of="of 200 boundaries" />);
    expect(screen.getByText("of 200 boundaries")).toBeTruthy();
  });

  it("throws rather than rendering a bare rate", () => {
    expect(() => render(<Stat label="Recall" value="46.5%" />)).toThrow(
      RateWithoutDenominator,
    );
  });
});
