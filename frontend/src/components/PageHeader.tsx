import type { ReactNode } from "react";
import { useTitle } from "../hooks/useTitle";

type Props = { title: string; children?: ReactNode; actions?: ReactNode };

export default function PageHeader({ title, children, actions }: Props) {
  useTitle(title);
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0 space-y-1">
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
        {children && <div className="text-sm text-slate-600">{children}</div>}
      </div>
      {actions}
    </header>
  );
}
