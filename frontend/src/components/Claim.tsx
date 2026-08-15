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
import { Badge, Card, CardHeader, CardTitle } from "@/components/ui";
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
    <Badge tone="caution">
      <Icon className="size-3" aria-hidden />
      {children}
    </Badge>
  );
}

/**
 * The panel, now the shared `Card` primitive.
 *
 * `tone="pending"` is the dashed border the gated and no-interval states wear.
 * Only the classNames moved here; every branch, format call and slot below is
 * unchanged, which is the guard the design pass runs under.
 */
function Shell({
  tone,
  className,
  children,
}: {
  tone?: "neutral" | "pending";
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <Card tone={tone} className={cn("gap-3", className)}>
      {children}
    </Card>
  );
}

function Measured({ claim }: { claim: MeasuredClaim }) {
  return (
    <Shell>
      <CardHeader>
        <CardTitle>{humanize(claim.metric)}</CardTitle>
        {claim.stratum && <Badge tone="mono">{claim.stratum}</Badge>}
        {/* The state, declared. The accent is spent on measurement and on
            nothing else, which is the visual hierarchy of the three states. */}
        {!claim.stratum && (
          <span className="inline-flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.12em] text-accent">
            <span
              className="size-1.5 rounded-full bg-accent shadow-[0_0_8px_var(--accent)]"
              aria-hidden
            />
            Measured
          </span>
        )}
      </CardHeader>

      {/* The readout well. Purely presentational: the value and denominator
          inside it are the same two spans they were before the material pass. */}
      <div className="mat-well relative overflow-hidden rounded-control px-4 py-3">
        <div className="relative flex items-baseline gap-3">
          <span className="font-mono text-4xl tracking-tight tabular-nums text-ink">
            {formatPointEstimate(claim)}
          </span>
          {/* The denominator sits next to the estimate, not in a tooltip. */}
          <span className="font-mono text-sm tabular-nums text-ink-faint">
            {formatClaimN(claim)}
          </span>
        </div>
      </div>

      <div className="text-xs text-ink-muted">
        <span className="font-mono tabular-nums">{formatInterval(claim)}</span>
        <span className="mx-1.5 text-ink-faint">·</span>
        <span className="text-[11px] uppercase tracking-[0.08em] text-ink-faint">
          {intervalLabel(claim)}
        </span>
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
    <Shell tone="pending">
      <CardHeader>
        <CardTitle>{humanize(claim.metric)}</CardTitle>
        <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink-faint">
          <LockKeyhole className="size-3" aria-hidden />
          Gated
        </span>
      </CardHeader>

      {/* No estimate, because there is not one. The counts are the content,
          and they sit in the same well at the same size a measured value does,
          because a gated card carries the same mass as a measured one. The
          hatch is what says reserved rather than empty. */}
      <div className="mat-well mat-hatch relative overflow-hidden rounded-control px-4 py-3">
        <div className="relative flex items-baseline gap-2">
          <span className="font-mono text-4xl tracking-tight tabular-nums text-ink-muted">
            {claim.have}
          </span>
          <span className="font-mono text-sm tabular-nums text-ink-faint">
            of {claim.need} labels
          </span>
        </div>
      </div>

      {/* Ticks rather than a filled bar: a bar invites reading the fill as a
          rate, and this is a count of labels against a seeded threshold. */}
      <div
        className="mat-ticks h-1.5 overflow-hidden rounded-full opacity-60"
        role="progressbar"
        aria-valuenow={claim.have}
        aria-valuemin={0}
        aria-valuemax={claim.need}
        aria-label={`${humanize(claim.metric)} labelling progress`}
      >
        <div
          className="h-full rounded-full bg-ink-faint"
          style={{ width: `${fraction * 100}%` }}
        />
      </div>
      <span className="text-[11px] uppercase tracking-[0.08em] text-ink-faint">
        {claim.need - claim.have} more labels unlock this
      </span>

      <p className="text-xs leading-relaxed text-ink-muted">
        {claim.rationale}
      </p>
    </Shell>
  );
}

function NoInterval({ claim }: { claim: NoIntervalClaim }) {
  return (
    <Shell tone="pending">
      <CardHeader>
        <CardTitle>{humanize(claim.metric)}</CardTitle>
        {claim.stratum && <Badge tone="mono">{claim.stratum}</Badge>}
        {!claim.stratum && (
          <span className="text-[10px] font-medium uppercase tracking-[0.12em] text-ink-faint">
            No interval
          </span>
        )}
      </CardHeader>

      {/* n stands where the estimate would be, because n is what there is. The
          well is plain rather than hatched: this is not waiting on labels, it
          is a sample too small for an interval to exist at all. */}
      <div className="mat-well relative overflow-hidden rounded-control px-4 py-3">
        <div className="relative flex items-baseline gap-2">
          <span className="font-mono text-4xl tracking-tight tabular-nums text-ink-muted">
            n = {claim.n}
          </span>
        </div>
      </div>

      <p className="inline-flex items-center gap-1.5 text-xs text-ink-muted">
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
