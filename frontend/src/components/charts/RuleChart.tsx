import { Bar, BarChart, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useReducedMotion } from "../../hooks/useReducedMotion";
import { severity } from "../../lib/severity";
import ChartCard from "./ChartCard";
import { TOOLTIP_STYLE, useDismissableTooltip } from "./ChartTooltip";

export type Rule = { rule_id: string; impact: string | null; count: number };

type TickProps = { x?: number | string; y?: number | string; payload?: { value: string } };

type Props = { rules: Rule[]; selected: string | null; onSelect: (ruleId: string) => void };

/** Failing elements per rule, coloured by severity. A click filters the list below; the
 * filter buttons there do the same from the keyboard. */
export default function RuleChart({ rules, selected, onSelect }: Props) {
  const reduce = useReducedMotion();
  const { tooltip, reset } = useDismissableTooltip();
  const impacts = new Map(rules.map((rule) => [rule.rule_id, rule.impact ?? "unknown"]));
  const height = rules.length * 48 + 8;
  // Only as wide as the longest rule name, so narrow screens keep room for the bars.
  const labels = Math.min(175, Math.max(70, ...rules.map((rule) => rule.rule_id.length * 6.8 + 10)));
  const RuleTick = ({ x, y, payload }: TickProps) => (
    <text x={x} y={y} textAnchor="end" fill="var(--ink)" fontSize={12}>
      <tspan x={x} dy="-0.1em" fontWeight={600}>
        {payload!.value}
      </tspan>
      <tspan x={x} dy="1.25em" fill="var(--muted)">
        {impacts.get(payload!.value)}
      </tspan>
    </text>
  );
  return (
    <ChartCard
      title="Failing elements by rule"
      note="Click a bar to filter the list."
      table={{
        headers: ["Rule", "Severity", "Elements"],
        rows: rules.map((rule) => [rule.rule_id, rule.impact ?? "unknown", rule.count]),
      }}
    >
      <ResponsiveContainer width="100%" height={height} initialDimension={{ width: 640, height }}>
        <BarChart data={rules} layout="vertical" margin={{ top: 4, right: 36, bottom: 4, left: 0 }} onMouseLeave={reset} accessibilityLayer={false}>
          <XAxis type="number" hide />
          <YAxis type="category" dataKey="rule_id" width={labels} tickLine={false} axisLine={{ stroke: "var(--field)" }} tick={RuleTick} interval={0} />
          <Tooltip {...tooltip} {...TOOLTIP_STYLE} />
          <Bar
            dataKey="count"
            name="Elements"
            radius={[0, 6, 6, 0]}
            barSize={22}
            isAnimationActive={!reduce}
            className="cursor-pointer"
            onClick={(_, index) => onSelect(rules[index].rule_id)}
          >
            {rules.map((rule) => (
              <Cell
                key={rule.rule_id}
                fill={severity(rule.impact).color}
                fillOpacity={selected && selected !== rule.rule_id ? 0.3 : 1}
              />
            ))}
            <LabelList dataKey="count" position="right" fill="var(--ink)" fontSize={12} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}
