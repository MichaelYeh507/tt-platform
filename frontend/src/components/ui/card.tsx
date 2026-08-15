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
  "relative flex flex-col rounded-card border transition-[border-color,box-shadow,transform] duration-200",
  {
    variants: {
      /**
       * Where the panel sits in the stack. Higher is lighter in both themes,
       * which is what the elevation tokens guarantee.
       */
      elevation: {
        flat: "border-line bg-surface-1",
        raised: "border-line bg-surface-2 shadow-e2",
        floating: "border-line-strong bg-surface-2 shadow-e3",
        /** No fill at all. For a region that groups without enclosing. */
        bare: "border-transparent bg-transparent",
      },
      /**
       * What the panel is saying about its own contents.
       *
       * `pending` is the gated state: dashed, because the border itself says
       * "not finished yet" without needing a word. `caution` is the amber
       * state and is spent on exactly one thing, the single recorded exception
       * to hard rule 2. The two must never look alike, which is why one is a
       * dashed neutral and the other a solid amber tint.
       */
      tone: {
        neutral: "",
        pending: "border-dashed",
        caution: "border-caution/40 bg-caution-soft",
        alarm: "border-alarm/40 bg-alarm-soft",
        accent: "border-accent/40 bg-accent-soft",
      },
      pad: {
        none: "",
        sm: "p-3",
        md: "p-5",
        lg: "p-6 sm:p-8",
      },
      /** Adds the hover affordance. Only for a card that is a link or a button. */
      interactive: {
        true: "cursor-pointer hover:-translate-y-0.5 hover:border-line-strong hover:shadow-e2",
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
