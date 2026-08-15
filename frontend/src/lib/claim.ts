/**
 * A displayable number, and the only shape the UI has for one.
 *
 * Hard rule 1 says any rate the API returns either comes from an `eval_runs`
 * row carrying a denominator and an interval, or comes back as
 * `{gated: true, have, need}` against `claim_gates`, and that there is no third
 * option. This type is that rule expressed so the compiler can check it: the
 * union has exactly two members and there is nowhere to put a bare number. A
 * card that wants to render something it has not measured cannot be given the
 * props to do it.
 *
 * The same reasoning as `api.ts`, where the labeling types have nowhere to put
 * a model prediction because hard rule 6 forbids showing one.
 *
 * Field names mirror `eval_runs` in `backend/migrations/0001_init.sql` rather
 * than being renamed for the frontend, so that a number on screen can be traced
 * to a row without a translation step.
 */

/**
 * How the interval was computed. Not cosmetic: a Wilson score interval on a
 * proportion and an order statistic interval on a median are different objects
 * that happen to both be a pair of bounds.
 *
 * `backend/src/eval/median.py` sets `order_statistic`; `wilson.py` sets
 * `wilson`.
 */
export type CiMethod = "wilson" | "order_statistic";

/**
 * What `point_est` counts in. Written into `config.unit` by
 * `backend/src/eval/phase4.py`.
 *
 * This is the field that decides formatting, and getting it wrong is the
 * specific failure this module exists to prevent: `rally_boundary_median_offset_frames`
 * has a `point_est` of 12.0 and renders as "1200%" under any code that assumes
 * every eval_runs row is a proportion.
 */
export type ClaimUnit = "proportion" | "frames";

/** A number that was measured, with what it was divided by and over what. */
export interface MeasuredClaim {
  kind: "measured";
  metric: string;
  /** Null is pooled. Any other value names a source or a boundary kind. */
  stratum: string | null;
  /**
   * Null for a median, and deliberately so: `phase4.py` declines to write one
   * because "a median is not a count of successes, and writing one here would
   * invite the reader to divide". Nothing in this module divides it either.
   */
  numerator: number | null;
  /** Never null. No denominator, no row, no claim. */
  denominator: number;
  /**
   * The fixed set size before any model side filter. When this differs from
   * `denominator` the rate is not comparable across model variants, so the UI
   * has to be able to say so.
   */
  eligible_n: number | null;
  point_est: number;
  ci_low: number;
  ci_high: number;
  ci_method: CiMethod;
  unit: ClaimUnit;
  /** The frozen, digested set of frames this was computed over. */
  frame_set_id: string;
  label_set_id: string | null;
  run_at: string;
  config: Record<string, unknown>;
}

/**
 * A number that has not been measured yet, and the count standing between it
 * and being measurable.
 *
 * This is a first class state, not an error and not an empty state. Three of
 * the five seeded gates have no labels behind them at all, so these surfaces are
 * gated by construction and have to render as gated rather than be left out.
 */
export interface GatedClaim {
  kind: "gated";
  metric: string;
  /**
   * Which stratum fell short, or null for the pooled claim.
   *
   * Present on both variants so a table can name the row without narrowing
   * first, and because a gated stratum is the common case: every per source and
   * per kind row sits below the gate of 100, and each one has to say which
   * stratum it is rather than appearing as an unlabelled gap.
   */
  stratum: string | null;
  have: number;
  need: number;
  /** Why the threshold is where it is, seeded with it in `claim_gates`. */
  rationale: string;
}

/**
 * A row too small for an interval to exist, carrying n and no estimate.
 *
 * `median.py` returns null bounds below n = 6 rather than filling them with the
 * min and the max, because "an interval that always exists is one that stops
 * meaning anything at the sizes where it matters most". A point estimate with
 * nothing around it is the same trap one step later, so there is no field here
 * to put one in.
 *
 * The floor is binomial arithmetic and not a seeded threshold: no rank bounds a
 * median at 95 percent below n = 6, which was true before Phase 4 ran. Four rows
 * in the real table are this, two of them a median of a single observation.
 */
export interface NoIntervalClaim {
  kind: "no_interval";
  metric: string;
  stratum: string | null;
  n: number;
  unit: string;
  ci_method: string;
  /** Why no interval exists, phrased for a reader rather than a log. */
  rationale: string;
}

