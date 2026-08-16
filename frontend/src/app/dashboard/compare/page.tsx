"use client";

/**
 * `/dashboard/compare`. Two matches side by side, under the same gating.
 *
 * **This is the surface that replaces a matchup recommendation, and the
 * replacement is the point.** Hard rule 2 bans player similarity and composite
 * indices by name, so there is no score here that ranks one side against the
 * other. What there is instead: the same distributions, computed the same way,
 * shown at the same scale, with the same claims attached. A reader draws the
 * comparison; the product does not assert one.
 *
 * Matches rather than players as the unit, because every measured quantity is
 * per match. The identity header shows who the source title names, portraits
 * cited the same way the players page cites them; it identifies, it does not
 * rank.
 */

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

import { ClaimCard } from "@/components/Claim";
import { SignIn } from "@/components/SignIn";
import {
  AmbientBackdrop,
  Card,
  EmptyState,
  PageShell,
  SectionHeading,
} from "@/components/ui";
import {
  ApiError,
  api,
  type Match,
  type MatchAnalytics,
  type PlayerInMatch,
} from "@/lib/api";
import { useSession } from "@/lib/useSession";
import { formatDuration } from "@/lib/rally";

function Picker({
  label,
  matches,
  value,
  onChange,
}: {
  label: string;
  matches: Match[];
  value: string | null;
  onChange: (id: string) => void;
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="cul-slug text-ink-faint">
        {label}
      </span>
      <select
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value)}
        className="rounded-control border border-line-strong bg-surface-2 px-3 py-2 text-sm"
      >
        <option value="">Choose a match</option>
        {matches.map((match) => (
          <option key={match.id} value={match.id}>
            {match.title}
          </option>
        ))}
      </select>
    </label>
  );
}

/** One side of a match's ' vs ': stacked portraits and names. `reverse`
 *  mirrors the layout so the two sides face each other across the card. */
function SidePlayers({
  players,
  reverse = false,
}: {
  players: PlayerInMatch[];
  reverse?: boolean;
}) {
  return (
    <div
      className={`flex min-w-0 items-center gap-2.5 ${reverse ? "flex-row-reverse text-right" : ""}`}
    >
      <div className={`flex shrink-0 ${reverse ? "flex-row-reverse" : ""}`}>
        {players.map((player, index) => (
          <span
            key={player.id}
            className={`cul-portrait-ground relative grid size-10 place-items-center overflow-hidden rounded-full ring-1 ring-line-strong ${index > 0 ? (reverse ? "-mr-2" : "-ml-2") : ""}`}
          >
            <span className="text-[10px] font-medium text-ink-faint">
              {player.full_name
                .split(/\s+/)
                .slice(0, 2)
                .map((word) => word[0])
                .join("")}
            </span>
            {player.portrait_thumb_url && (
              <img
                src={player.portrait_thumb_url}
                alt=""
                loading="lazy"
                referrerPolicy="no-referrer"
                className="absolute inset-0 size-full object-cover object-top"
                onError={(event) => {
                  event.currentTarget.style.display = "none";
                }}
              />
            )}
          </span>
        ))}
      </div>
      <div className="min-w-0">
        {players.map((player) => (
          <p
            key={player.id}
            className="truncate text-xs font-medium tracking-tight"
          >
            {player.full_name}
          </p>
        ))}
      </div>
    </div>
  );
}

