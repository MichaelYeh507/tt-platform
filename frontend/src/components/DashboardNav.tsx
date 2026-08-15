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

const ITEMS: Item[] = [
  { href: "/dashboard/evidence", label: "Evidence", icon: Scale, ready: true },
  { href: "/dashboard/label", label: "Label", icon: ClipboardList, ready: true },
  { href: "/dashboard/matches", label: "Matches", icon: ListVideo, ready: true },
  { href: "/dashboard/players", label: "Players", ready: true, icon: Users },
  { href: "/dashboard/compare", label: "Compare", ready: true, icon: Columns2 },
  { href: "/dashboard/jobs", label: "Jobs", ready: true, icon: BarChart3 },
  { href: "/dashboard/settings", label: "Settings", ready: true, icon: Settings },
];

export function DashboardNav() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-40 border-b border-zinc-200 bg-white/80 backdrop-blur-md dark:border-zinc-800 dark:bg-zinc-950/80">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-1 px-4 sm:px-6">
        <Link
          href="/dashboard/evidence"
          className="mr-3 shrink-0 font-mono text-sm font-semibold tracking-tight"
        >
          tt<span className="text-zinc-400">-</span>platform
        </Link>

        <nav className="flex min-w-0 flex-1 items-center gap-0.5 overflow-x-auto">
          {ITEMS.map(({ href, label, icon: Icon, ready }) => {
            const active = pathname === href || pathname.startsWith(`${href}/`);

            if (!ready) {
              return (
                <span
                  key={href}
                  aria-disabled
                  title="Not built yet"
                  className="flex shrink-0 cursor-not-allowed items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm text-zinc-300 dark:text-zinc-700"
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
                  "flex shrink-0 items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm transition-colors",
                  active
                    ? "bg-zinc-100 font-medium text-zinc-900 dark:bg-zinc-900 dark:text-zinc-100"
                    : "text-zinc-500 hover:bg-zinc-50 hover:text-zinc-900 dark:hover:bg-zinc-900/60 dark:hover:text-zinc-100",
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
