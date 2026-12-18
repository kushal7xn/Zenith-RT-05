"use client";
import {
  ResponsiveContainer,
  ComposedChart,
  Bar,
  Line,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
} from "recharts";
import type { Week } from "@/lib/api/dashboard";
import { day } from "./dashboard-data-page";

export default function WeeklyChart({ weeks }: { weeks: Week[] }) {
  return (
    <div className="h-64 min-w-0 text-xs">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <ComposedChart
          data={weeks}
          margin={{ top: 10, right: 8, left: -12, bottom: 0 }}
        >
          <CartesianGrid vertical={false} stroke="currentColor" opacity={0.1} />
          <XAxis
            dataKey="week_start"
            tickFormatter={day}
            minTickGap={25}
            tickLine={false}
            axisLine={false}
            tick={{ fill: "currentColor" }}
          />
          <YAxis
            tickLine={false}
            axisLine={false}
            tick={{ fill: "currentColor" }}
          />
          <Tooltip
            labelFormatter={(label) => "Week of " + day(String(label))}
            contentStyle={{
              background: "var(--color-primary-navy)",
              color: "white",
              border: "1px solid var(--color-dark-outline)",
              borderRadius: 10,
            }}
            cursor={{ fill: "var(--color-electric-blue)", opacity: 0.12 }}
          />
          <Legend />
          <Bar
            dataKey="volume"
            name="Total"
            fill="var(--color-electric-blue)"
            radius={[4, 4, 0, 0]}
            isAnimationActive={false}
          />
          <Line
            dataKey="high"
            name="High"
            stroke="var(--color-warning)"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
          <Line
            dataKey="critical"
            name="Critical"
            stroke="var(--color-critical)"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
