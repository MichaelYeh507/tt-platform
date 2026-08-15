/**
 * A heading and the note that qualifies it.
 *
 * Almost every section on every surface in this app carries a sentence saying
 * what the reader is looking at and what it does not claim. That is deliberate
 * and it is the house style, so it gets a primitive rather than being retyped
 * with a slightly different size each time.
 */

import { cn } from "@/lib/cn";

export function SectionHeading({
  title,
  note,
  actions,
  level = "h2",
  className,
}: {
  title: React.ReactNode;
  /** What this section does and does not claim. */
  note?: React.ReactNode;
  actions?: React.ReactNode;
  level?: "h1" | "h2" | "h3";
  className?: string;
}) {
  const Tag = level;
  return (
    <div
      className={cn(
        "flex flex-wrap items-end justify-between gap-x-4 gap-y-2",
        className,
      )}
    >
      <div className="min-w-0">
        <Tag
          className={cn(
            "tracking-tight text-ink",
            level === "h1"
              ? "text-[28px] font-semibold"
              : "text-sm font-semibold uppercase tracking-[0.12em]",
          )}
        >
          {title}
        </Tag>
        {note && (
          <p className="mt-1 max-w-prose text-[11px] leading-relaxed text-ink-faint">
            {note}
          </p>
        )}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}

/** The page shell. One max width and one gutter, set here and nowhere else. */
export function PageShell({
  className,
  wide = false,
  ...props
}: React.ComponentProps<"div"> & { wide?: boolean }) {
  return (
    <div
      className={cn(
        "mx-auto w-full px-4 py-10 sm:px-6",
        wide ? "max-w-[100rem]" : "max-w-7xl",
        className,
      )}
      {...props}
    />
  );
}
