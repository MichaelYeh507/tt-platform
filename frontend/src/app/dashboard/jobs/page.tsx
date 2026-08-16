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
import {
  AmbientBackdrop,
  Button,
  Card,
  PageShell,
} from "@/components/ui";
import { ApiError, api, type Job, type JobsView } from "@/lib/api";
import { useSession } from "@/lib/useSession";
import { cn } from "@/lib/cn";

/* Roles, not shades: alarm is the one colour that means a job failed, the
   accent marks the job that is live right now, and a finished job is just
   ink because success is the unremarkable case. */
const STATUS_STYLE: Record<string, string> = {
  succeeded: "text-ink",
  failed: "text-alarm",
  running: "text-accent",
  queued: "text-ink-faint",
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
      <tr className="hover:bg-fill ">
        <td className="px-3 py-2 font-mono text-xs">{job.kind}</td>
        <td className="px-3 py-2 font-mono text-xs text-ink-muted">
          {job.source_ref}
        </td>
        <td
          className={cn(
            "px-3 py-2 text-xs font-medium",
            STATUS_STYLE[job.status] ?? "text-ink-muted",
          )}
        >
          {job.status}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums">
          {hours(job.wall_clock_s)}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-ink-muted">
          {job.compute_n ?? ""}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums">
          {ms(job.compute_p50_ms)}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-ink-muted">
          {ms(job.compute_p95_ms)}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-ink-muted">
          {ms(job.compute_max_ms)}
        </td>
        <td className="px-3 py-2 text-right font-mono text-xs tabular-nums text-ink-muted">
          {job.peak_mem_mb === null ? "" : job.peak_mem_mb.toFixed(0)}
          {job.peak_mem_source && (
            <span className="ml-1 text-[10px] text-ink-faint">
              {job.peak_mem_source === "cuda_allocated" ? "gpu" : "rss"}
            </span>
          )}
        </td>
      </tr>
      {job.error && (
        <tr>
          <td colSpan={9} className="px-3 pb-2">
            <p className="rounded-control bg-alarm-soft px-2.5 py-1.5 font-mono text-[11px] leading-relaxed text-alarm">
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
      <PageShell className="max-w-md text-sm text-ink-muted">
        Supabase is not configured.
      </PageShell>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to see the queue" />;
  if (!view) return <div className="px-6 py-24" />;

  return (
    <PageShell>
      <AmbientBackdrop strength="dim" />
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="cul-slug text-accent">Queue</p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight">Jobs</h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-muted">
            {view.n_total} jobs, {view.n_failed} failed,{" "}
            {hours(view.total_wall_clock_s)} of wall clock. Per call timing is
            shown as a distribution because a total cannot tell a uniformly slow
            run from one containing a single stall.
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          variant={failedOnly ? "active" : "secondary"}
          onClick={() => setFailedOnly(!failedOnly)}
          aria-pressed={failedOnly}
        >
          {failedOnly ? "All jobs" : "Failures only"}
        </Button>
      </header>

      <div className="cul-netline mt-6 h-px w-full opacity-60" aria-hidden />

      {error && (
        <Card tone="alarm" className="mt-6 text-sm text-alarm">
          {error}
        </Card>
      )}

      <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-xs text-ink-muted">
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
          <Card key={k.kind} pad="none" className="p-4">
            <div className="flex items-baseline justify-between">
              <h2 className="font-mono text-xs">{k.kind}</h2>
              {k.n_failed > 0 && (
                <span className="inline-flex items-center gap-1 text-[11px] text-alarm">
                  <AlertTriangle className="size-3" aria-hidden />
                  {k.n_failed} failed
                </span>
              )}
            </div>
            <p className="mt-2 font-mono text-2xl tabular-nums">{k.n_total}</p>
            <p className="mt-1 text-[11px] text-ink-muted">
              {k.n_succeeded} succeeded · {hours(k.wall_clock_s)}
            </p>
            <p className="mt-0.5 text-[11px] text-ink-muted">
              {k.median_p50_ms === null
                ? "no per call timing reported"
                : `median p50 ${k.median_p50_ms.toFixed(0)} ms`}
            </p>
          </Card>
        ))}
      </div>

      <Card pad="none" className="mt-8 overflow-x-auto">
        <table className="w-full min-w-[56rem] text-left text-sm">
          <thead className="cul-slug border-b border-line bg-fill text-ink-muted">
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
          <tbody className="divide-y divide-line">
            {view.jobs.map((job) => (
              <JobRow key={job.id} job={job} />
            ))}
          </tbody>
        </table>
      </Card>

      <p className="mt-4 max-w-3xl text-[11px] leading-relaxed text-ink-muted">
        Reading the distribution: a uniform slowdown shifts p50, p95 and max
        together and is what running on battery looks like on this machine,
        measured at 2.8x. A single stall leaves p50 alone and pushes max far
        above it. Nothing in a job row records the power state, so this page
        shows the numbers rather than deciding for you.
      </p>
    </PageShell>
  );
}
