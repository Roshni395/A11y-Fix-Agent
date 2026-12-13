import type { Violation } from "../api";

const WEIGHT: Record<string, number> = { critical: 4, serious: 3, moderate: 2, minor: 1 };

/** Our own measure, not a WCAG level: passed rules over passed rules plus failed rules
 * weighted by severity. Null when no rule ran. Only a page with no failures gets 100. */
export function accessibilityScore(passed: number, violations: Pick<Violation, "impact">[]): number | null {
  const failed = violations.reduce((sum, v) => sum + (WEIGHT[v.impact ?? ""] ?? 1), 0);
  return passed + failed === 0 ? null : Math.floor((100 * passed) / (passed + failed));
}

export function scoreBand(score: number) {
  if (score >= 90) return { label: "Good", color: "var(--good)", text: "text-good-ink" };
  if (score >= 70) return { label: "Needs work", color: "var(--moderate)", text: "text-moderate-ink" };
  return { label: "Poor", color: "var(--critical)", text: "text-critical-ink" };
}
