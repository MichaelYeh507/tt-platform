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
import {
  AmbientBackdrop,
  Card,
  PageShell,
  Rise,
  SectionHeading,
  Stagger,
  Stat,
} from "@/components/ui";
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

/**
 * The three states, declared rather than inferred. Cheap, and it removes the
 * only reason a reader would think a gated card is a failure.
 */
function StateLegend() {
  const items = [
    {
      key: "Measured",
      dot: "bg-accent shadow-[0_0_8px_var(--accent)]",
      note: "a denominator, an interval, and the method that produced it",
    },
    {
      key: "Gated",
      dot: "bg-ink-faint",
      note: "no estimate. The count of labels standing between here and one",
    },
    {
      key: "No interval",
      dot: "bg-line-strong",
      note: "too few observations for an interval to exist at any confidence",
    },
  ];
  return (
    <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-2">
      {items.map((item) => (
        <span
          key={item.key}
          className="inline-flex items-center gap-2 text-[11px]"
        >
          <span
            className={`size-1.5 shrink-0 rounded-full ${item.dot}`}
            aria-hidden
          />
          <span className="cul-slug text-ink-muted">
            {item.key}
          </span>
          <span className="text-ink-faint">{item.note}</span>
        </span>
      ))}
    </div>
  );
}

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
      <SectionHeading title={title} note={lead} />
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
    <Card pad="none" className="overflow-x-auto">
      <table className="w-full min-w-[52rem] text-left text-sm">
        <thead className="cul-slug border-b border-line bg-fill text-ink-muted">
          <tr>
            <th className="px-4 py-2.5 font-medium">Metric</th>
            <th className="px-4 py-2.5 font-medium">Stratum</th>
            <th className="px-4 py-2.5 text-right font-medium">Value</th>
            <th className="px-4 py-2.5 text-right font-medium">n</th>
            <th className="px-4 py-2.5 font-medium">Interval</th>
            <th className="px-4 py-2.5 font-medium">Method</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {claims.map((claim, index) => (
            <tr
              key={`${claim.metric}-${claim.stratum ?? "pooled"}-${index}`}
              className="hover:bg-fill "
            >
              <td className="px-4 py-2.5 font-mono text-xs">{claim.metric}</td>
              <td className="px-4 py-2.5 text-xs text-ink-muted">
                {claim.stratum ?? "pooled"}
              </td>

              {claim.kind === "measured" && (
                <>
                  <td className="px-4 py-2.5 text-right font-mono tabular-nums">
                    {formatPointEstimate(claim)}
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono text-xs tabular-nums text-ink-muted">
                    {formatClaimN(claim)}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs tabular-nums text-ink-muted">
                    {formatInterval(claim)}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-ink-muted">
                    {intervalLabel(claim)}
                  </td>
                </>
              )}

              {claim.kind === "gated" && (
                <>
                  {/* No value column, deliberately. A dash or a zero here would
                      read as a measurement of nothing. */}
                  <td className="px-4 py-2.5 text-right text-xs text-ink-faint">
                    gated
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono text-xs tabular-nums text-ink-muted">
                    {claim.have} / {claim.need}
                  </td>
                  <td
                    className="px-4 py-2.5 text-xs text-ink-faint"
                    colSpan={2}
                  >
                    needs {claim.need - claim.have} more
                  </td>
                </>
              )}

              {claim.kind === "no_interval" && (
                <>
                  <td className="px-4 py-2.5 text-right text-xs text-ink-faint">
                    no estimate
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono text-xs tabular-nums text-ink-muted">
                    n = {claim.n}
                  </td>
                  <td
                    className="px-4 py-2.5 text-xs text-ink-faint"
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
    </Card>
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
      <PageShell className="max-w-md text-sm text-ink-muted">
        Supabase is not configured. Set NEXT_PUBLIC_SUPABASE_URL and
        NEXT_PUBLIC_SUPABASE_ANON_KEY in frontend/.env.local.
      </PageShell>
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
  const measuredCount = all.filter((c) => c.kind === "measured").length;
  const gatedRows = all.filter((c) => c.kind === "gated").length;

  return (
    <PageShell className="relative">
      {/* Under the Lights: the arena ground, dimmed because this is the most
          data dense surface in the product. */}
      <AmbientBackdrop strength="dim" />
      {/* Ambient sources parked off the corners, so the page reads as lit
          rather than filled. Decorative only. */}
      <div
        className="mat-ambient -left-40 -top-56 size-[36rem] bg-accent/12"
        aria-hidden
      />
      <div
        className="mat-ambient -right-56 top-[28rem] size-[30rem] bg-accent/8"
        aria-hidden
      />

      <p className="cul-slug text-accent">Measurement record</p>
      <SectionHeading
        level="h1"
        className="mt-2"
        title="Evidence"
        note="Every number this system holds, with the denominator it was computed over and the interval around it. A metric whose evidence has not reached its seeded threshold is shown gated rather than estimated, and the threshold was seeded before any result was seen."
      />

      <StateLegend />

      <div className="cul-netline mt-6 h-px w-full opacity-60" aria-hidden />

      {/* The shape of the page, as counts. A gated card is not a hole in this
          table, it is one of the three things a row can be, and saying how many
          of each there are is the argument the surface exists to make. */}
      <Card
        elevation="raised"
        pad="lg"
        className="mt-6 grid grid-cols-2 gap-6 sm:grid-cols-4"
      >
        <Stat label="Measured" value={measuredCount} emphasis="lead" tone="accent" />
        <Stat label="Gated" value={gatedRows} emphasis="lead" />
        <Stat label="No interval" value={noIntervalCount} emphasis="lead" />
        <Stat
          label="Rows in eval_runs"
          value={all.length}
          emphasis="lead"
          hint="Every row visible to this account, pooled and per stratum."
        />
      </Card>

      {error && (
        <Card tone="alarm" className="mt-6 text-sm text-alarm">
          {error}
        </Card>
      )}

      <Section
        title="Pooled"
        lead={
          gatedCount > 0
            ? `Every pooled number, plus every seeded gate with nothing behind it. ${gatedCount} of ${headline.length} are gated, which is the gate working rather than a gap in the page.`
            : "Every pooled number this project holds."
        }
      >
        <Stagger className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {headline.map((claim) => (
            <Rise key={claim.metric}>
              <ClaimCard claim={claim} />
            </Rise>
          ))}
        </Stagger>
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
          <p className="rounded-card border border-dashed border-line px-4 py-8 text-center text-sm text-ink-muted ">
            No eval_runs rows are visible to this account.
          </p>
        )}
      </Section>
    </PageShell>
  );
}
