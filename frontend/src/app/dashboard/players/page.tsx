"use client";

/**
 * `/dashboard/players`.
 *
 * The roster now holds rows: names derived from each source video's own title,
 * an owner approved provenance (the broadcast names its players; the title is
 * citable). Scoreboard inference stays declined, which is why handedness reads
 * unknown rather than guessed.
 *
 * **The empty state below is kept and stays deliberate rather than pending.**
 * A fresh corpus with no titles parsed yet lands there, and it explains why
 * nothing stands in for missing names: naming a player this project cannot
 * identify is the same failure as reporting a number it cannot support.
 */

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Users } from "lucide-react";

import { SignIn } from "@/components/SignIn";
import {
  AmbientBackdrop,
  Badge,
  Card,
  EmptyState,
  PageShell,
} from "@/components/ui";
import { ApiError, api, type Player } from "@/lib/api";
import { useSession } from "@/lib/useSession";

/** "FAN Zhendong" -> "FZ". The monogram fallback when no portrait exists. */
function initials(fullName: string): string {
  return fullName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() ?? "")
    .join("");
}

/**
 * One player, portrait first. The portrait is an image the cited source
 * serves, hotlinked and graded to the theme in the compositor; the citation
 * label travels under the name so a reader can see what the image claims to
 * be. A 'full' side is a headshot cutout composited over the house ground;
 * a 'left'/'right' side is a crop of a broadcast card, recorded by a human
 * who looked. Until the owner confirms the face against corpus footage the
 * card says candidate rather than pretending certainty.
 */
function PlayerCard({ player }: { player: Player }) {
  const side = player.portrait_side;
  const cutout = side === "full" || side === null;
  const objectPosition = side === "left" ? "22% 30%" : "78% 30%";
  return (
    <Link
      href={`/dashboard/players/${player.id}`}
      className="group block h-full"
    >
      <Card interactive pad="none" className="h-full overflow-hidden">
      <div className="cul-portrait-ground relative aspect-[4/5] w-full">
        <div className="absolute inset-0 grid place-items-center">
          <span className="font-display text-5xl uppercase tracking-[0.06em] text-ink-faint">
            {initials(player.full_name)}
          </span>
        </div>
        {player.portrait_thumb_url && (
          <img
            src={player.portrait_thumb_url}
            alt=""
            loading="lazy"
            referrerPolicy="no-referrer"
            className={
              cutout
                ? "cul-portrait absolute inset-0 size-full object-contain object-bottom px-3 pt-4"
                : "cul-portrait absolute inset-0 size-full object-cover"
            }
            style={cutout ? undefined : { objectPosition }}
            onError={(event) => {
              event.currentTarget.style.display = "none";
            }}
          />
        )}
        {player.portrait_thumb_url && !player.portrait_confirmed && (
          <span className="absolute right-2 top-2">
            <Badge size="sm">candidate</Badge>
          </span>
        )}
      </div>
      <div className="p-4">
        <h2 className="text-sm font-medium tracking-tight">
          {player.full_name}
        </h2>
        <p className="mt-1 font-mono text-xs tabular-nums text-ink-muted">
          {player.handedness ?? "handedness unknown"} · {player.match_count}{" "}
          {player.match_count === 1 ? "match" : "matches"}
        </p>
        {player.portrait_source_label && (
          <p
            className="mt-2 truncate text-[10px] leading-relaxed text-ink-faint"
            title={player.portrait_source_label}
          >
            portrait: {player.portrait_source_label}
          </p>
        )}
      </div>
      </Card>
    </Link>
  );
}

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
      <PageShell className="max-w-md text-sm text-ink-muted">
        Supabase is not configured.
      </PageShell>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to see players" />;
  if (players === null) return <div className="px-6 py-24" />;

  return (
    <PageShell>
      {/* An arrival surface whose content is, deliberately, an absence. The
          backdrop runs at full strength so the empty state reads as staged
          rather than as a page that failed to load. */}
      <AmbientBackdrop strength="full" />
      <header>
        <p className="cul-slug text-accent">Corpus roster</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">Players</h1>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-muted">
          Per player aggregates across matches, gated the same way every other
          rate on this site is.
        </p>
      </header>

      <div className="cul-netline mt-6 h-px w-full opacity-60" aria-hidden />

      {error && (
        <Card tone="alarm" className="mt-6 text-sm text-alarm">
          {error}
        </Card>
      )}

      {players.length === 0 ? (
        <EmptyState
          className="mt-6"
          icon={Users}
          title="No players are recorded"
          reason={
            <>
              <span className="block">
                This is deliberate and not a gap waiting to be filled. The
                corpus is TTHQ broadcast footage, and TTHQ publishes video
                identifiers rather than fixtures, so nothing in it names who is
                playing. The four matches were derived from the manifest key
                that recorded where each clip came from, and their player
                fields were left empty.
              </span>
              <span className="mt-3 block">
                Filling them from a broadcast would mean reading names off a
                scoreboard and asserting them as data. That is the same failure
                as publishing a rate with no denominator, one level down in the
                stack, so the page stays empty until a source of truth exists.
              </span>
            </>
          }
        />
      ) : (
        <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
          {players.map((player) => (
            <PlayerCard key={player.id} player={player} />
          ))}
        </div>
      )}
    </PageShell>
  );
}
