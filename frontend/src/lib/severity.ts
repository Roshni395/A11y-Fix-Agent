import { CircleAlert, Info, OctagonAlert, TriangleAlert, type LucideIcon } from "lucide-react";

export type Severity = {
  name: string;
  icon: LucideIcon;
  /** Chart and border colour. */
  color: string;
  badge: string;
  edge: string;
  tile: string;
};

/** One look per severity, used by badges, charts and card edges. Each has its own icon
 * and is always named, so colour is never the only sign. */
export const SEVERITIES: Severity[] = [
  {
    name: "critical",
    icon: OctagonAlert,
    color: "var(--critical)",
    badge: "bg-critical-soft text-critical-ink",
    edge: "border-l-critical",
    tile: "bg-critical-soft text-critical-ink",
  },
  {
    name: "serious",
    icon: TriangleAlert,
    color: "var(--serious)",
    badge: "bg-serious-soft text-serious-ink",
    edge: "border-l-serious",
    tile: "bg-serious-soft text-serious-ink",
  },
  {
    name: "moderate",
    icon: CircleAlert,
    color: "var(--moderate)",
    badge: "bg-moderate-soft text-moderate-ink",
    edge: "border-l-moderate",
    tile: "bg-moderate-soft text-moderate-ink",
  },
  {
    name: "minor",
    icon: Info,
    color: "var(--minor)",
    badge: "bg-minor-soft text-minor-ink",
    edge: "border-l-minor",
    tile: "bg-minor-soft text-minor-ink",
  },
];

const UNKNOWN: Severity = {
  name: "unknown",
  icon: Info,
  color: "var(--field)",
  badge: "bg-subtle text-muted",
  edge: "border-l-field",
  tile: "bg-subtle text-muted",
};

export const severity = (impact: string | null) => SEVERITIES.find((s) => s.name === impact) ?? UNKNOWN;
