import { Ban, CircleCheck, CircleDashed, CircleX, Eye, Globe, type LucideIcon } from "lucide-react";
import type { Status } from "../api";

export const STATUS: Record<Status, { icon: LucideIcon; badge: string; edge: string }> = {
  verified: { icon: CircleCheck, badge: "bg-good-soft text-good-ink", edge: "border-l-good" },
  needs_review: { icon: Eye, badge: "bg-moderate-soft text-moderate-ink", edge: "border-l-moderate" },
  failed: { icon: CircleX, badge: "bg-critical-soft text-critical-ink", edge: "border-l-critical" },
  third_party: { icon: Globe, badge: "bg-primary-soft text-accent-text", edge: "border-l-primary" },
  not_supported: { icon: Ban, badge: "bg-subtle text-muted", edge: "border-l-field" },
  not_attempted: { icon: CircleDashed, badge: "bg-subtle text-muted", edge: "border-l-field" },
};
