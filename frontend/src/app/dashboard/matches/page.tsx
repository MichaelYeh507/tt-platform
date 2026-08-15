"use client";

/**
 * `/dashboard/matches`. One card per broadcast.
 *
 * A match is one `manifest_key`, so the range cuts of a source group under the
 * broadcast they came from rather than appearing as separate matches. The four
 * that exist were derived by `scripts/link_matches.py`.
 *
 * The counts here are counts. Nothing on this page divides one by another,
 * because that would be a rate and a rate needs a denominator, an interval and
 * a gate. `/dashboard/evidence` is where those live.
 */

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Film, Layers, MapPin, Spline } from "lucide-react";

import { SignIn } from "@/components/SignIn";
import { ApiError, api, type Match } from "@/lib/api";
import { useSession } from "@/lib/useSession";

function Stat({
  icon: Icon,
  value,
  label,
}: {
  icon: typeof Film;
  value: number;
  label: string;
}) {
  return (
    <div className="flex items-center gap-1.5">
      <Icon className="size-3.5 text-zinc-400" aria-hidden />
      <span className="font-mono text-sm tabular-nums">{value}</span>
      <span className="text-xs text-zinc-500">{label}</span>
    </div>
  );
}

function MatchCard({ match }: { match: Match }) {
  return (
    <Link
      href={`/dashboard/matches/${match.id}`}
      className="group flex flex-col gap-4 rounded-xl border border-zinc-200 bg-white p-5 transition-colors hover:border-zinc-300 dark:border-zinc-800 dark:bg-zinc-950 dark:hover:border-zinc-700"
    >
      <div>
        <h2 className="font-medium tracking-tight">{match.title}</h2>
        {/* event_name and played_on are null across the corpus. TTHQ publishes
            video ids, not fixtures, so nothing stands in for them. */}
        <p className="mt-1 text-xs text-zinc-500">
          {match.event_name ?? "no event recorded"}
          {match.played_on ? ` · ${match.played_on}` : ""}
        </p>
      </div>

      <div className="flex flex-wrap gap-x-4 gap-y-2">
        <Stat icon={Film} value={match.video_count} label="videos" />
        <Stat icon={Layers} value={match.rally_count} label="rallies" />
        <Stat icon={MapPin} value={match.bounce_count} label="bounces" />
        <Stat icon={Spline} value={match.trajectory_count} label="3D" />
      </div>
    </Link>
  );
}

export default function MatchesPage() {
  const { session, ready, configured } = useSession();
  const [matches, setMatches] = useState<Match[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!session) return;
    try {
      setMatches(await api.listMatches());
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

  if (!ready && !session) return <div className="px-6 py-24" />;

  if (!session) {
    return (
      <SignIn
        title="Sign in to see matches"
        note="Footage and everything derived from it is owner scoped, so this asks who you are before showing you anything."
      />
    );
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Matches</h1>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
          One card per broadcast. A source and the range cuts taken from it are
          the same match, grouped by the manifest key that recorded where the
          footage came from.
        </p>
      </header>

      {error && (
        <p className="mt-6 rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-400">
          {error}
        </p>
      )}

      <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {matches.map((match) => (
          <MatchCard key={match.id} match={match} />
        ))}
      </div>

      {!error && matches.length === 0 && (
        <p className="mt-8 rounded-xl border border-dashed border-zinc-200 px-4 py-10 text-center text-sm text-zinc-500 dark:border-zinc-800">
          No matches are visible to this account. If the corpus is fetched, run
          <code className="mx-1 font-mono text-xs">
            python scripts/link_matches.py
          </code>
          to group the videos into matches.
        </p>
      )}
    </div>
  );
}
