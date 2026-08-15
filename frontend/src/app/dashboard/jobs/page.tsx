"use client";

/**
 * `/dashboard/jobs`. Spec section 9: queue, wall clock, hardware, failures.
 *
 * **Cost is shown as a distribution, never as a total alone.** Migration 0003
 * records why: `compute_s` is a running sum, so 299 calls at 265 ms and 298 at
 * 265 ms plus one at 94 seconds produce the same figure and mean opposite
 * things. p50, p95 and max sit in the table beside n for exactly that reason.
 *
 * **No power state verdict is computed here.** PROJECT-STATE records the
 * diagnostic, that the whole distribution shifts on battery with max close to
 * p50, and that a p50 near 780 ms on this machine is an unplugged run rather
 * than a result. Nothing in a job row records which it was, the owner declined
 * a column for it, so the page surfaces the numbers and names the diagnostic
 * rather than putting a guess where a measurement was refused.
 */

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Cpu, MapPin } from "lucide-react";

import { SignIn } from "@/components/SignIn";
import { ApiError, api, type Job, type JobsView } from "@/lib/api";
import { useSession } from "@/lib/useSession";
import { cn } from "@/lib/cn";

const STATUS_STYLE: Record<string, string> = {
  succeeded: "text-emerald-700 dark:text-emerald-500",
  failed: "text-rose-700 dark:text-rose-500",
  running: "text-sky-700 dark:text-sky-500",
  queued: "text-zinc-500",
};

function hours(seconds: number | null): string {
  if (seconds === null) return "unknown";
  if (seconds < 60) return `${seconds.toFixed(1)} s`;
  if (seconds < 3600) return `${(seconds / 60).toFixed(1)} min`;
  return `${(seconds / 3600).toFixed(2)} h`;
}

function ms(value: number | null): string {
  return value === null ? "" : value.toFixed(0);
}

function JobRow({ job }: { job: Job }) {
  return (
    <>
      <tr className="hover:bg-zinc-50 dark:hover:bg-zinc-900/40">
        <td className="px-3 py-2 font-mono text-xs">{job.kind}</td>
        <td className="px-3 py-2 font-mono text-xs text-zinc-500">
          {job.source_ref}
        </td>
        <td
          className={cn(
            "px-3 py-2 text-xs font-medium",
            STATUS_STYLE[job.status] ?? "text-zinc-500",
          )}
        >
          {job.status}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums">
          {hours(job.wall_clock_s)}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-zinc-500">
          {job.compute_n ?? ""}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums">
          {ms(job.compute_p50_ms)}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-zinc-500">
          {ms(job.compute_p95_ms)}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-zinc-500">
          {ms(job.compute_max_ms)}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-zinc-500">
          {job.peak_mem_mb === null ? "" : job.peak_mem_mb.toFixed(0)}
          {job.peak_mem_source && (
            <span className="ml-1 text-[10px] text-zinc-400">
              {job.peak_mem_source === "cuda_allocated" ? "gpu" : "rss"}
            </span>
          )}
        </td>
      </tr>
      {job.error && (
        <tr>
          <td colSpan={9} className="px-3 pb-2">
            <p className="rounded-md bg-rose-50 px-2.5 py-1.5 font-mono text-[11px] leading-relaxed text-rose-700 dark:bg-rose-950/30 dark:text-rose-400">
              {job.error}
            </p>
          </td>
        </tr>
      )}
    </>
  );
}

