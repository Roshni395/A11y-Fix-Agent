const COLORS: Record<string, string> = {
  critical: "bg-red-100 text-red-800",
  serious: "bg-orange-100 text-orange-900",
  moderate: "bg-yellow-100 text-yellow-900",
  minor: "bg-blue-100 text-blue-900",
};

export default function ImpactBadge({ impact }: { impact: string | null }) {
  const label = impact ?? "unknown";
  return <span className={`badge ${COLORS[label] ?? "bg-slate-100 text-slate-700"}`}>{label}</span>;
}
