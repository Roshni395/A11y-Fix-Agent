import { Inbox, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

/** Grey shapes where the content will be. */
export function Loading() {
  return (
    <div role="status" className="grid gap-4 sm:grid-cols-3">
      <span className="sr-only">Loading…</span>
      {[0, 1, 2].map((n) => (
        <div key={n} aria-hidden="true" className="card space-y-3">
          <div className="skeleton h-4 w-1/3" />
          <div className="skeleton h-8 w-2/3" />
          <div className="skeleton h-4 w-full" />
        </div>
      ))}
    </div>
  );
}

export function EmptyState({ title, icon: Icon = Inbox, children }: { title: string; icon?: LucideIcon; children?: ReactNode }) {
  return (
    <div className="rounded-2xl border-2 border-dashed border-line bg-card px-6 py-10 text-center">
      <span aria-hidden="true" className="tile mx-auto mb-3 bg-teal-soft text-teal-ink">
        <Icon className="size-6" />
      </span>
      <p className="font-semibold">{title}</p>
      {children && <div className="mt-1 text-sm text-muted">{children}</div>}
    </div>
  );
}

type StatProps = {
  label: string;
  value: ReactNode;
  note?: ReactNode;
  icon?: LucideIcon;
  edge?: string;
  tile?: string;
};

export function Stat({ label, value, note, icon: Icon, edge = "border-l-primary", tile = "bg-primary-soft text-accent-text" }: StatProps) {
  return (
    <div className={`card edge lift relative flex flex-col justify-center ${edge}`}>
      <dt className={`text-sm font-medium text-muted ${Icon ? "pr-14" : ""}`}>{label}</dt>
      <dd className="mt-1 text-4xl font-bold tabular-nums tracking-tight">{value}</dd>
      {note && <dd className="mt-1 text-xs text-muted">{note}</dd>}
      {Icon && (
        <dd aria-hidden="true" className={`tile absolute right-4 top-4 ${tile}`}>
          <Icon className="size-6" />
        </dd>
      )}
    </div>
  );
}
