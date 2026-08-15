"use client";

/**
 * A histogram over any `Distribution`, and its table twin.
 *
 * Same marks as the rally length chart: one series, one hue, hairline grid,
 * median direct-labelled and nothing else. Kept separate from
 * `RallyLengthChart` because that one carries the segmented against rules
 * correct shift, which is specific to rally durations and would be meaningless
 * applied to anything else.
 */

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { Distribution } from "@/lib/api";

function TooltipBody({
  active,
  payload,
  itemLabel,
}: {
  active?: boolean;
  payload?: { payload: { label: string; count: number } }[];
  itemLabel: string;
}) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  return (
    <div className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
      <div className="font-mono tabular-nums">{row.label}</div>
      <div className="text-zinc-500">
        {row.count} {itemLabel}
      </div>
    </div>
  );
}

export function DistributionChart({
  distribution,
  axisUnit,
  itemLabel,
  digits = 0,
}: {
  distribution: Distribution;
  axisUnit: string;
  itemLabel: string;
  digits?: number;
}) {
  const data = distribution.bins.map((bin) => ({
    label: `${bin.lo.toFixed(1)} to ${bin.hi.toFixed(1)} ${axisUnit}`,
    tick: bin.lo.toFixed(digits),
    count: bin.count,
  }));

  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -20 }}>
        <CartesianGrid vertical={false} stroke="var(--viz-grid)" strokeWidth={1} />
        <XAxis
          dataKey="tick"
          tickLine={false}
          axisLine={{ stroke: "var(--viz-axis)" }}
          tick={{ fontSize: 11, fill: "var(--viz-ink-muted)" }}
          interval="preserveStartEnd"
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          tick={{ fontSize: 11, fill: "var(--viz-ink-muted)" }}
          allowDecimals={false}
          width={44}
        />
        <Tooltip
          content={<TooltipBody itemLabel={itemLabel} />}
          cursor={{ fill: "var(--viz-grid)", opacity: 0.4 }}
        />
        {distribution.p50 !== null && (
          <ReferenceLine
            x={distribution.p50.toFixed(digits)}
            stroke="var(--viz-axis)"
            strokeWidth={1}
            label={{
              value: `median ${distribution.p50.toFixed(2)}`,
              position: "top",
              fontSize: 10,
              fill: "var(--viz-ink-muted)",
            }}
          />
        )}
        <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={28}>
          {data.map((row) => (
            <Cell
              key={row.label}
              fill={row.count === 0 ? "var(--viz-empty)" : "var(--viz-series-1)"}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function DistributionTable({
  distribution,
  axisUnit,
  header,
}: {
  distribution: Distribution;
  axisUnit: string;
  header: string;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-zinc-200 text-xs uppercase tracking-wide text-zinc-500 dark:border-zinc-800">
          <tr>
            <th className="py-2 font-medium">{header}</th>
            <th className="py-2 text-right font-medium">Count</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100 dark:divide-zinc-900">
          {distribution.bins.map((bin) => (
            <tr key={bin.lo}>
              <td className="py-1.5 font-mono text-xs tabular-nums">
                {bin.lo.toFixed(1)} to {bin.hi.toFixed(1)} {axisUnit}
              </td>
              <td className="py-1.5 text-right font-mono text-xs tabular-nums">
                {bin.count}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
