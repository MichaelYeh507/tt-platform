"use client";

/**
 * Rally spans laid out along one video's frame axis.
 *
 * One track per video, never one track for the match. Two cuts of a broadcast
 * both start at frame 0, so a shared axis would place unrelated instants above
 * each other and invite reading a gap in one as a gap in the other.
 *
 * Rallies cover roughly 11 percent of broadcast footage, measured, so most of
 * this bar is correctly empty. That is what the footage is, not a rendering
 * failure, and the caption says so rather than leaving a reader to wonder.
 */

import { cn } from "@/lib/cn";
import type { Rally, VideoInMatch } from "@/lib/api";

export function RallyTimeline({
  video,
  rallies,
  selected,
  onSelect,
}: {
  video: VideoInMatch;
  rallies: Rally[];
  selected: Rally | null;
  onSelect: (rally: Rally) => void;
}) {
  const total = video.frame_count ?? 0;
  if (total <= 0) {
    return (
      <p className="text-xs text-ink-muted">
        {video.source_ref} has no frame count recorded, so its rallies cannot be
        placed on an axis.
      </p>
    );
  }

  const covered = rallies.reduce(
    (sum, r) => sum + (r.end_frame - r.start_frame),
    0,
  );

  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="font-mono text-xs">
          {video.source_ref}
          {video.is_range_cut && (
            // Its frame 0 is not the source's frame 0. Worth saying on the axis
            // itself, because the axis is the thing that would mislead.
            <span className="ml-2 rounded bg-fill px-1.5 py-0.5 text-[10px] font-normal text-ink-muted ">
              range cut, own frame 0
            </span>
          )}
        </h3>
        <span className="font-mono text-[11px] tabular-nums text-ink-muted">
          {rallies.length} rallies · {total.toLocaleString()} frames
        </span>
      </div>

      <div className="relative mt-2 h-8 overflow-hidden rounded-control bg-fill">
        {rallies.map((rally) => {
          const left = (rally.start_frame / total) * 100;
          const width = ((rally.end_frame - rally.start_frame) / total) * 100;
          const isSelected = selected?.id === rally.id;
          return (
            <button
              key={rally.id}
              type="button"
              onClick={() => onSelect(rally)}
              title={`${rally.start_frame} to ${rally.end_frame}`}
              aria-label={`Rally at frame ${rally.start_frame}`}
              className={cn(
                "absolute top-0 h-full transition-colors",
                isSelected
                  ? "bg-accent shadow-[0_0_10px_-1px_var(--accent)]"
                  : "bg-line-strong hover:bg-ink-faint",
              )}
              style={{
                left: `${left}%`,
                // Sub-pixel spans vanish at 30,000 frames wide. A floor keeps a
                // short rally clickable rather than silently unreachable.
                width: `max(${width}%, 2px)`,
              }}
            />
          );
        })}
      </div>

      <p className="mt-1.5 text-[11px] text-ink-muted">
        {((covered / total) * 100).toFixed(1)} percent of this video is inside a
        produced rally. Broadcast footage measures about 10.7 percent rally, so
        an empty looking bar is the footage rather than a gap.
      </p>
    </div>
  );
}
