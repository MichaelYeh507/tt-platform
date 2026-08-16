"use client";

/**
 * The nav across spec section 9's surfaces.
 *
 * Routes that are not built yet appear, disabled, rather than being hidden. A
 * nav that grows as the project does hides the shape of the thing being built;
 * this one says what the product is and which parts of it exist, which is the
 * same posture the gated cards take toward numbers.
 */

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  ClipboardList,
  Columns2,
  ListVideo,
  Scale,
  Settings,
  Users,
} from "lucide-react";

import { cn } from "@/lib/cn";
import { ThemeToggle } from "./ThemeToggle";

type Item = {
  href: string;
  label: string;
  icon: typeof Scale;
  ready?: boolean;
};

/**
 * Two groups, in this order deliberately. The first is what a coach came for;
 * the second is the workbench that produces it. The old order led with
 * Evidence and Label, which is the pipeline's view of itself, and it is most
 * of why the product read as a developer tool: the sidebar was speaking the
 * builder's language before the viewer's.
 */
const COACH_ITEMS: Item[] = [
  { href: "/dashboard/matches", label: "Matches", icon: ListVideo, ready: true },
  { href: "/dashboard/players", label: "Players", ready: true, icon: Users },
  { href: "/dashboard/compare", label: "Compare", ready: true, icon: Columns2 },
];

const WORKBENCH_ITEMS: Item[] = [
  { href: "/dashboard/evidence", label: "Evidence", icon: Scale, ready: true },
  { href: "/dashboard/label", label: "Label", icon: ClipboardList, ready: true },
  { href: "/dashboard/jobs", label: "Jobs", ready: true, icon: BarChart3 },
  { href: "/dashboard/settings", label: "Settings", ready: true, icon: Settings },
];

export function DashboardNav() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-surface-0/80 backdrop-blur-md /80">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-1 px-4 sm:px-6">
        {/* The wordmark in the display voice, under owner review 2026-08-16
            against the mono it replaced (font-mono text-sm font-semibold
            tracking-tight). The mono remains the exclusive voice of measured
            values either way; a wordmark is identity, not a measurement. */}
        <Link
          href="/"
          className="font-display mr-3 shrink-0 text-xl uppercase leading-none tracking-[0.05em]"
        >
          Edge<span className="text-accent">ball</span>
        </Link>

        <nav className="flex min-w-0 flex-1 items-center gap-0.5 overflow-x-auto">
          {[...COACH_ITEMS, null, ...WORKBENCH_ITEMS].map((item) => {
            if (item === null) {
              return (
                <span
                  key="divider"
                  aria-hidden
                  className="mx-1.5 h-4 w-px shrink-0 bg-line"
                />
              );
            }
            const { href, label, icon: Icon, ready } = item;
            const active = pathname === href || pathname.startsWith(`${href}/`);

            if (!ready) {
              return (
                <span
                  key={href}
                  aria-disabled
                  title="Not built yet"
                  className="flex shrink-0 cursor-not-allowed items-center gap-1.5 rounded-control px-2.5 py-1.5 text-sm text-ink-faint"
                >
                  <Icon className="size-4" aria-hidden />
                  {label}
                </span>
              );
            }

            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex shrink-0 items-center gap-1.5 rounded-control px-2.5 py-1.5 text-sm transition-colors",
                  active
                    ? "bg-fill font-medium text-ink  "
                    : "text-ink-muted hover:bg-fill hover:text-ink",
                )}
              >
                <Icon className="size-4" aria-hidden />
                {label}
              </Link>
            );
          })}
        </nav>

        <ThemeToggle />
      </div>
    </header>
  );
}
