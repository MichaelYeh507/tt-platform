/**
 * Every control the reader can press.
 *
 * `asChild` renders through Radix's `Slot`, so a `Link` can wear the button's
 * styling without a nested anchor inside a button. That is the one thing worth
 * having a primitive for here: the app has several links that look like buttons
 * and each had grown its own set of classes.
 */

import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/cn";

const button = cva(
  [
    "inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap",
    "font-medium transition-[background-color,border-color,color,transform] duration-150",
    "disabled:pointer-events-none disabled:opacity-50",
    "active:translate-y-px",
  ],
  {
    variants: {
      variant: {
        /** The one action a surface most wants pressed. At most one per view. */
        primary: "bg-accent text-accent-ink hover:opacity-90",
        secondary:
          "border border-line-strong bg-surface-2 text-ink hover:bg-fill",
        outline:
          "border border-line text-ink-muted hover:border-line-strong hover:text-ink",
        ghost: "text-ink-muted hover:bg-fill hover:text-ink",
        /**
         * Reads as pressed. Used for a toggle that is currently on, so a
         * two state control does not need two different components.
         */
        active: "border border-accent/40 bg-accent-soft text-accent",
      },
      size: {
        sm: "h-7 rounded-control px-2 text-[11px]",
        md: "h-9 rounded-control px-3 text-sm",
        lg: "h-11 rounded-control px-5 text-sm",
        /** Square, for an icon alone. Needs an aria-label at the call site. */
        icon: "size-8 rounded-control",
      },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

export type ButtonProps = React.ComponentProps<"button"> &
  VariantProps<typeof button> & { asChild?: boolean };

export function Button({
  className,
  variant,
  size,
  asChild = false,
  ...props
}: ButtonProps) {
  const Component = asChild ? Slot : "button";
  return (
    <Component
      className={cn(button({ variant, size }), className)}
      {...props}
    />
  );
}

export { button as buttonVariants };
