/**
 * Rally duration, and the gap between what was segmented and what a rally is.
 *
 * A displayed rally is short at both ends, by definition rather than by error.
 *
 * **At the start**, the labeled instant is the racket strike that serves the
 * ball. ITTF Law 2.5.1 puts the ball in play earlier, at "the last moment at
 * which it is stationary on the palm of the free hand before being
 * intentionally projected in service", which is the toss release. A legal toss
 * must rise 16 cm, so the ball is airborne at least **0.36 s** before the
 * strike.
 *
 * **At the end**, the labeled instant is the last contact the ball makes with a
 * racket or the table, whichever is later. The ball reaching the floor
 * afterwards is not part of the rally under this protocol, but a coach watching
 * would count until it goes dead, roughly **0.30 s** later.
 *
 * So a rally as segmented is about **0.66 s shorter** than a coach would
 * describe the same rally.
 *
 * **Why the strike rather than the toss, since the toss is what the rules say.**
 * The segmenter fires at the toss, running a median 17.5 frames early against
 * TTHQ's strike based `Begin`, which is exactly the flight time of a legal toss.
 * Labeling at the toss would have produced a Phase 4 median boundary offset near
 * zero, and no reader could then distinguish a well calibrated segmenter from a
 * definition chosen to make it look calibrated. The strike is also the crisper
 * frame: at release the ball moves about 3 cm in the first frame, while at the
 * strike it goes from stationary to 15 to 25 m/s between one frame and the next.
 *
 * **Both constants were measured and recorded before Phase 4 ran**, so using
 * them in a display layer is not contaminated by the evaluation. This is a
 * display decision and it touches no `eval_runs` row: changing what the product
 * shows is legitimate, changing what the metric measures is not.
 *
 * The default here is `segmented`, because that is what the API returns and what
 * `rally_boundary_recall` is denominated against. Anything showing the rules
 * correct figure has to say which it is showing, which is what `describe` is for.
 */

/** Airborne time of a legal 16 cm toss, before the serving strike. */
export const TOSS_FLIGHT_S = 0.36;

/** From the last contact to the ball going dead. */
export const BALL_DEAD_S = 0.3;

/** What the two protocols together cost a displayed duration. */
export const RULES_CORRECT_PADDING_S = TOSS_FLIGHT_S + BALL_DEAD_S;

export type DurationBasis = "segmented" | "rules_correct";

/**
 * The duration to show, in seconds.
 *
 * `segmented` is what the segmenter produced and what the measurement is about.
 * `rules_correct` adds the two measured constants back and is what a coach
 * would recognise. Neither is wrong; they answer different questions.
 */
export function rallyDuration(
  segmentedSeconds: number | null,
  basis: DurationBasis,
): number | null {
  if (segmentedSeconds === null) return null;
  return basis === "segmented"
    ? segmentedSeconds
    : segmentedSeconds + RULES_CORRECT_PADDING_S;
}

/** How the figure must be labelled, so a reader knows which question it answers. */
export function describe(basis: DurationBasis): string {
  return basis === "segmented"
    ? "as segmented, racket strike to last contact"
    : `rules correct, +${RULES_CORRECT_PADDING_S.toFixed(2)} s of toss and dead ball`;
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null) return "unknown";
  return `${seconds.toFixed(2)} s`;
}
