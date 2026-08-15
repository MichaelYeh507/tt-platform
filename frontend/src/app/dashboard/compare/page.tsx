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
 * Matches rather than players, because the corpus names no players. See
 * `/dashboard/players`.
 */

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

import { ClaimCard } from "@/components/Claim";
import { SignIn } from "@/components/SignIn";
import {
  ApiError,
  api,
  type Match,
  type MatchAnalytics,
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
      <span className="text-[11px] uppercase tracking-wide text-zinc-400">
        {label}
      </span>
      <select
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value)}
        className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm dark:border-zinc-800 dark:bg-zinc-900"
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

function Side({
  match,
  analytics,
}: {
  match: Match | undefined;
  analytics: MatchAnalytics | null;
}) {
  if (!match || !analytics) {
    return (
      <div className="rounded-xl border border-dashed border-zinc-200 p-8 text-center text-sm text-zinc-500 dark:border-zinc-800">
        Choose a match.
      </div>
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

  return (
    <div className="rounded-xl border border-zinc-200 p-5 dark:border-zinc-800">
      <h2 className="font-medium tracking-tight">{match.title}</h2>
      <Link
        href={`/dashboard/matches/${match.id}/analytics`}
        className="mt-0.5 inline-block text-[11px] text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100"
      >
        Full analytics
      </Link>

      <dl className="mt-4 divide-y divide-zinc-100 dark:divide-zinc-900">
        {rows.map(([term, value]) => (
          <div key={term} className="flex justify-between gap-3 py-2">
            <dt className="text-sm text-zinc-500">{term}</dt>
            <dd className="font-mono text-sm tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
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
      <div className="mx-auto max-w-md px-6 py-24 text-sm text-zinc-500">
        Supabase is not configured.
      </div>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to compare" />;

  // The claims are read from whichever side is loaded. They describe the
  // pipeline rather than either match, so showing them once is correct and
  // showing them twice would imply they differ.
  const claims = (left ?? right)?.claims ?? [];

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Compare</h1>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
          The same quantities, computed the same way, at the same scale. There
          is no similarity score and no composite index here: those are model
          inference rendered as measurement, and this project does not ship
          them. The comparison is yours to draw.
        </p>
      </header>

      {error && (
        <p className="mt-6 rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-400">
          {error}
        </p>
      )}

      <div className="mt-8 grid gap-4 sm:grid-cols-2">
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
          <h2 className="text-sm font-semibold tracking-tight">
            How much to trust either side
          </h2>
          <p className="mt-1 max-w-2xl text-[11px] leading-relaxed text-zinc-500">
            These describe the pipeline, not one match, so they apply equally to
            both columns. A difference between the columns smaller than the
            interval below is not a difference.
          </p>
          <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {claims.map((claim) => (
              <ClaimCard key={claim.metric} claim={claim} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
