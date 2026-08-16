"use client";

/**
 * `/dashboard/players/[id]`. One player, hero first.
 *
 * The structure a comparable product fills with generated description,
 * strengths and form scores, filled instead with what this system actually
 * holds: the cited portrait, the counts, and the gated claim that says what
 * a player profile will carry once 200 labeled strokes exist to measure it.
 * Hard rule 2 bans the rest by name, and the absence is the argument.
 *
 * The portrait is hotlinked from the cited source and graded in the
 * compositor; the name renders in the display voice because a hero plate is
 * a display moment, the same reasoning as the match page's title plate.
 */

import { use, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, ExternalLink } from "lucide-react";

import { ClaimCard } from "@/components/Claim";
import { MatchCard } from "@/components/MatchCard";
import { PlayerHeroCard } from "@/components/PlayerHeroCard";
import { SignIn } from "@/components/SignIn";
import {
  AmbientBackdrop,
  Button,
  Card,
  PageShell,
  SectionHeading,
} from "@/components/ui";
import { ApiError, api, type PlayerDetail } from "@/lib/api";
import { useSession } from "@/lib/useSession";
import type { Claim } from "@/lib/claim";

export default function PlayerDetailPage(
  props: PageProps<"/dashboard/players/[id]">,
) {
  const { id } = use(props.params);
  const { session, ready, configured } = useSession();
  const [detail, setDetail] = useState<PlayerDetail | null>(null);
  const [strokeClaim, setStrokeClaim] = useState<Claim | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!session) return;
    try {
      const [loaded, headline] = await Promise.all([
        api.getPlayer(id),
        api.headlineClaims(),
      ]);
      setDetail(loaded);
      setStrokeClaim(
        headline.find((c) => c.metric === "stroke_side_accuracy") ?? null,
      );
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
  if (!session) return <SignIn title="Sign in to see this player" />;

  if (error) {
    return (
      <PageShell className="max-w-3xl">
        <Card tone="alarm" className="text-sm text-alarm">
          {error}
        </Card>
        <Button asChild variant="ghost" size="sm" className="mt-4">
          <Link href="/dashboard/players">Back to players</Link>
        </Button>
      </PageShell>
    );
  }

  if (!detail) return <div className="px-6 py-24" />;

  const { player, matches } = detail;

  return (
    <PageShell>
      {/* An arrival surface: the hero plate is the point, so the backdrop
          runs at full strength. */}
      <AmbientBackdrop strength="full" />

      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link href="/dashboard/players">
          <ArrowLeft className="size-4" aria-hidden />
          Players
        </Link>
      </Button>

      <section className="mt-6 grid items-end gap-8 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        <PlayerHeroCard player={player} />

        <div className="min-w-0 pb-2">
          <p className="cul-slug text-accent">Player</p>
          <h1 className="font-display mt-2 text-6xl uppercase leading-none tracking-[0.03em] sm:text-7xl">
            {player.full_name}
          </h1>
          <p className="mt-4 font-mono text-sm tabular-nums text-ink-muted">
            {player.handedness ?? "handedness unknown"} · {player.match_count}{" "}
            {player.match_count === 1 ? "match" : "matches"} in this corpus
            {player.ittf_id ? ` · ITTF ${player.ittf_id}` : ""}
          </p>
          {player.portrait_source_url && player.portrait_source_label && (
            <a
              href={player.portrait_source_url}
              target="_blank"
              rel="noreferrer"
              className="mt-2 inline-flex max-w-full items-center gap-1.5 text-[11px] text-ink-faint transition-colors hover:text-ink"
            >
              <span className="truncate">
                portrait: {player.portrait_source_label}
              </span>
              <ExternalLink className="size-3 shrink-0" aria-hidden />
            </a>
          )}

          {/* Where a comparable product renders a generated scouting report,
              this renders the gate. Once strokes exist and 200 labels
              measure how often the side is right, per player splits appear
              here; until then the honest state is the counter. */}
          {strokeClaim && (
            <div className="mt-6 max-w-sm">
              <ClaimCard claim={strokeClaim} />
            </div>
          )}
        </div>
      </section>

      <div className="cul-netline mt-10 h-px w-full opacity-60" aria-hidden />

      <section className="mt-6">
        <SectionHeading
          title="Matches"
          note="The broadcasts whose source titles name this player. Counts, never rates."
        />
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {matches.map((match) => (
            <MatchCard key={match.id} match={match} />
          ))}
        </div>
      </section>
    </PageShell>
  );
}
