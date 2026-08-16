"use client";

/**
 * The table seen from above, with this match's detected bounce placements.
 *
 * Ported from the approved "Under the Lights" canvas comp, fed by the real
 * placements the trajectory payload carries rather than the comp's inlined
 * rows. Everything here is a count or a position; nothing is divided.
 * Off-table contacts are counted in the caption and not drawn, the same
 * exclusion rule the analytics heatmap holds: a mark on the table asserts
 * the ball hit the table. The placements are model output with no ground
 * truth behind them (`bounce_placement_rate` is gated at 0 of 150), which
 * the caption's wording keeps as "detected", never "actual".
 */

import { useMemo } from "react";

import type { TrajectorySet } from "@/lib/api";

export function BounceMapPanel({
  set,
  focusRallyId = null,
  bare = false,
}: {
  set: TrajectorySet;
  /** Bounces of this rally draw brighter; the rest stay as context. */
  focusRallyId?: string | null;
  /**
   * V3 rail layout: full width map with the counts as a caption below, no
   * header of its own because the hosting card provides one.
   */
  bare?: boolean;
}) {
  const { marks, offTable } = useMemo(() => {
    const halfL = set.table_length_m / 2;
    const halfW = set.table_width_m / 2;
    const marks: { x: number; y: number; mine: boolean }[] = [];
    let offTable = 0;
    for (const trajectory of set.trajectories) {
      for (const bounce of trajectory.bounces ?? []) {
        if (bounce.x === null || bounce.y === null) continue;
        if (Math.abs(bounce.x) > halfL || Math.abs(bounce.y) > halfW) {
          offTable += 1;
          continue;
        }
        marks.push({
          x: bounce.x,
          y: bounce.y,
          mine: focusRallyId !== null && trajectory.rally_id === focusRallyId,
        });
      }
    }
    return { marks, offTable };
  }, [set, focusRallyId]);

  const halfL = set.table_length_m / 2;
  const halfW = set.table_width_m / 2;

  return (
    <div className="pointer-events-none flex flex-col gap-2">
      {!bare && (
        <div className="flex items-baseline justify-between gap-4">
          <span className="cul-slug text-ink-muted">Detected bounces</span>
          <span className="cul-slug text-ink-faint">
            {marks.length} on table · {offTable} off, excluded
          </span>
        </div>
      )}
      <svg viewBox="0 0 100 60" className={bare ? "w-full" : "w-56"} role="img" aria-label="Bounce placements on the table">
        <rect
          x="8"
          y="6"
          width="84"
          height="48"
          rx="2"
          fill="color-mix(in oklab, var(--accent) 12%, transparent)"
          stroke="var(--line-strong)"
          strokeWidth="0.8"
        />
        {/* The net. */}
        <line
          x1="50"
          y1="3"
          x2="50"
          y2="57"
          stroke="var(--ink-faint)"
          strokeWidth="0.8"
          strokeDasharray="2 2"
        />
        {/* The centre line. */}
        <line
          x1="8"
          y1="30"
          x2="92"
          y2="30"
          stroke="var(--line)"
          strokeWidth="0.5"
        />
        {marks.map((mark, i) => {
          // Table x along the map's width, y positive-left drawn upward,
          // the same convention the calibration module documents.
          const px = 50 + (mark.x / halfL) * 42;
          const py = 30 - (mark.y / halfW) * 24;
          return (
            <circle
              key={i}
              cx={px}
              cy={py}
              r={mark.mine ? 2.2 : 1.4}
              fill={
                mark.mine
                  ? "var(--caution)"
                  : "color-mix(in oklab, var(--caution) 45%, transparent)"
              }
            />
          );
        })}
      </svg>
      {bare && (
        <div className="flex justify-between">
          <span className="cul-slug text-ink-faint">{marks.length} on table</span>
          <span className="cul-slug text-ink-faint">
            {offTable} off table, excluded not clamped
          </span>
        </div>
      )}
    </div>
  );
}
