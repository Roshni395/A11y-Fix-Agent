import { Bar, BarChart, CartesianGrid, LabelList, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useReducedMotion } from "../../hooks/useReducedMotion";
import { TOOLTIP_STYLE, useDismissableTooltip } from "./ChartTooltip";

export type Series = { key: string; name: string; color: string };

type Props = {
  data: Record<string, string | number | null>[];
  series: Series[];
  format?: (value: number) => string;
  domain?: [number, number];
  height?: number;
};

const tick = { fill: "var(--muted)", fontSize: 12 };

/** Upright bars with their values printed on them; hovering repeats them larger. */
export default function Bars({ data, series, format = String, domain, height = 240 }: Props) {
  const reduce = useReducedMotion();
  const { tooltip, reset } = useDismissableTooltip();
  return (
    <ResponsiveContainer width="100%" height={height} initialDimension={{ width: 480, height }}>
      <BarChart data={data} margin={{ top: 20, right: 4, bottom: 0, left: 4 }} barGap={2} onMouseLeave={reset} accessibilityLayer={false}>
        <CartesianGrid vertical={false} stroke="var(--line)" />
        <XAxis dataKey="name" tick={tick} tickLine={false} axisLine={{ stroke: "var(--field)" }} interval={0} />
        <YAxis hide domain={domain ?? [0, "auto"]} />
        <Tooltip {...tooltip} {...TOOLTIP_STYLE} formatter={(value) => (typeof value === "number" ? format(value) : "")} />
        {series.length > 1 && <Legend formatter={(name) => <span style={{ color: "var(--ink)" }}>{name}</span>} />}
        {series.map((s) => (
          <Bar key={s.key} dataKey={s.key} name={s.name} fill={s.color} radius={[6, 6, 0, 0]} maxBarSize={56} isAnimationActive={!reduce}>
            <LabelList
              dataKey={s.key}
              position="top"
              fill="var(--ink)"
              fontSize={12}
              formatter={(value: unknown) => (typeof value === "number" ? format(value) : "")}
            />
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}
