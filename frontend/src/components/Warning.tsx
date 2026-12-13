import { TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

export default function Warning({ children }: { children: ReactNode }) {
  return (
    <p className="flex items-start gap-2 rounded-xl border border-moderate bg-moderate-soft px-4 py-3 text-sm text-moderate-ink">
      <TriangleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <span className="min-w-0">{children}</span>
    </p>
  );
}
