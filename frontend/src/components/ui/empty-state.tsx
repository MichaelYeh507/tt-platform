/**
 * A panel with nothing in it, designed rather than left over.
 *
 * Three surfaces in this product are legitimately empty and stay that way:
 * `players` holds no rows because TTHQ publishes video ids rather than fixtures,
 * `compare` refuses the similarity score a comparable product leads with, and
 * several analytics panels are gated with zero labels behind them. Each has to
 * read as a decision rather than as a page that failed to load.
 *
 * So `reason` is required. An empty state with no reason is the failure mode
 * this component exists to prevent: a reader cannot tell "there is nothing here
 * because we chose not to invent it" from "this is broken", and the difference
 * is the entire argument of the project.
 */

import { cn } from "@/lib/cn";
import { Card } from "./card";

export function EmptyState({
  icon: Icon,
  title,
  reason,
  action,
  className,
}: {
  icon?: React.ComponentType<{ className?: string }>;
  title: string;
  /** Why it is empty. Not optional, on purpose. See the module note. */
  reason: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <Card
      elevation="flat"
      tone="pending"
      pad="lg"
      className={cn("items-center text-center", className)}
    >
      {Icon && (
        <span className="mb-3 grid size-10 place-items-center rounded-full bg-fill text-ink-faint">
          <Icon className="size-5" />
        </span>
      )}
      <h3 className="text-sm font-medium text-ink">{title}</h3>
      <p className="mt-2 max-w-prose text-xs leading-relaxed text-ink-faint">
        {reason}
      </p>
      {action && <div className="mt-4">{action}</div>}
    </Card>
  );
}
