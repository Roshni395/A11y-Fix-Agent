import { Bar, BarChart, Cell, LabelList, ResponsiveContainer, XAxis, YAxis } from "recharts";
import { INK, SEVERITY, severityColor } from "./colors";
import ChartCard from "./ChartCard";

type Rule = { rule_id: string; impact: string | null; count: number };

type TickProps = { x?: number | string; y?: number | string; payload?: { value: string } };

/** Failing elements per rule, coloured by severity, which is also written under each name. */
export default function RuleChart({ rules }: { rules: Rule[] }) {
  const impacts = new Map(rules.map((rule) => [rule.rule_id, rule.impact ?? "unknown"]));
  const height = rules.length * 48 + 8;
  // Only as wide as the longest rule name, so narrow screens keep room for the bars.
  const labels = Math.min(175, Math.max(70, ...rules.map((rule) => rule.rule_id.length * 6.8 + 10)));
  const RuleTick = ({ x, y, payload }: TickProps) => (
    <text x={x} y={y} textAnchor="end" fill={INK} fontSize={12}>
      <tspan x={x} dy="-0.1em" fontWeight={600}>
        {payload!.value}
      </tspan>
      <tspan x={x} dy="1.25em">
        {impacts.get(payload!.value)}
      </tspan>
    </text>
  );
  return (
    <ChartCard
      title="Failing elements by rule"
      table={{
        headers: ["Rule", "Severity", "Elements"],
        rows: rules.map((rule) => [rule.rule_id, rule.impact ?? "unknown", rule.count]),
      }}
    >
      <ResponsiveContainer width="100%" height={height} initialDimension={{ width: 640, height }}>
        <BarChart data={rules} layout="vertical" margin={{ top: 4, right: 36, bottom: 4, left: 0 }} accessibilityLayer={false}>
          <XAxis type="number" hide />
          <YAxis type="category" dataKey="rule_id" width={labels} tickLine={false} axisLine={{ stroke: "#94a3b8" }} tick={RuleTick} interval={0} />
          <Bar dataKey="count" radius={[0, 4, 4, 0]} barSize={20} isAnimationActive={false}>
            {rules.map((rule) => (
              <Cell key={rule.rule_id} fill={severityColor(rule.impact)} />
            ))}
            <LabelList dataKey="count" position="right" fill={INK} fontSize={12} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-700">
        {Object.entries(SEVERITY).map(([name, color]) => (
          <li key={name} className="flex items-center gap-1.5 capitalize">
            <span className="size-3 rounded-sm" style={{ backgroundColor: color }} />
            {name}
          </li>
        ))}
      </ul>
    </ChartCard>
  );
}
