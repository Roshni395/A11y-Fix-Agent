import { severity } from "../lib/severity";

export default function ImpactBadge({ impact }: { impact: string | null }) {
  const { icon: Icon, badge } = severity(impact);
  return (
    <span className={`badge ${badge}`}>
      <Icon aria-hidden="true" className="size-3.5" />
      {impact ?? "unknown"}
    </span>
  );
}
