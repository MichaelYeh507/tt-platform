"use client";

/**
 * The shell every chart on the analytics surface sits in.
 *
 * Three things it guarantees, so no individual chart has to remember them:
 *
 * **n is in the header, not the tooltip.** A shape without the count it was
 * taken over is a number without a denominator. It is rendered where a reader
 * sees it before they read the shape, not behind a hover.
 *
 * **A table view exists for every chart.** Colour on a continuous scale is not
 * an accessible encoding on its own, and a tooltip is an enhancement rather than
 * the only route to a value.
 *
 * **The qualifying claim sits under the chart.** Most of them are gated, which
 * is the honest state of this project: showing a bounce heatmap without saying
 * that bounce placement accuracy has no labels behind it would assert more than
 * the pipeline can support.
 */

import { useState } from "react";
import { AlertTriangle, Table2, BarChart3 } from "lucide-react";

import { ClaimCard } from "@/components/Claim";
import type { Claim } from "@/lib/claim";

export function ChartFrame({
  title,
  n,
  nLabel,
  caption,
  claim,
  unvalidated,
  chart,
  table,
}: {
  title: string;
  n: number;
  nLabel: string;
  caption?: string;
  claim?: Claim;
  /**
   * Why nothing checks this shape, when nothing does.
   *
   * A third state, distinct from both a measured claim and a gated one, because
   * it is neither. Gated means labels would fix it and the count says how many;
   * this means no ground truth exists to compare against at all, and no amount
   * of labeling the current corpus would produce one. Rendering the two the
   * same way would tell a reader that a card is one collection session from
   * being trustworthy when it is not.
   */
  unvalidated?: string;
  chart: React.ReactNode;
  table: React.ReactNode;
}) {
  const [showTable, setShowTable] = useState(false);

  return (
    <section className="rounded-card border border-line bg-surface-1 p-5 ">
      <header className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold tracking-tight">{title}</h2>
          {/* The denominator, in front of the shape rather than behind it. */}
          <p className="mt-0.5 font-mono text-xs tabular-nums text-ink-muted">
            n = {n} {nLabel}
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowTable(!showTable)}
          aria-pressed={showTable}
          className="inline-flex items-center gap-1.5 rounded-control border border-line px-2 py-1 text-[11px] text-ink-muted transition-colors hover:bg-fill "
        >
          {showTable ? (
            <BarChart3 className="size-3" aria-hidden />
          ) : (
            <Table2 className="size-3" aria-hidden />
          )}
          {showTable ? "Chart" : "Table"}
        </button>
      </header>

      <div className="mt-4">{showTable ? table : chart}</div>

      {caption && (
        <p className="mt-3 text-[11px] leading-relaxed text-ink-muted">
          {caption}
        </p>
      )}

      {claim && (
        <div className="mt-4 border-t border-line pt-4 ">
          <p className="mb-2 text-[11px] font-medium uppercase tracking-wide text-ink-faint">
            How much to trust this
          </p>
          <ClaimCard claim={claim} />
        </div>
      )}

      {unvalidated && (
        <div className="mt-4 border-t border-line pt-4 ">
          <p className="mb-2 text-[11px] font-medium uppercase tracking-wide text-ink-faint">
            How much to trust this
          </p>
          {/* Amber and an alert icon rather than the neutral zinc a gated card
              wears. A gated card is a promise with a counter on it; this is not
              a promise, and the two must not look alike. */}
          <div className="flex gap-2.5 rounded-card border border-dashed border-caution/40 bg-caution-soft p-4">
            <AlertTriangle
              className="mt-0.5 size-4 shrink-0 text-caution"
              aria-hidden
            />
            <div>
              <p className="text-xs font-medium text-caution">
                Not validated
              </p>
              <p className="mt-1 text-[11px] leading-relaxed text-ink-muted">
                {unvalidated}
              </p>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
