const COLORS: Record<string, string> = {
  critical: "bg-red-100 text-red-800",
  serious: "bg-orange-100 text-orange-800",
  moderate: "bg-yellow-100 text-yellow-800",
  minor: "bg-slate-100 text-slate-700",
};

export default function ImpactBadge({ impact }: { impact: string | null }) {
  const label = impact ?? "unknown";
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium ${COLORS[label] ?? COLORS.minor}`}>
      {label}
    </span>
  );
}
