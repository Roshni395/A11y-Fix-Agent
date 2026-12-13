import type { Fix, Status } from "../api";

// The order a reviewer should meet them in.
const STATUS_ORDER: Status[] = [
  "needs_review",
  "failed",
  "verified",
  "third_party",
  "not_attempted",
  "not_supported",
];

export type Filter = Status | "all";

export const sortFixes = (fixes: Fix[]) =>
  [...fixes].sort((a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status) || a.id - b.id);

export const filterFixes = (fixes: Fix[], filter: Filter) =>
  filter === "all" ? fixes : fixes.filter((fix) => fix.status === filter);

export function countByStatus(fixes: Fix[]) {
  const counts: Record<string, number> = { all: fixes.length };
  for (const fix of fixes) counts[fix.status] = (counts[fix.status] ?? 0) + 1;
  return counts;
}

export const availableFilters = (fixes: Fix[]): Filter[] => [
  "all",
  ...STATUS_ORDER.filter((status) => fixes.some((fix) => fix.status === status)),
];

/** The text a person reads and edits: the one value the agent proposed. */
export function proposedText(fix: Fix): string {
  const attributes = fix.proposed_attributes;
  if (!attributes) return "";
  if (attributes["aria-hidden"] === "true") return "";
  return Object.values(attributes)[0] ?? "";
}

export const isDecorative = (fix: Fix) =>
  fix.proposed_attributes !== null &&
  (fix.proposed_attributes["alt"] === "" || fix.proposed_attributes["aria-hidden"] === "true");

export const canReview = (fix: Fix) => fix.proposed_attributes !== null;

/** Colour fixes are chosen by calculation, so there is no text to edit. */
export const canEdit = (fix: Fix) => canReview(fix) && fix.contrast === null;

/** Verified fixes, split into the agent's own and those another fix resolved. */
export function verifiedCounts(fixes: Fix[]) {
  const verified = fixes.filter((fix) => fix.status === "verified");
  const resolved = verified.filter((fix) => fix.resolved_by_other).length;
  return { fixed: verified.length - resolved, resolved };
}

/** Decisions on fixes that have a proposal to decide on. */
export function reviewTally(fixes: Fix[]) {
  const tally = { pending: 0, approved: 0, edited: 0, rejected: 0 };
  for (const fix of fixes.filter(canReview)) tally[fix.review_decision] += 1;
  return tally;
}

/** What the fix writes to the element, with the reviewer's own text if they gave one. */
export function attributesFor(fix: Fix): Record<string, string> | null {
  const attributes = fix.proposed_attributes;
  if (!attributes || fix.edited_text === null || fix.review_decision !== "edited") return attributes;
  const name = Object.keys(attributes).find((key) => key !== "aria-hidden") ?? "alt";
  return { [name]: fix.edited_text };
}
