/**
 * The only component in this app that renders a measured number.
 *
 * It takes a `Claim` and nothing else, so the two states of hard rule 1 are the
 * two branches of one switch. There is no prop for "just show me this value",
 * which is deliberate: a surface that wants to display something unmeasured has
 * to go and measure it first, or render as gated.
 *
 * Gated is a designed state rather than an error state. Three of the five
 * seeded gates have no labels behind them at all, so these cards are what a
 * visitor sees first on several surfaces, and they should read as a project
 * that knows what it has not measured rather than as a broken panel.
 */

import { LockKeyhole, Ruler, Scissors } from "lucide-react";
import {
  denominatorIsModelChosen,
  formatClaimN,
  formatInterval,
  formatPointEstimate,
  gateFraction,
  intervalLabel,
  isCensored,
  type Claim,
  type GatedClaim,
  type MeasuredClaim,
  type NoIntervalClaim,
} from "@/lib/claim";
import { cn } from "@/lib/cn";

/** `rally_boundary_recall` reads as "Rally boundary recall" on a card. */
function humanize(metric: string): string {
  const words = metric.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function Caveat({
  icon: Icon,
  children,
}: {
  icon: typeof Ruler;
  children: React.ReactNode;
}) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-500/10 px-2.5 py-1 text-[11px] font-medium text-amber-700 ring-1 ring-inset ring-amber-500/20 dark:text-amber-400">
      <Icon className="size-3" aria-hidden />
      {children}
    </span>
  );
}

function Shell({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        "flex flex-col gap-3 rounded-xl border border-zinc-200 bg-white p-5",
        "dark:border-zinc-800 dark:bg-zinc-950",
        className,
      )}
    >
      {children}
    </div>
  );
}

function Measured({ claim }: { claim: MeasuredClaim }) {
  return (
    <Shell>
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="text-sm font-medium text-zinc-600 dark:text-zinc-400">
          {humanize(claim.metric)}
        </h3>
        {claim.stratum && (
          <span className="rounded-md bg-zinc-100 px-2 py-0.5 font-mono text-[11px] text-zinc-600 dark:bg-zinc-900 dark:text-zinc-400">
            {claim.stratum}
          </span>
        )}
      </div>

      <div className="flex items-baseline gap-3">
        <span className="font-mono text-4xl tracking-tight tabular-nums text-zinc-900 dark:text-zinc-50">
          {formatPointEstimate(claim)}
        </span>
        {/* The denominator sits next to the estimate, not in a tooltip. */}
        <span className="font-mono text-sm tabular-nums text-zinc-500 dark:text-zinc-500">
          {formatClaimN(claim)}
        </span>
      </div>

      <div className="text-xs text-zinc-500 dark:text-zinc-400">
        <span className="font-mono tabular-nums">{formatInterval(claim)}</span>
        <span className="mx-1.5 text-zinc-300 dark:text-zinc-700">·</span>
        {intervalLabel(claim)}
      </div>

      {(denominatorIsModelChosen(claim) || isCensored(claim)) && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {denominatorIsModelChosen(claim) && (
            <Caveat icon={Ruler}>denominator chosen by the model</Caveat>
          )}
          {isCensored(claim) && (
            <Caveat icon={Scissors}>censored at the match tolerance</Caveat>
          )}
        </div>
      )}
    </Shell>
  );
}

function Gated({ claim }: { claim: GatedClaim }) {
  const fraction = gateFraction(claim);

  return (
    <Shell className="border-dashed">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="text-sm font-medium text-zinc-600 dark:text-zinc-400">
          {humanize(claim.metric)}
        </h3>
        <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-zinc-500 dark:text-zinc-500">
          <LockKeyhole className="size-3" aria-hidden />
          Gated
        </span>
      </div>

      {/* No estimate, because there is not one. The counts are the content. */}
      <div className="flex items-baseline gap-2">
        <span className="font-mono text-4xl tracking-tight tabular-nums text-zinc-400 dark:text-zinc-600">
          {claim.have}
        </span>
        <span className="font-mono text-sm tabular-nums text-zinc-500">
          of {claim.need} labels
        </span>
      </div>

      <div
        className="h-1 overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-900"
        role="progressbar"
        aria-valuenow={claim.have}
        aria-valuemin={0}
        aria-valuemax={claim.need}
        aria-label={`${humanize(claim.metric)} labelling progress`}
      >
        <div
          className="h-full rounded-full bg-zinc-300 dark:bg-zinc-700"
          style={{ width: `${fraction * 100}%` }}
        />
      </div>

      <p className="text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">
        {claim.rationale}
      </p>
    </Shell>
  );
}

function NoInterval({ claim }: { claim: NoIntervalClaim }) {
  return (
    <Shell className="border-dashed">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="text-sm font-medium text-zinc-600 dark:text-zinc-400">
          {humanize(claim.metric)}
        </h3>
        {claim.stratum && (
          <span className="rounded-md bg-zinc-100 px-2 py-0.5 font-mono text-[11px] text-zinc-600 dark:bg-zinc-900 dark:text-zinc-400">
            {claim.stratum}
          </span>
        )}
      </div>

      {/* n stands where the estimate would be, because n is what there is. */}
      <div className="flex items-baseline gap-2">
        <span className="font-mono text-4xl tracking-tight tabular-nums text-zinc-400 dark:text-zinc-600">
          n = {claim.n}
        </span>
      </div>

      <p className="inline-flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400">
        <Ruler className="size-3 shrink-0" aria-hidden />
        {claim.rationale}
      </p>
    </Shell>
  );
}

export function ClaimCard({ claim }: { claim: Claim }) {
  switch (claim.kind) {
    case "measured":
      return <Measured claim={claim} />;
    case "gated":
      return <Gated claim={claim} />;
    case "no_interval":
      return <NoInterval claim={claim} />;
  }
}
