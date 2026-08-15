"use client";

/**
 * Where bounces landed, drawn on the table rather than on axes.
 *
 * Inline SVG rather than Recharts, deliberately. This is a spatial diagram of a
 * 2.74 by 1.525 m surface with a net down the middle, and its aspect ratio is
 * physical rather than chosen. A generic charting grid would have to be
 * distorted into the same shape and would still not know where the net is.
 *
 * Sequential single hue, light to dark with count. The ramp was verified
 * monotonic in relative luminance rather than assumed, and the dark mode steps
 * are chosen for the dark surface rather than flipped from the light ones.
 *
 * **An empty cell is not the palest step of the ramp.** It is the empty token
 * plus a hairline, because a cell with zero bounces and a cell with one must not
 * look like neighbours on a continuous scale.
 */

import { useId, useState } from "react";

import type { Heatmap } from "@/lib/api";

const RAMP = [
  "var(--viz-seq-1)",
  "var(--viz-seq-2)",
  "var(--viz-seq-3)",
  "var(--viz-seq-4)",
  "var(--viz-seq-5)",
  "var(--viz-seq-6)",
  "var(--viz-seq-7)",
];

function stepFor(count: number, max: number): string | null {
  if (count === 0) return null;
  if (max <= 0) return null;
  const index = Math.min(
    RAMP.length - 1,
    Math.floor(((count - 1) / Math.max(1, max)) * RAMP.length),
  );
  return RAMP[index];
}

export function BounceHeatmap({ heatmap }: { heatmap: Heatmap }) {
  const [hover, setHover] = useState<{ ix: number; iy: number } | null>(null);
  const titleId = useId();

  const { grid_x: gx, grid_y: gy, table_length_m: L, table_width_m: W } = heatmap;

  // Draw in metres and let the viewBox scale it, so the rendered shape is the
  // table's real aspect ratio and not a layout accident.
  const pad = 0.12;
  const cellW = L / gx;
  const cellH = W / gy;

  const hovered = hover
    ? heatmap.cells.find((c) => c.ix === hover.ix && c.iy === hover.iy)
    : null;

  return (
    <div>
      <svg
        viewBox={`${-pad} ${-pad} ${L + pad * 2} ${W + pad * 2}`}
        className="w-full"
        role="img"
        aria-labelledby={titleId}
      >
        <title id={titleId}>
          Bounce placement on the table, {heatmap.n} bounces across {gx} by {gy}{" "}
          cells
        </title>

        {heatmap.cells.map((cell) => {
          const fill = stepFor(cell.count, heatmap.max_cell);
          const isHover = hover?.ix === cell.ix && hover?.iy === cell.iy;
          return (
            <rect
              key={`${cell.ix}-${cell.iy}`}
              x={cell.ix * cellW}
              y={cell.iy * cellH}
              // A 2px surface gap between fills, expressed in metres at this
              // scale. Not a border around each mark.
              width={cellW - 0.012}
              height={cellH - 0.012}
              rx={0.02}
              fill={fill ?? "var(--viz-empty)"}
              stroke={isHover ? "var(--viz-axis)" : "none"}
              strokeWidth={0.012}
              onMouseEnter={() => setHover({ ix: cell.ix, iy: cell.iy })}
              onMouseLeave={() => setHover(null)}
              style={{ cursor: "pointer" }}
            />
          );
        })}

        {/* The net, at x = 0 in the centred frame, which is the midpoint here. */}
        <line
          x1={L / 2}
          y1={-0.04}
          x2={L / 2}
          y2={W + 0.04}
          stroke="var(--viz-axis)"
          strokeWidth={0.018}
        />
        {/* The table edge, a hairline rather than a heavy frame. */}
        <rect
          x={0}
          y={0}
          width={L}
          height={W}
          fill="none"
          stroke="var(--viz-axis)"
          strokeWidth={0.01}
          rx={0.02}
        />
      </svg>

      <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1.5">
          <span className="text-[11px] text-zinc-500">0</span>
          <div className="flex">
            {RAMP.map((c) => (
              <span
                key={c}
                className="h-2.5 w-4 first:rounded-l last:rounded-r"
                style={{ background: c }}
              />
            ))}
          </div>
          <span className="text-[11px] text-zinc-500">
            {heatmap.max_cell} bounces
          </span>
        </div>

        <p className="font-mono text-[11px] tabular-nums text-zinc-500">
          {hovered
            ? `cell ${hovered.ix},${hovered.iy}: ${hovered.count}`
            : "near half left, far half right"}
        </p>
      </div>
    </div>
  );
}

export function BounceHeatmapTable({ heatmap }: { heatmap: Heatmap }) {
  const rows = Array.from({ length: heatmap.grid_y }, (_, iy) =>
    heatmap.cells.filter((c) => c.iy === iy).sort((a, b) => a.ix - b.ix),
  );

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-zinc-200 text-xs uppercase tracking-wide text-zinc-500 dark:border-zinc-800">
          <tr>
            <th className="py-2 font-medium">Across</th>
            {Array.from({ length: heatmap.grid_x }, (_, ix) => (
              <th key={ix} className="py-2 text-right font-medium">
                {ix < heatmap.grid_x / 2 ? "near" : "far"} {ix}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100 dark:divide-zinc-900">
          {rows.map((row, iy) => (
            <tr key={iy}>
              <td className="py-1.5 text-xs text-zinc-500">band {iy}</td>
              {row.map((cell) => (
                <td
                  key={cell.ix}
                  className="py-1.5 text-right font-mono text-xs tabular-nums"
                >
                  {cell.count}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
