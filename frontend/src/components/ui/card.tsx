/**
 * The panel every surface in this app is built from.
 *
 * It exists because it did not. Before 2026-08-14 one hand written panel string
 * combining a radius, a zinc border, a white fill and its two dark mode
 * overrides appeared **fifteen times**, and fifteen copies of a thing drift: three of them
 * had a different radius, several had a different padding, and none of them
 * could be changed without finding the other fourteen.
 *
 * The variants are the vocabulary. If a surface needs a panel this file cannot
 * describe, add a variant here rather than a one off `className` at the call
 * site, because the one off is how the fifteen copies started.
 */

import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/cn";

const card = cva(
  "relative flex flex-col rounded-card transition-[box-shadow,transform] duration-200",
  {
    variants: {
      /**
       * The material panel from `globals.css`. Since 2026-08-15 the seven
       * layer treatment is the panel and the elevation keys are kept so call
       * sites read unchanged; the material's own shadow stack carries the
       * separation the old shadow scale did.
       */
      elevation: {
        flat: "mat-panel",
        raised: "mat-panel",
        floating: "mat-panel",
        /** No fill at all. For a region that groups without enclosing. */
        bare: "bg-transparent",
      },
      /**
       * What the panel is saying about its own contents.
       *
       * `pending` is the gated state. It keeps every material layer and spends
       * no accent on its edge, because a gated card must not look broken and
       * must not look measured either. `caution` is the amber state and is
       * spent on exactly one thing, the single recorded exception to hard
       * rule 2. The two must never look alike, which is why one is a neutral
       * edged panel and the other an amber tinted one.
       */
      tone: {
        neutral: "",
        pending: "mat-panel--gated",
        caution: "mat-edge-caution [--mat-bg:var(--caution-soft)]",
        alarm: "mat-edge-alarm [--mat-bg:var(--alarm-soft)]",
        accent: "mat-edge-accent [--mat-bg:var(--accent-soft)]",
      },
      pad: {
        none: "",
        sm: "p-3",
        md: "p-5",
        lg: "p-6 sm:p-8",
      },
      /** Adds the hover affordance. Only for a card that is a link or a button. */
      interactive: {
        true: "cursor-pointer mat-panel--hover",
        false: "",
      },
    },
    defaultVariants: {
      elevation: "flat",
      tone: "neutral",
      pad: "md",
      interactive: false,
    },
  },
);

export type CardProps = React.ComponentProps<"div"> & VariantProps<typeof card>;

export function Card({
  className,
  elevation,
  tone,
  pad,
  interactive,
  ...props
}: CardProps) {
  return (
    <div
      className={cn(card({ elevation, tone, pad, interactive }), className)}
      {...props}
    />
  );
}

/** Title on the left, a badge or a control on the right, baselines aligned. */
export function CardHeader({
  className,
  ...props
}: React.ComponentProps<"div">) {
  return (
    <div
      className={cn(
        "flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1",
        className,
      )}
      {...props}
    />
  );
}

export function CardTitle({ className, ...props }: React.ComponentProps<"h3">) {
  return (
    <h3
      className={cn(
        "text-sm font-medium tracking-tight text-ink-muted",
        className,
      )}
      {...props}
    />
  );
}

/** The one line under a title. Never holds a number; that is what `Stat` is. */
export function CardDescription({
  className,
  ...props
}: React.ComponentProps<"p">) {
  return (
    <p
      className={cn("text-xs leading-relaxed text-ink-faint", className)}
      {...props}
    />
  );
}

export function CardBody({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("flex flex-col gap-3", className)} {...props} />;
}

/** Separated by a hairline, for the qualifier that travels with the content. */
export function CardFooter({
  className,
  ...props
}: React.ComponentProps<"div">) {
  return (
    <div
      className={cn("mt-4 border-t border-line pt-4", className)}
      {...props}
    />
  );
}
