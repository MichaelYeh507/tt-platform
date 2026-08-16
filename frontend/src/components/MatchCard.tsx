/**
 * One broadcast as a card, shared by the matches index and the player pages
 * so a match looks like one thing everywhere it appears.
 *
 * The image is the broadcast's own card, hotlinked from the source video's
 * host. Nothing is stored or committed: the URL is computed from
 * videos.source_url, the same provenance the title came from. The slug
 * ground beneath is the designed fallback, shown when there is no source
 * thumbnail or the host stops serving it.
 *
 * The counts are counts. Nothing here divides one by another, because that
 * would be a rate and a rate needs a denominator, an interval and a gate.
 */

import Link from "next/link";
import { Film, Layers, MapPin, Spline } from "lucide-react";

import { Card } from "@/components/ui";
import type { Match } from "@/lib/api";

function CountStat({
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
      <Icon className="size-3.5 text-ink-faint" aria-hidden />
      <span className="font-mono text-sm tabular-nums">{value}</span>
      <span className="text-xs text-ink-muted">{label}</span>
    </div>
  );
}

export function MatchCard({ match }: { match: Match }) {
  return (
    <Link href={`/dashboard/matches/${match.id}`} className="group block h-full">
      <Card interactive pad="none" className="h-full overflow-hidden">
        <div className="relative aspect-video w-full bg-fill">
          <div className="absolute inset-0 grid place-items-center">
            <span className="cul-slug text-ink-faint">
              {match.event_name ?? "no source card"}
            </span>
          </div>
          {match.thumbnail_url && (
            <img
              src={match.thumbnail_url}
              alt=""
              loading="lazy"
              referrerPolicy="no-referrer"
              className="absolute inset-0 size-full object-cover"
              onError={(event) => {
                event.currentTarget.style.display = "none";
              }}
            />
          )}
        </div>

        <div className="flex flex-1 flex-col gap-4 p-5">
          <div>
            <h2 className="font-medium tracking-tight">{match.title}</h2>
            {/* played_on stays null across the corpus. TTHQ publishes video
                ids, not fixtures, so nothing stands in for it. */}
            <p className="mt-1 text-xs text-ink-muted">
              {match.event_name ?? "no event recorded"}
              {match.played_on ? ` · ${match.played_on}` : ""}
            </p>
          </div>

          <div className="mt-auto flex flex-wrap gap-x-4 gap-y-2">
            <CountStat icon={Film} value={match.video_count} label="videos" />
            <CountStat icon={Layers} value={match.rally_count} label="rallies" />
            <CountStat icon={MapPin} value={match.bounce_count} label="bounces" />
            <CountStat icon={Spline} value={match.trajectory_count} label="3D" />
          </div>
        </div>
      </Card>
    </Link>
  );
}