/**
 * Three variants, and the third does not loosen hard rule 1.
 *
 * The rule is that no rate reaches a surface without a denominator and an
 * interval, or else reaches it in the gated shape. `NoIntervalClaim` carries no
 * rate at all. It removes a way to publish a number rather than adding one.
 */
export type Claim = MeasuredClaim | GatedClaim | NoIntervalClaim;

/**
 * Thrown when a row arrives in a unit this module has no formatting rule for.
 *
 * Failing loudly is the point. The tempting alternative, falling back to
 * percent, is exactly how a median in frames becomes a four figure percentage,
 * and it fails silently and plausibly rather than visibly.
 */
export class UnknownClaimUnit extends Error {
  constructor(readonly unit: string) {
    super(`no formatting rule for unit ${JSON.stringify(unit)}`);
    this.name = "UnknownClaimUnit";
  }
}

const percent = (value: number, digits = 1) =>
  `${(value * 100).toFixed(digits)}%`;

/** Offsets are signed, produced minus labeled, so the sign carries meaning. */
const signedFrames = (value: number, digits = 1) =>
  `${value > 0 ? "+" : ""}${value.toFixed(digits)}`;

/**
 * The point estimate alone, formatted in its own unit.
 *
 * Never renders an interval, and never renders a denominator. Callers that show
 * this must show `formatClaimN` beside it; `<Claim>` does that for you and is
 * the reason to prefer the component over these functions.
 */
export function formatPointEstimate(claim: MeasuredClaim): string {
  switch (claim.unit) {
    case "proportion":
      return percent(claim.point_est);
    case "frames":
      return `${signedFrames(claim.point_est)} frames`;
    default:
      throw new UnknownClaimUnit(claim.unit);
  }
}

/** The interval, in the same unit, with no percent sign smuggled in. */
export function formatInterval(claim: MeasuredClaim): string {
  switch (claim.unit) {
    case "proportion":
      return `${percent(claim.ci_low)} to ${percent(claim.ci_high)}`;
    case "frames":
      return `${signedFrames(claim.ci_low, 0)} to ${signedFrames(claim.ci_high, 0)} frames`;
    default:
      throw new UnknownClaimUnit(claim.unit);
  }
}

/**
 * What the number was computed over, in the form a reader can check.
 *
 * A proportion shows both parts because the pair is the claim; a median shows
 * only n because there is no numerator to show. NEXT-SESSION is explicit that
 * the median "describes the 93 that matched rather than the 107 that did not",
 * which is why n is never omitted.
 */
export function formatClaimN(claim: MeasuredClaim): string {
  if (claim.numerator === null) return `n = ${claim.denominator}`;
  return `${claim.numerator} / ${claim.denominator}`;
}

/**
 * How the interval should be named on screen.
 *
 * Reading `ci_method` rather than assuming Wilson is required by the handoff
 * note, and the label is where a reader notices the difference.
 */
export function intervalLabel(claim: MeasuredClaim): string {
  switch (claim.ci_method) {
    case "wilson":
      return "95% Wilson";
    case "order_statistic":
      return "95% order statistic";
  }
}

/**
 * True when the denominator was chosen by the model rather than fixed by the
 * evaluation set, which makes the rate incomparable across model variants.
 *
 * `phase4.py` sets this on precision and explains at length why `eligible_n` is
 * null there instead. A surface that compares two runs has to surface it.
 */
export function denominatorIsModelChosen(claim: MeasuredClaim): boolean {
  return claim.config?.denominator_is_model_chosen === true;
}

/**
 * True when the distribution was cut at the match tolerance, so the median
 * describes only what fell inside it.
 *
 * Set on the offset rows. Reading a censored median as the distribution's
 * produced two withdrawn findings on 2026-08-14, so anything quoting this
 * number needs to say it.
 */
export function isCensored(claim: MeasuredClaim): boolean {
  return claim.config?.censored_at_tolerance === true;
}

/** How far a gated metric has come, for a progress indicator. Never a rate. */
export function gateFraction(claim: GatedClaim): number {
  if (claim.need <= 0) return 1;
  return Math.min(1, claim.have / claim.need);
}
