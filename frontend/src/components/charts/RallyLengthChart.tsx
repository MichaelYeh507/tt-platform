"use client";

/**
 * Rally durations, binned. One series, so one colour and no legend.
 *
 * A histogram rather than a line: the bins are an ordered magnitude comparison,
 * not a trend, and nothing continuous connects one bin to the next. One hue for
 * every bar rather than a value ramp, because darker-where-taller would encode
 * bar height twice and burn the only free channel on information the chart
 * already shows.
 *
 * The median is direct-labelled and nothing else is. A number on every bar goes
 * unread; the axis and the tooltip carry the rest, and the table view carries
 * all of it for anyone who cannot use either.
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
import {
  RULES_CORRECT_PADDING_S,
  rallyDuration,
  type DurationBasis,
} from "@/lib/rally";

function TooltipBody({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { payload: { label: string; count: number } }[];
}) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  return (
    <div className="rounded-control border border-line bg-surface-2 px-2.5 py-1.5 text-xs shadow-sm ">
      <div className="font-mono tabular-nums">{row.label}</div>
      <div className="text-ink-muted">
        {row.count} {row.count === 1 ? "rally" : "rallies"}
      </div>
    </div>
  );
}

export function RallyLengthChart({
  distribution,
  basis,
}: {
  distribution: Distribution;
  basis: DurationBasis;
}) {
  const shift = basis === "rules_correct" ? RULES_CORRECT_PADDING_S : 0;

  const data = distribution.bins.map((bin) => ({
    label: `${(bin.lo + shift).toFixed(1)} to ${(bin.hi + shift).toFixed(1)} s`,
    tick: (bin.lo + shift).toFixed(0),
    count: bin.count,
  }));

  const median = rallyDuration(distribution.p50, basis);

  return (
    <div>
      <ResponsiveContainer width="100%" height={220}>
        {/* top makes room for the median's direct label, which sits above
            the reference line and was clipped at 8. */}
        <BarChart data={data} margin={{ top: 18, right: 8, bottom: 4, left: -20 }}>
          {/* Hairline, solid, horizontal only. A vertical grid on a histogram
              competes with the bars it is supposed to sit behind. */}
          <CartesianGrid
            vertical={false}
            stroke="var(--viz-grid)"
            strokeWidth={1}
          />
          <XAxis
            dataKey="tick"
            tickLine={false}
            axisLine={{ stroke: "var(--viz-axis)" }}
            tick={{ fontSize: 11, fill: "var(--viz-ink-muted)" }}
            interval="preserveStartEnd"
            unit="s"
          />
          <YAxis
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 11, fill: "var(--viz-ink-muted)" }}
            allowDecimals={false}
            width={44}
          />
          <Tooltip
            content={<TooltipBody />}
            cursor={{ fill: "var(--viz-grid)", opacity: 0.4 }}
          />
          {median !== null && (
            <ReferenceLine
              x={median.toFixed(0)}
              stroke="var(--viz-axis)"
              strokeWidth={1}
              label={{
                value: `median ${median.toFixed(2)} s`,
                position: "top",
                fontSize: 10,
                fill: "var(--viz-ink-muted)",
              }}
            />
          )}
          <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={28}>
            {data.map((row) => (
              // One hue for every bar. Cell is here only so an empty bin can
              // render as the empty token rather than as a zero height mark.
              <Cell
                key={row.label}
                fill={row.count === 0 ? "var(--viz-empty)" : "var(--viz-series-1)"}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function RallyLengthTable({
  distribution,
  basis,
}: {
  distribution: Distribution;
  basis: DurationBasis;
}) {
  const shift = basis === "rules_correct" ? RULES_CORRECT_PADDING_S : 0;

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-line text-xs uppercase tracking-wide text-ink-muted ">
          <tr>
            <th className="py-2 font-medium">Duration</th>
            <th className="py-2 text-right font-medium">Rallies</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {distribution.bins.map((bin) => (
            <tr key={bin.lo}>
              <td className="py-1.5 font-mono text-xs tabular-nums">
                {(bin.lo + shift).toFixed(1)} to {(bin.hi + shift).toFixed(1)} s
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
