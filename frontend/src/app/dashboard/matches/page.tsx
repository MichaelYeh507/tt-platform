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

import { MatchCard } from "@/components/MatchCard";
import { SignIn } from "@/components/SignIn";
import { AmbientBackdrop, Card, EmptyState, PageShell } from "@/components/ui";
import { ApiError, api, type Match } from "@/lib/api";
import { useSession } from "@/lib/useSession";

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
      <PageShell className="max-w-md text-sm text-ink-muted">
        Supabase is not configured. Set NEXT_PUBLIC_SUPABASE_URL and
        NEXT_PUBLIC_SUPABASE_ANON_KEY in frontend/.env.local.
      </PageShell>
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
    <PageShell>
      {/* An arrival surface, so the backdrop runs at full strength. Data
          dense pages take strength="dim" or none at all. */}
      <AmbientBackdrop strength="full" />
      <header>
        <p className="cul-slug text-accent">Broadcasts</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">Matches</h1>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-muted">
          One card per broadcast. A source and the range cuts taken from it are
          the same match, grouped by the manifest key that recorded where the
          footage came from.
        </p>
      </header>

      <div className="cul-netline mt-6 h-px w-full opacity-60" aria-hidden />

      {error && (
        <Card tone="alarm" className="mt-6 text-sm text-alarm">
          {error}
        </Card>
      )}

      <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {matches.map((match) => (
          <MatchCard key={match.id} match={match} />
        ))}
      </div>

      {!error && matches.length === 0 && (
        <EmptyState
          className="mt-6"
          title="No matches are visible to this account"
          reason={
            <>
              If the corpus is fetched, run
              <code className="mx-1 font-mono">
                python scripts/link_matches.py
              </code>
              to group the videos into matches.
            </>
          }
        />
      )}
    </PageShell>
  );
}
