import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { useTitle } from "../hooks/useTitle";

type Props = { title: string; icon?: LucideIcon; children?: ReactNode; actions?: ReactNode };

export default function PageHeader({ title, icon: Icon, children, actions }: Props) {
  useTitle(title);
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex min-w-0 items-start gap-4">
        {Icon && (
          <span aria-hidden="true" className="tile hidden bg-primary-soft text-accent-text sm:grid">
            <Icon className="size-6" />
          </span>
        )}
        <div className="min-w-0 space-y-1">
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
          {children && <div className="text-sm text-muted">{children}</div>}
        </div>
      </div>
      {actions}
    </header>
  );
}
