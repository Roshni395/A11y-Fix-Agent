import type { Status } from "../api";

export const STATUS_STYLE: Record<Status, string> = {
  verified: "bg-green-100 text-green-800",
  needs_review: "bg-amber-100 text-amber-900",
  failed: "bg-red-100 text-red-800",
  third_party: "bg-purple-100 text-purple-800",
  not_supported: "bg-slate-100 text-slate-700",
  not_attempted: "bg-slate-100 text-slate-700",
};
