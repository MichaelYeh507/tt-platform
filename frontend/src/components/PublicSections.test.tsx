/**
 * The published site's body carries no measured numbers, and this is the lock
 * on that.
 *
 * Why it needs a lock. Everywhere else in this app a number is safe because it
 * cannot exist without a denominator: `lib/claim.ts` is a union with nowhere to
 * put a bare rate, and `Stat` throws on one. Neither guard reaches this file,
 * because these are hand written marketing strings, and a string is exactly the
 * shape hard rule 9 warns about. The deployed build also has no API, so a figure
 * here would be frozen prose that no `eval_runs` row backs and nothing
 * invalidates when a metric is re-measured.
 *
 * The specific failure this catches is somebody pasting a real measurement into
 * marketing copy, which reads as diligent and is the opposite: on a page that
 * cannot carry PHASE4-RESULTS' caveats, quoting recall makes the product look
 * broken, and quoting only ball detection instead is the cherry-pick this
 * project exists to refuse.
 */

import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { CtaBand, Features, HowItWorks, SiteFooter } from "./PublicSections";
import { CREDITS, MODELS, REPO_URL } from "@/lib/site";

afterEach(cleanup);

/** Every string the published body puts on screen, concatenated. */
function publicBodyText(): string {
  const { container } = render(
    <>
      <HowItWorks />
      <Features />
      <CtaBand />
      <SiteFooter />
    </>,
  );
  return container.textContent ?? "";
}

/**
 * The figures that actually exist in this project. Any of them appearing in
 * marketing copy is the regression, whether written as a proportion or as a
 * percentage.
 */
const MEASURED = [
  "0.879",
  "87.9",
  "1305",
  "1,305",
  "1485",
  "1,485",
  "0.465",
  "46.5",
  "0.195",
  "19.5",
  "78,953",
  "78,948",
  "5.89",
  "133,992",
];

describe("the published site's body", () => {
  it("quotes no measured figure", () => {
    const text = publicBodyText();
    for (const figure of MEASURED) {
      expect(text, `"${figure}" must not appear in marketing copy`).not.toContain(
        figure,
      );
    }
  });

  it("shows no percentage at all", () => {
    expect(publicBodyText()).not.toContain("%");
  });

  /**
   * A denominator is the right way to publish a rate and the wrong thing to
   * find here: its presence would mean a rate came with it. The evidence
   * surface is where that shape belongs.
   */
  it("shows no denominator shape", () => {
    expect(publicBodyText()).not.toMatch(/\d[\d,]*\s*(?:\/|of)\s*\d[\d,]*/);
  });

  /**
   * Stage ordinals are the one numeral allowed, and they are not measurements.
   * Asserted rather than merely tolerated so the two rules above cannot be
   * "fixed" later by deleting the numbering.
   */
  it("numbers the pipeline stages", () => {
    const text = publicBodyText();
    for (const ordinal of ["01", "02", "03", "04", "05"]) {
      expect(text).toContain(ordinal);
    }
  });

  it("names every stage of the real pipeline", () => {
    const text = publicBodyText();
    for (const stage of [
      "Fetch",
      "Detect",
      "Segment",
      "Reconstruct",
      "Measure",
    ]) {
      expect(text).toContain(stage);
    }
  });

  /**
   * CLAUDE.md requires the borrowed work acknowledged, and requires that
   * nothing imply the detector was trained here. On a marketing page the
   * temptation runs the other way, so both halves are asserted.
   */
  it("acknowledges the borrowed work and disclaims training it", () => {
    const text = publicBodyText();
    for (const credit of CREDITS) {
      expect(text).toContain(credit.what);
    }
    expect(text).toContain("downloaded, not trained here");
  });

  it("names the shipped models", () => {
    const text = publicBodyText();
    for (const model of MODELS) {
      expect(text).toContain(model);
    }
  });

  it("points its call to action at the repository", () => {
    const { container } = render(<CtaBand />);
    const hrefs = Array.from(container.querySelectorAll("a")).map((a) =>
      a.getAttribute("href"),
    );
    expect(hrefs).toContain(REPO_URL);
  });

  /**
   * The deployed build has no API and no Supabase environment, so a link into
   * the dashboard would be a dead end. The nav drops those routes; the body
   * must not reintroduce them.
   */
  it("links nowhere into the dashboard", () => {
    const { container } = render(
      <>
        <HowItWorks />
        <Features />
        <CtaBand />
        <SiteFooter />
      </>,
    );
    const hrefs = Array.from(container.querySelectorAll("a")).map(
      (a) => a.getAttribute("href") ?? "",
    );
    expect(hrefs.filter((href) => href.includes("/dashboard"))).toHaveLength(0);
  });
});
