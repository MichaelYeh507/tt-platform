"use client";

/**
 * The nav for the published site.
 *
 * `DashboardNav` is the wrong nav for a page with no features behind it: it
 * lists Matches, Players, Compare, Evidence, Label, Jobs and Settings, and on
 * the deployed build `NEXT_PUBLIC_API_URL` is unset so every one of those
 * renders empty or errors. A nav that advertises seven surfaces and delivers
 * none is worse than a nav with three honest links.
 *
 * There is no Sign in. Owner decision 2026-08-17: the deployed build ships no
 * Supabase environment at all, which also takes the open question about public
 * signups off the critical path rather than answering it by accident.
 */

import Link from "next/link";

import { REPO_URL } from "@/lib/site";
import { ThemeToggle } from "./ThemeToggle";

export function PublicNav() {
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-surface-0/80 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-4 sm:px-6">
        <Link
          href="/"
          className="font-display shrink-0 text-xl uppercase leading-none tracking-[0.05em]"
        >
          Edge<span className="text-accent">ball</span>
        </Link>

        <nav className="flex min-w-0 flex-1 items-center gap-5 text-sm">
          <a
            href="#how"
            className="text-ink-muted transition-colors hover:text-ink"
          >
            How it works
          </a>
          <a
            href="#features"
            className="text-ink-muted transition-colors hover:text-ink"
          >
            Features
          </a>
        </nav>

        <a
          href={REPO_URL}
          className="shrink-0 text-sm text-ink-muted transition-colors hover:text-ink"
        >
          View the repo
        </a>
        <ThemeToggle />
      </div>
    </header>
  );
}