function Side({
  match,
  analytics,
}: {
  match: Match | undefined;
  analytics: MatchAnalytics | null;
}) {
  if (!match || !analytics) {
    return (
      <EmptyState
        title="Choose a match"
        reason="Each side draws the same quantities from one match's analytics. Nothing renders here until you pick one, because there is nothing to stand in for it."
      />
    );
  }

  const rows: [string, string][] = [
    ["Rallies", `${analytics.rally_length.n}`],
    [
      "Median rally",
      formatDuration(analytics.rally_length.p50),
    ],
    ["95th percentile", formatDuration(analytics.rally_length.p95)],
    ["Longest", formatDuration(analytics.rally_length.maximum)],
    ["Bounces on the table", `${analytics.bounce_placement.n}`],
    [
      "Bounces excluded off table",
      `${analytics.bounce_placement.n_excluded_off_table}`,
    ],
    ["Strokes", `${analytics.stroke_split.n}`],
  ];

  const sideOne = match.players.filter((p) => p.title_side === 1);
  const sideTwo = match.players.filter((p) => p.title_side === 2);

  return (
    <Card>
      {/* Who the source title names, portraits cited like the players page.
          An identity, never a ranking: both sides render identically. */}
      {sideOne.length > 0 && sideTwo.length > 0 && (
        <div className="mb-4 flex items-center justify-between gap-3 border-b border-line pb-4">
          <SidePlayers players={sideOne} />
          <span className="cul-slug shrink-0 text-ink-faint">vs</span>
          <SidePlayers players={sideTwo} reverse />
        </div>
      )}
      <h2 className="font-medium tracking-tight">{match.title}</h2>
      <Link
        href={`/dashboard/matches/${match.id}/analytics`}
        className="mt-0.5 inline-block text-[11px] text-ink-muted hover:text-ink "
      >
        Full analytics
      </Link>

      <dl className="mt-4 divide-y divide-line">
        {rows.map(([term, value]) => (
          <div key={term} className="flex justify-between gap-3 py-2">
            <dt className="text-sm text-ink-muted">{term}</dt>
            <dd className="font-mono text-sm tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

export default function ComparePage() {
  const { session, ready, configured } = useSession();
  const [matches, setMatches] = useState<Match[]>([]);
  const [leftId, setLeftId] = useState<string | null>(null);
  const [rightId, setRightId] = useState<string | null>(null);
  const [left, setLeft] = useState<MatchAnalytics | null>(null);
  const [right, setRight] = useState<MatchAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!session) return;
    const timer = setTimeout(() => {
      api
        .listMatches()
        .then(setMatches)
        .catch((caught) =>
          setError(caught instanceof ApiError ? caught.message : String(caught)),
        );
    }, 0);
    return () => clearTimeout(timer);
  }, [session]);

  const pick = useCallback(
    async (id: string, side: "left" | "right") => {
      const setId = side === "left" ? setLeftId : setRightId;
      const setData = side === "left" ? setLeft : setRight;
      setId(id || null);
      if (!id) {
        setData(null);
        return;
      }
      try {
        setData(await api.getMatchAnalytics(id));
      } catch (caught) {
        setError(caught instanceof ApiError ? caught.message : String(caught));
      }
    },
    [],
  );

  if (!configured) {
    return (
      <PageShell className="max-w-md text-sm text-ink-muted">
        Supabase is not configured.
      </PageShell>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to compare" />;

  // The claims are read from whichever side is loaded. They describe the
  // pipeline rather than either match, so showing them once is correct and
  // showing them twice would imply they differ.
  const claims = (left ?? right)?.claims ?? [];

  return (
    <PageShell>
      <AmbientBackdrop strength="dim" />
      <header>
        <p className="cul-slug text-accent">Side by side</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">Compare</h1>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-muted">
          The same quantities, computed the same way, at the same scale. There
          is no similarity score and no composite index here: those are model
          inference rendered as measurement, and this project does not ship
          them. The comparison is yours to draw.
        </p>
      </header>

      <div className="cul-netline mt-6 h-px w-full opacity-60" aria-hidden />

      {error && (
        <Card tone="alarm" className="mt-6 text-sm text-alarm">
          {error}
        </Card>
      )}

      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <Picker
          label="Left"
          matches={matches}
          value={leftId}
          onChange={(id) => void pick(id, "left")}
        />
        <Picker
          label="Right"
          matches={matches}
          value={rightId}
          onChange={(id) => void pick(id, "right")}
        />
      </div>

      <div className="mt-6 grid gap-6 sm:grid-cols-2">
        <Side match={matches.find((m) => m.id === leftId)} analytics={left} />
        <Side match={matches.find((m) => m.id === rightId)} analytics={right} />
      </div>

      {claims.length > 0 && (
        <section className="mt-10">
          <SectionHeading
            title="How much to trust either side"
            note="These describe the pipeline, not one match, so they apply equally to both columns. A difference between the columns smaller than the interval below is not a difference."
          />
          <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {claims.map((claim) => (
              <ClaimCard key={claim.metric} claim={claim} />
            ))}
          </div>
        </section>
      )}
    </PageShell>
  );
}
