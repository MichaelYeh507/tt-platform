"use client";

/**
 * `/dashboard/matches/[id]/analytics`.
 *
 * Spec section 9: every card shows n. That is enforced by `ChartFrame`, which
 * takes `n` as a required prop, so a chart cannot be added to this page without
 * one.
 *
 * **The gated cards are the point of this surface, not an apology for it.** Two
 * of the three qualifying claims come back gated because bounce placement and
 * stroke side have no labels at all. A dashboard that showed the heatmap alone
 * would look more finished and would be claiming something the pipeline cannot
 * support. Showing the shape next to "0 of 150 labels" is the honest version and
 * it is what distinguishes this page from the same page in any other project.
 */

import { use, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";

import { ChartFrame } from "@/components/charts/ChartFrame";
import {
  BounceHeatmap,
  BounceHeatmapTable,
} from "@/components/charts/BounceHeatmap";
import {
  RallyLengthChart,
  RallyLengthTable,
} from "@/components/charts/RallyLengthChart";
import {
  DistributionChart,
  DistributionTable,
} from "@/components/charts/DistributionChart";
import { ClaimCard } from "@/components/Claim";
import { SignIn } from "@/components/SignIn";
import {
  AmbientBackdrop,
  Button,
  Card,
  PageShell,
} from "@/components/ui";
import { ApiError, api, type MatchAnalytics } from "@/lib/api";
import { useSession } from "@/lib/useSession";
import { describe as describeBasis, type DurationBasis } from "@/lib/rally";
import type { Claim } from "@/lib/claim";

function claimFor(claims: Claim[], metric: string): Claim | undefined {
  return claims.find((c) => c.metric === metric);
}

export default function AnalyticsPage(
  props: PageProps<"/dashboard/matches/[id]/analytics">,
) {
  const { id } = use(props.params);
  const { session, ready, configured } = useSession();
  const [data, setData] = useState<MatchAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [basis, setBasis] = useState<DurationBasis>("segmented");

  const load = useCallback(async () => {
    if (!session) return;
    try {
      setData(await api.getMatchAnalytics(id));
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : String(caught));
    }
  }, [session, id]);

  useEffect(() => {
    const timer = setTimeout(() => void load(), 0);
    return () => clearTimeout(timer);
  }, [load]);

  if (!configured) {
    return (
      <PageShell className="max-w-md text-sm text-ink-faint">
        Supabase is not configured.
      </PageShell>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to see analytics" />;

  if (error) {
    return (
      <PageShell className="max-w-3xl">
        <Card tone="alarm" className="text-sm text-alarm">
          {error}
        </Card>
        <Button asChild variant="ghost" size="sm" className="mt-4">
          <Link href={`/dashboard/matches/${id}`}>Back to the match</Link>
        </Button>
      </PageShell>
    );
  }

  if (!data) return <div className="px-6 py-24" />;

  const { rally_length: lengths, bounce_placement: bounces } = data;
  const strokeClaim = claimFor(data.claims, "stroke_side_accuracy");

  return (
    <PageShell>
      {/* Under the Lights: the ambient arena ground, dimmed because every
          card below is data dense. */}
      <AmbientBackdrop strength="dim" />

      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link href={`/dashboard/matches/${id}`}>
          <ArrowLeft className="size-4" aria-hidden />
          Match
        </Link>
      </Button>

      <header className="mt-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="cul-slug text-accent">Match analytics</p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight">
            Analytics
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-muted">
            Every card carries the count it was computed over, and the
            measurement that says how far to trust it. Where there is no
            measurement, the card says so rather than leaving it out.
          </p>
        </div>

        {/* One control row above everything it scopes, never inside a card. */}
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() =>
            setBasis(basis === "segmented" ? "rules_correct" : "segmented")
          }
        >
          {basis === "segmented" ? "As segmented" : "Rules correct"}
        </Button>
      </header>

      <div className="cul-netline mt-6 h-px w-full opacity-60" aria-hidden />

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <ChartFrame
          title="Rally length"
          n={lengths.n}
          nLabel="rallies"
          caption={`Durations ${describeBasis(basis)}. Bins are one second wide.`}
          claim={claimFor(data.claims, "rally_boundary_recall")}
          chart={<RallyLengthChart distribution={lengths} basis={basis} />}
          table={<RallyLengthTable distribution={lengths} basis={basis} />}
        />

        <ChartFrame
          title="Bounce placement"
          n={bounces.n}
          nLabel="bounces on the table"
          caption={
            `${bounces.n_excluded_off_table} bounces fell outside the playing `
            + "surface and are excluded rather than clamped: a clamped bounce is "
            + "a fabricated observation in an edge cell and it biases exactly the "
            + "splits this chart exists to show."
          }
          claim={claimFor(data.claims, "bounce_placement_rate")}
          chart={<BounceHeatmap heatmap={bounces} />}
          table={<BounceHeatmapTable heatmap={bounces} />}
        />

        <ChartFrame
          title="Median in-flight speed"
          n={data.in_flight_speed.n}
          nLabel="rallies"
          caption={
            "One value per rally: the median speed between consecutive "
            + "reconstructed positions. The median across an arc is weighted "
            + "toward its slow phases near the apex and the contacts, so this "
            + "is not peak stroke speed and is deliberately not named ball speed."
          }
          unvalidated={
            data.unvalidated.includes("in_flight_speed")
              ? "No ground truth exists for this quantity and no gate is seeded "
                + "for it. Speed cannot be labeled by eye the way a boundary or "
                + "a bounce can, so validating it would need an external "
                + "reference such as radar against self filmed footage. The raw "
                + "inter-frame speeds are worse than this: 8.8 percent exceed "
                + "40 m/s against a fastest recorded smash near 33, so the "
                + "median per rally is a noise suppression step and not a "
                + "measurement. Shipped by a recorded decision, not because it "
                + "passed anything."
              : undefined
          }
          chart={
            <DistributionChart
              distribution={data.in_flight_speed}
              axisUnit="m/s"
              itemLabel="rallies"
            />
          }
          table={
            <DistributionTable
              distribution={data.in_flight_speed}
              axisUnit="m/s"
              header="Median speed"
            />
          }
        />
      </div>

      {/* Stroke splits have no chart because there are no strokes. A card with
          an empty chart in it would read as a rendering failure; this reads as
          what it is. */}
      <Card tone="pending" className="mt-6" pad="md">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="cul-slug text-ink-muted">Forehand and backhand</h2>
          <span className="font-mono text-xs tabular-nums text-ink-faint">
            n = {data.stroke_split.n} strokes
          </span>
        </div>
        <p className="mt-3 max-w-2xl text-[11px] leading-relaxed text-ink-muted">
          The stroke classifier is not built, so there is nothing to split. The
          gate below is separate: even once strokes exist, the split stays
          unqualified until 200 labeled strokes measure how often the side is
          right. Two different kinds of missing, shown as two different things.
        </p>
        {strokeClaim && (
          <div className="mt-4 max-w-sm">
            <ClaimCard claim={strokeClaim} />
          </div>
        )}
      </Card>
    </PageShell>
  );
}
