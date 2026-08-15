import { describe as group, expect, it } from "vitest";
import {
  BALL_DEAD_S,
  RULES_CORRECT_PADDING_S,
  TOSS_FLIGHT_S,
  describe,
  formatDuration,
  rallyDuration,
} from "./rally";

group("the two measured constants", () => {
  it("are the values recorded before Phase 4 ran", () => {
    // PROJECT-STATE: a legal toss must rise 16 cm, so the ball is airborne at
    // least 0.36 s. The end protocol sits about 0.3 s before the ball is dead.
    expect(TOSS_FLIGHT_S).toBe(0.36);
    expect(BALL_DEAD_S).toBe(0.3);
    expect(RULES_CORRECT_PADDING_S).toBeCloseTo(0.66, 10);
  });
});

group("rallyDuration", () => {
  it("returns the segmented span unchanged by default", () => {
    expect(rallyDuration(4.0, "segmented")).toBe(4.0);
  });

  it("adds both constants for the rules correct basis", () => {
    expect(rallyDuration(4.0, "rules_correct")).toBeCloseTo(4.66, 10);
  });

  it("keeps an unknown duration unknown rather than inventing one", () => {
    // fps is nullable on videos, so duration can be genuinely unknown. Padding
    // a null into 0.66 s would manufacture a rally out of a missing field.
    expect(rallyDuration(null, "segmented")).toBeNull();
    expect(rallyDuration(null, "rules_correct")).toBeNull();
  });
});

group("labelling", () => {
  it("says which question the figure answers", () => {
    expect(describe("segmented")).toContain("racket strike to last contact");
    expect(describe("rules_correct")).toContain("0.66");
  });

  it("formats an unknown duration as unknown, not as zero", () => {
    expect(formatDuration(null)).toBe("unknown");
    expect(formatDuration(4.0)).toBe("4.00 s");
  });
});