export default function JobsPage() {
  const { session, ready, configured } = useSession();
  const [view, setView] = useState<JobsView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [failedOnly, setFailedOnly] = useState(false);

  const load = useCallback(async () => {
    if (!session) return;
    try {
      setView(await api.listJobs(failedOnly ? "failed" : undefined));
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : String(caught));
    }
  }, [session, failedOnly]);

  useEffect(() => {
    const timer = setTimeout(() => void load(), 0);
    return () => clearTimeout(timer);
  }, [load]);

  if (!configured) {
    return (
      <div className="mx-auto max-w-md px-6 py-24 text-sm text-zinc-500">
        Supabase is not configured.
      </div>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to see the queue" />;
  if (!view) return <div className="px-6 py-24" />;

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Jobs</h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
            {view.n_total} jobs, {view.n_failed} failed,{" "}
            {hours(view.total_wall_clock_s)} of wall clock. Per call timing is
            shown as a distribution because a total cannot tell a uniformly slow
            run from one containing a single stall.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setFailedOnly(!failedOnly)}
          aria-pressed={failedOnly}
          className="rounded-lg border border-zinc-200 px-3 py-1.5 text-xs text-zinc-500 transition-colors hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-900"
        >
          {failedOnly ? "All jobs" : "Failures only"}
        </button>
      </header>

      {error && (
        <p className="mt-6 rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-400">
          {error}
        </p>
      )}

      <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-xs text-zinc-500">
        {view.hardware.map((h) => (
          <span key={h} className="inline-flex items-center gap-1.5">
            <Cpu className="size-3.5" aria-hidden />
            {h}
          </span>
        ))}
        {view.regions.map((r) => (
          <span key={r} className="inline-flex items-center gap-1.5">
            <MapPin className="size-3.5" aria-hidden />
            {r}
          </span>
        ))}
      </div>

      <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {view.by_kind.map((k) => (
          <div
            key={k.kind}
            className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800"
          >
            <div className="flex items-baseline justify-between">
              <h2 className="font-mono text-xs">{k.kind}</h2>
              {k.n_failed > 0 && (
                <span className="inline-flex items-center gap-1 text-[11px] text-rose-600 dark:text-rose-500">
                  <AlertTriangle className="size-3" aria-hidden />
                  {k.n_failed} failed
                </span>
              )}
            </div>
            <p className="mt-2 font-mono text-2xl tabular-nums">{k.n_total}</p>
            <p className="mt-1 text-[11px] text-zinc-500">
              {k.n_succeeded} succeeded · {hours(k.wall_clock_s)}
            </p>
            <p className="mt-0.5 text-[11px] text-zinc-500">
              {k.median_p50_ms === null
                ? "no per call timing reported"
                : `median p50 ${k.median_p50_ms.toFixed(0)} ms`}
            </p>
          </div>
        ))}
      </div>

      <div className="mt-8 overflow-x-auto rounded-xl border border-zinc-200 dark:border-zinc-800">
        <table className="w-full min-w-[56rem] text-left text-sm">
          <thead className="border-b border-zinc-200 bg-zinc-50 text-xs uppercase tracking-wide text-zinc-500 dark:border-zinc-800 dark:bg-zinc-900/50">
            <tr>
              <th className="px-3 py-2.5 font-medium">Kind</th>
              <th className="px-3 py-2.5 font-medium">Source</th>
              <th className="px-3 py-2.5 font-medium">Status</th>
              <th className="px-3 py-2.5 text-right font-medium">Wall</th>
              <th className="px-3 py-2.5 text-right font-medium">n</th>
              <th className="px-3 py-2.5 text-right font-medium">p50 ms</th>
              <th className="px-3 py-2.5 text-right font-medium">p95 ms</th>
              <th className="px-3 py-2.5 text-right font-medium">max ms</th>
              <th className="px-3 py-2.5 text-right font-medium">Peak MB</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100 dark:divide-zinc-900">
            {view.jobs.map((job) => (
              <JobRow key={job.id} job={job} />
            ))}
          </tbody>
        </table>
      </div>

      <p className="mt-4 max-w-3xl text-[11px] leading-relaxed text-zinc-500">
        Reading the distribution: a uniform slowdown shifts p50, p95 and max
        together and is what running on battery looks like on this machine,
        measured at 2.8x. A single stall leaves p50 alone and pushes max far
        above it. Nothing in a job row records the power state, so this page
        shows the numbers rather than deciding for you.
      </p>
    </div>
  );
}
