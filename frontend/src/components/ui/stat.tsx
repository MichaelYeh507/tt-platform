/**
 * A count, with what it counts.
 *
 * **This is not a claim and must never become one.** `ClaimCard` renders things
 * that were measured against ground truth and carry an interval; `Stat` renders
 * things the pipeline simply produced, like "242 rallies" or "45 jobs". A count
 * has nothing to be uncertain about, so it needs no interval. The moment one
 * count is divided by another it stops being a count, and it belongs in
 * `ClaimCard` with a denominator behind it.
 *
 * That boundary is enforced rather than described. A `value` containing a
 * percent sign is a rate by definition, and a rate with no denominator beside it
 * is hard rule 1's failure case, so it throws in development instead of
 * rendering. Pass `of` to name the denominator and the rate is legal again:
 * "11.5%" `of` "9,108 of 78,953 frames" says what was divided by what.
 *
 * The check runs in development only. In production a thrown error would replace
 * a page with a blank screen over a formatting mistake, which is worse for a
 * reader than a number they can question.
 */

import { cn } from "@/lib/cn";

export class RateWithoutDenominator extends Error {
  constructor(label: string, value: string) {
    super(
      `<Stat label="${label}"> was given the rate ${JSON.stringify(value)} with `
        + `no denominator. A rate needs an "of" prop naming what it was computed `
        + `over, or it belongs in <ClaimCard> with an eval_runs row behind it. `
        + `See hard rule 1 in CLAUDE.md.`,
    );
    this.name = "RateWithoutDenominator";
  }
}

export function assertNotABareRate(
  label: string,
  value: string,
  of: string | undefined,
): void {
  if (value.includes("%") && !of) throw new RateWithoutDenominator(label, value);
}

export function Stat({
  label,
  value,
  of,
  hint,
  className,
  emphasis = "normal",
  tone = "ink",
}: {
  label: string;
  value: string | number;
  /** What the value was computed over. Required when the value is a rate. */
  of?: string;
  /** One line of context under the number. */
  hint?: string;
  className?: string;
  /** `lead` is the one number a panel is about. At most one per panel. */
  emphasis?: "normal" | "lead";
  /**
   * `accent` marks the count of measured things, and only that. The accent is
   * spent on measurement across the product, so a Stat wearing it is making
   * the same statement a lit claim card edge makes.
   */
  tone?: "ink" | "accent";
}) {
  const text = typeof value === "number" ? value.toLocaleString() : value;
  if (process.env.NODE_ENV !== "production") {
    assertNotABareRate(label, text, of);
  }

  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <span className="text-[11px] font-medium uppercase tracking-wide text-ink-faint">
        {label}
      </span>
      <span className="flex items-baseline gap-2">
        <span
          className={cn(
            "font-mono tracking-tight tabular-nums",
            tone === "accent" ? "text-accent" : "text-ink",
            emphasis === "lead" ? "text-3xl sm:text-4xl" : "text-xl",
          )}
        >
          {text}
        </span>
        {of && (
          <span className="font-mono text-xs tabular-nums text-ink-faint">
            {of}
          </span>
        )}
      </span>
      {hint && (
        <span className="text-[11px] leading-relaxed text-ink-faint">
          {hint}
        </span>
      )}
    </div>
  );
}
