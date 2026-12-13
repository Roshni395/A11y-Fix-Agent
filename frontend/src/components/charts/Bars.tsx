import { Bar, BarChart, CartesianGrid, LabelList, Legend, ResponsiveContainer, XAxis, YAxis } from "recharts";
import { INK } from "./colors";

export type Series = { key: string; name: string; color: string };

type Props = {
  data: Record<string, string | number | null>[];
  series: Series[];
  format?: (value: number) => string;
  domain?: [number, number];
  height?: number;
};

const tick = { fill: INK, fontSize: 12 };

/** Upright bars with their values printed on them, so nothing depends on hovering. */
export default function Bars({ data, series, format = String, domain, height = 240 }: Props) {
  return (
    <ResponsiveContainer width="100%" height={height} initialDimension={{ width: 480, height }}>
      <BarChart data={data} margin={{ top: 20, right: 4, bottom: 0, left: 4 }} barGap={2} accessibilityLayer={false}>
        <CartesianGrid vertical={false} stroke="#e2e8f0" />
        <XAxis dataKey="name" tick={tick} tickLine={false} axisLine={{ stroke: "#94a3b8" }} interval={0} />
        <YAxis hide domain={domain ?? [0, "auto"]} />
        {series.length > 1 && <Legend formatter={(name) => <span style={{ color: INK }}>{name}</span>} />}
        {series.map((s) => (
          <Bar key={s.key} dataKey={s.key} name={s.name} fill={s.color} radius={[4, 4, 0, 0]} maxBarSize={56} isAnimationActive={false}>
            <LabelList
              dataKey={s.key}
              position="top"
              fill={INK}
              fontSize={12}
              formatter={(value: unknown) => (typeof value === "number" ? format(value) : "")}
            />
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}
