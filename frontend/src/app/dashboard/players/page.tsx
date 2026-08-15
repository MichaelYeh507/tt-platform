"use client";

/**
 * `/dashboard/players`.
 *
 * **The empty state is the content here, and it is deliberate rather than
 * pending.** `players` holds no rows and `matches.player_near` and `player_far`
 * are null across the corpus, because TTHQ publishes video ids and not
 * fixtures. `scripts/link_matches.py` left them empty rather than furnishing a
 * plausible looking scoreboard, on the same reasoning that governs every rate
 * on this site: naming a player this project cannot identify is the same
 * failure as reporting a number it cannot support.
 *
 * So this page explains, rather than showing a spinner that never resolves or a
 * blank panel that reads as broken.
 */

import { useCallback, useEffect, useState } from "react";
import { Users } from "lucide-react";

import { SignIn } from "@/components/SignIn";
import { ApiError, api, type Player } from "@/lib/api";
import { useSession } from "@/lib/useSession";

export default function PlayersPage() {
  const { session, ready, configured } = useSession();
  const [players, setPlayers] = useState<Player[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!session) return;
    try {
      setPlayers(await api.listPlayers());
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : String(caught));
    }
  }, [session]);

  useEffect(() => {
    const timer = setTimeout(() => void load(), 0);
    return () => clearTimeout(timer);
  }, [load]);

  if (!configured) {
    return (
      <div className="mx-auto max-w-md px-6 py-24 text-sm text-zinc-500">
        Supabase is not configured.
      </div>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to see players" />;
  if (players === null) return <div className="px-6 py-24" />;

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Players</h1>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
          Per player aggregates across matches, gated the same way every other
          rate on this site is.
        </p>
      </header>

      {error && (
        <p className="mt-6 rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-400">
          {error}
        </p>
      )}

      {players.length === 0 ? (
        <div className="mt-8 rounded-xl border border-dashed border-zinc-200 p-8 dark:border-zinc-800">
          <Users className="size-5 text-zinc-400" aria-hidden />
          <h2 className="mt-3 text-sm font-medium">No players are recorded</h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
            This is deliberate and not a gap waiting to be filled. The corpus is
            TTHQ broadcast footage, and TTHQ publishes video identifiers rather
            than fixtures, so nothing in it names who is playing. The four
            matches were derived from the manifest key that recorded where each
            clip came from, and their player fields were left empty.
          </p>
          <p className="mt-3 max-w-2xl text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
            Filling them from a broadcast would mean reading names off a
            scoreboard and asserting them as data. That is the same failure as
            publishing a rate with no denominator, one level down in the stack,
            so the page stays empty until a source of truth exists.
          </p>
        </div>
      ) : (
        <ul className="mt-8 divide-y divide-zinc-100 rounded-xl border border-zinc-200 dark:divide-zinc-900 dark:border-zinc-800">
          {players.map((player) => (
            <li
              key={player.id}
              className="flex items-baseline justify-between px-4 py-3"
            >
              <span className="text-sm font-medium">{player.full_name}</span>
              <span className="font-mono text-xs tabular-nums text-zinc-500">
                {player.handedness ?? "handedness unknown"} ·{" "}
                {player.match_count} matches
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
