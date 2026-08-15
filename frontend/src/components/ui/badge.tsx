/**
 * A small label attached to something else.
 *
 * The tones are a fixed vocabulary and each one means a specific thing in this
 * product. They are not decoration and should not be picked for looks:
 *
 *   neutral   a fact with no judgement attached
 *   mono      an identifier: a source ref, a stratum name, a job kind
 *   accent    the thing currently selected
 *   caution   shipped with nothing checking it. One metric wears this
 *   alarm     something failed
 *
 * Amber in particular is spent. `in_flight_speed` is the only value in the
 * product with no ground truth behind it, and the amber state is how a reader
 * tells it apart from a measured number and from a gated one. Spending amber on
 * an ordinary warning would take that signal away.
 */

import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/cn";

const badge = cva(
  "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-1 text-[11px] font-medium ring-1 ring-inset",
  {
    variants: {
      tone: {
        neutral: "bg-fill text-ink-muted ring-line",
        mono: "bg-fill font-mono font-normal text-ink-muted ring-line",
        accent: "bg-accent-soft text-accent ring-accent/25",
        caution: "bg-caution-soft text-caution ring-caution/25",
        alarm: "bg-alarm-soft text-alarm ring-alarm/25",
      },
      size: {
        sm: "px-2 py-0.5 text-[10px]",
        md: "",
      },
    },
    defaultVariants: { tone: "neutral", size: "md" },
  },
);

export type BadgeProps = React.ComponentProps<"span"> &
  VariantProps<typeof badge>;

export function Badge({ className, tone, size, ...props }: BadgeProps) {
  return <span className={cn(badge({ tone, size }), className)} {...props} />;
}
