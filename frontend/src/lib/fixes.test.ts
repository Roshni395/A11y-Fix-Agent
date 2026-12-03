import type { Fix, Status } from "../api";
import { availableFilters, countByStatus, filterFixes, isDecorative, proposedText, reviewTally, sortFixes, verifiedCounts, canEdit } from "./fixes";

const make = (id: number, status: Status, attributes: Fix["proposed_attributes"] = null): Fix => ({
  id,
  scan_id: 1,
  rule_id: "image-alt",
  selector: "img",
  role: null,
  original_html: "<img>",
  proposed_attributes: attributes,
  confidence: null,
  reasoning: "",
  status,
  reason: "",
  screenshot_url: null,
  resolved_by_other: false,
  contrast: null,
  review_decision: "pending",
  edited_text: null,
  reviewed_at: null,
});

const fixes = [
  make(1, "verified"),
  make(2, "not_supported"),
  make(3, "needs_review"),
  make(4, "failed"),
  make(5, "needs_review"),
  make(6, "third_party"),
];

test("needs_review comes first, then failures, in id order", () => {
  expect(sortFixes(fixes).map((fix) => fix.id)).toEqual([3, 5, 4, 1, 6, 2]);
  expect(fixes[0].id).toBe(1);
});

test("filters by status", () => {
  expect(filterFixes(fixes, "needs_review").map((fix) => fix.id)).toEqual([3, 5]);
  expect(filterFixes(fixes, "all")).toHaveLength(6);
});

test("counts and filter chips follow the statuses present", () => {
  expect(countByStatus(fixes)).toMatchObject({ all: 6, needs_review: 2, verified: 1, third_party: 1 });
  expect(availableFilters(fixes)).toEqual(["all", "needs_review", "failed", "verified", "third_party", "not_supported"]);
});

test("reads the proposed text and spots decorative images", () => {
  expect(proposedText(make(1, "verified", { alt: "A red flask" }))).toBe("A red flask");
  expect(proposedText(make(1, "verified", { "aria-hidden": "true" }))).toBe("");
  expect(isDecorative(make(1, "verified", { alt: "" }))).toBe(true);
  expect(isDecorative(make(1, "verified", { alt: "A red flask" }))).toBe(false);
  expect(isDecorative(make(1, "failed"))).toBe(false);
});

test("tallies decisions only for fixes that can be reviewed", () => {
  const decided = (fix: Fix, review_decision: Fix["review_decision"]): Fix => ({ ...fix, review_decision });
  const tally = reviewTally([
    decided(make(1, "verified", { alt: "a" }), "approved"),
    decided(make(2, "needs_review", { alt: "b" }), "rejected"),
    make(3, "verified", { alt: "c" }),
    make(4, "not_supported"),
  ]);

  expect(tally).toEqual({ pending: 1, approved: 1, edited: 0, rejected: 1 });
});

test("splits verified fixes into the agent's own and resolved by others", () => {
  const resolved = { ...make(2, "verified"), resolved_by_other: true };

  const counts = verifiedCounts([make(1, "verified"), resolved, make(3, "verified"), make(4, "failed")]);

  expect(counts).toEqual({ fixed: 2, resolved: 1 });
});

test("colour fixes and fixes without a proposal cannot be edited", () => {
  const colour = { ...make(1, "verified", { style: "color: #000000" }), contrast: {} as Fix["contrast"] };

  expect(canEdit(make(1, "verified", { alt: "x" }))).toBe(true);
  expect(canEdit(colour)).toBe(false);
  expect(canEdit(make(2, "not_supported"))).toBe(false);
});
