import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { useReducedMotion } from "../../hooks/useReducedMotion";
import { severity } from "../../lib/severity";
import ChartCard from "./ChartCard";
import { TOOLTIP_STYLE, useDismissableTooltip } from "./ChartTooltip";

type Props = {
  groups: { impact: string; count: number }[];
  selected: string | null;
  onSelect: (impact: string) => void;
};

/** Failing elements by severity. The legend is the keyboard way to filter. */
export default function SeverityDonut({ groups, selected, onSelect }: Props) {
  const reduce = useReducedMotion();
  const { tooltip, reset } = useDismissableTooltip();
  const total = groups.reduce((sum, g) => sum + g.count, 0);
  return (
    <ChartCard
      title="By severity"
      table={{ headers: ["Severity", "Elements"], rows: groups.map((g) => [g.impact, g.count]) }}
    >
      <div className="relative">
        <ResponsiveContainer width="100%" height={200} initialDimension={{ width: 240, height: 200 }}>
          <PieChart onMouseLeave={reset} accessibilityLayer={false}>
            <Tooltip {...tooltip} {...TOOLTIP_STYLE} />
            <Pie
              data={groups}
              dataKey="count"
              nameKey="impact"
              innerRadius={62}
              outerRadius={92}
              paddingAngle={2}
              rootTabIndex={-1}
              isAnimationActive={!reduce}
              className="cursor-pointer"
              onClick={(_, index) => onSelect(groups[index].impact)}
            >
              {groups.map((g) => (
                <Cell
                  key={g.impact}
                  fill={severity(g.impact).color}
                  stroke="var(--card)"
                  fillOpacity={selected && selected !== g.impact ? 0.3 : 1}
                />
              ))}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <p className="pointer-events-none absolute inset-0 grid place-content-center text-center">
          <span className="block text-3xl font-bold tabular-nums">{total}</span>
          <span className="text-xs text-muted">failing</span>
        </p>
      </div>
    </ChartCard>
  );
}
