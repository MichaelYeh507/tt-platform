"use client";

/**
 * `/dashboard/evidence`, which spec section 9 calls the differentiating surface.
 *
 * Every number the system holds, with what it was computed over. This page is
 * the reason the project exists: a claim without its denominator is the failure
 * mode the whole design is arranged against, and this is where a reader checks
 * that the arrangement held.
 *
 * It renders `Claim` values and nothing else. There is no path here that takes
 * a bare number, because there is no such thing on the wire: the API returns
 * either a measured row above its seeded gate or the gated shape, and the union
 * has no third member.
 */

import { useCallback, useEffect, useState } from "react";

import { ClaimCard } from "@/components/Claim";
import { SignIn } from "@/components/SignIn";
import { ApiError, api } from "@/lib/api";
import { useSession } from "@/lib/useSession";
import {
  formatClaimN,
  formatInterval,
  formatPointEstimate,
  intervalLabel,
  type Claim,
} from "@/lib/claim";

function Section({
  title,
  lead,
  children,
}: {
  title: string;
  lead?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="mt-12 first:mt-0">
      <h2 className="text-sm font-semibold tracking-tight">{title}</h2>
      {lead && (
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
          {lead}
        </p>
      )}
      <div className="mt-4">{children}</div>
    </section>
  );
}

/**
 * The full table, which is what makes this an evidence page rather than a
 * dashboard. Both variants appear in the same table with the same columns, so a
 * gated row is visibly the same kind of thing as a measured one rather than an
 * omission.
 */
function ClaimTable({ claims }: { claims: Claim[] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-zinc-200 dark:border-zinc-800">
      <table className="w-full min-w-[52rem] text-left text-sm">
        <thead className="border-b border-zinc-200 bg-zinc-50 text-xs uppercase tracking-wide text-zinc-500 dark:border-zinc-800 dark:bg-zinc-900/50">
          <tr>
            <th className="px-4 py-2.5 font-medium">Metric</th>
            <th className="px-4 py-2.5 font-medium">Stratum</th>
            <th className="px-4 py-2.5 text-right font-medium">Value</th>
            <th className="px-4 py-2.5 text-right font-medium">n</th>
            <th className="px-4 py-2.5 font-medium">Interval</th>
            <th className="px-4 py-2.5 font-medium">Method</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100 dark:divide-zinc-900">
          {claims.map((claim, index) => (
            <tr
              key={`${claim.metric}-${claim.stratum ?? "pooled"}-${index}`}
              className="hover:bg-zinc-50 dark:hover:bg-zinc-900/40"
            >
              <td className="px-4 py-2.5 font-mono text-xs">{claim.metric}</td>
              <td className="px-4 py-2.5 text-xs text-zinc-500">
                {claim.stratum ?? "pooled"}
              </td>

              {claim.kind === "measured" && (
                <>
                  <td className="px-4 py-2.5 text-right font-mono tabular-nums">
                    {formatPointEstimate(claim)}
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono text-xs tabular-nums text-zinc-500">
                    {formatClaimN(claim)}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs tabular-nums text-zinc-500">
                    {formatInterval(claim)}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-zinc-500">
                    {intervalLabel(claim)}
                  </td>
                </>
              )}

              {claim.kind === "gated" && (
                <>
                  {/* No value column, deliberately. A dash or a zero here would
                      read as a measurement of nothing. */}
                  <td className="px-4 py-2.5 text-right text-xs text-zinc-400 dark:text-zinc-600">
                    gated
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono text-xs tabular-nums text-zinc-500">
                    {claim.have} / {claim.need}
                  </td>
                  <td
                    className="px-4 py-2.5 text-xs text-zinc-400 dark:text-zinc-600"
                    colSpan={2}
                  >
                    needs {claim.need - claim.have} more
                  </td>
                </>
              )}

              {claim.kind === "no_interval" && (
                <>
                  <td className="px-4 py-2.5 text-right text-xs text-zinc-400 dark:text-zinc-600">
                    no estimate
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono text-xs tabular-nums text-zinc-500">
                    n = {claim.n}
                  </td>
                  <td
                    className="px-4 py-2.5 text-xs text-zinc-400 dark:text-zinc-600"
                    colSpan={2}
                  >
                    {claim.rationale}
                  </td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function EvidencePage() {
  const { session, ready, configured } = useSession();
  const [headline, setHeadline] = useState<Claim[]>([]);
  const [all, setAll] = useState<Claim[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!session) return;
    try {
      const [pooled, rows] = await Promise.all([
        api.headlineClaims(),
        api.listClaims(),
      ]);
      setHeadline(pooled);
      setAll(rows);
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? `${caught.message} (is the backend running on ${process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}?)`
          : String(caught),
      );
    }
  }, [session]);

  useEffect(() => {
    const timer = setTimeout(() => void load(), 0);
    return () => clearTimeout(timer);
  }, [load]);

  if (!configured) {
    return (
      <div className="mx-auto max-w-md px-6 py-24 text-sm text-zinc-500">
        Supabase is not configured. Set NEXT_PUBLIC_SUPABASE_URL and
        NEXT_PUBLIC_SUPABASE_ANON_KEY in frontend/.env.local.
      </div>
    );
  }

  if (!ready && !session) {
    return <div className="px-6 py-24" />;
  }

  if (!session) {
    return (
      <SignIn
        title="Sign in to see the evidence"
        note={
          "These measurements are readable by any signed in account, and "
          + "writable by none. The tables holding them have no anonymous read "
          + "policy, so an unauthenticated page would show zero rows and look "
          + "like a project with no numbers, which is why this asks rather "
          + "than showing you an empty table."
        }
      />
    );
  }

  const gatedCount = headline.filter((c) => c.kind === "gated").length;
  const noIntervalCount = all.filter((c) => c.kind === "no_interval").length;

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Evidence</h1>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
          Every number this system holds, with the denominator it was computed
          over and the interval around it. A metric whose evidence has not
          reached its seeded threshold is shown gated rather than estimated, and
          the threshold was seeded before any result was seen.
        </p>
      </header>

      {error && (
        <p className="mt-6 rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-400">
          {error}
        </p>
      )}

      <Section
        title="Pooled"
        lead={
          gatedCount > 0
            ? `Every pooled number, plus every seeded gate with nothing behind it. ${gatedCount} of ${headline.length} are gated, which is the gate working rather than a gap in the page.`
            : "Every pooled number this project holds."
        }
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {headline.map((claim) => (
            <ClaimCard key={claim.metric} claim={claim} />
          ))}
        </div>
      </Section>

      <Section
        title="Every row"
        lead={
          "Pooled rows lead their strata. A stratum below the gate carries its "
          + "own count rather than the corpus total, so the number shown is how "
          + "far that stratum is from being sayable."
          + (noIntervalCount > 0
            ? ` ${noIntervalCount} rows are too small for an interval to exist at all and publish no estimate.`
            : "")
        }
      >
        {all.length > 0 ? (
          <ClaimTable claims={all} />
        ) : (
          <p className="rounded-xl border border-dashed border-zinc-200 px-4 py-8 text-center text-sm text-zinc-500 dark:border-zinc-800">
            No eval_runs rows are visible to this account.
          </p>
        )}
      </Section>
    </div>
  );
}
