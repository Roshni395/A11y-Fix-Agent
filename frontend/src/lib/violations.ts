import type { Violation } from "../api";

const IMPACT_ORDER = ["critical", "serious", "moderate", "minor"];

export function groupByRule(violations: Violation[]) {
  const rank = (impact: string | null) => {
    const position = IMPACT_ORDER.indexOf(impact ?? "");
    return position === -1 ? IMPACT_ORDER.length : position;
  };
  return violations
    .map((violation) => ({ ...violation, count: violation.nodes.length }))
    .sort((a, b) => rank(a.impact) - rank(b.impact) || b.count - a.count);
}

export const totalElements = (violations: Violation[]) =>
  violations.reduce((sum, violation) => sum + violation.nodes.length, 0);

/** Rules already in order, gathered under their severity. */
export function groupByImpact<T extends { impact: string | null }>(rules: T[]): [string, T[]][] {
  const groups = new Map<string, T[]>();
  for (const rule of rules) {
    const impact = rule.impact ?? "unknown";
    const group = groups.get(impact) ?? [];
    group.push(rule);
    groups.set(impact, group);
  }
  return [...groups];
}
