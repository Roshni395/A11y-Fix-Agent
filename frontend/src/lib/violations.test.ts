import type { Violation } from "../api";
import { groupByRule, totalElements } from "./violations";

const make = (rule_id: string, impact: string | null, nodes: number): Violation => ({
  rule_id,
  impact,
  wcag_tags: [],
  help: rule_id,
  help_url: "",
  nodes: Array.from({ length: nodes }, (_, i) => ({ selector: `#${i}`, html: "", failure_summary: "" })),
});

test("orders rules by impact, then by element count", () => {
  const grouped = groupByRule([
    make("minor-many", "minor", 9),
    make("critical-few", "critical", 1),
    make("critical-many", "critical", 4),
    make("unknown", null, 20),
  ]);

  expect(grouped.map((g) => g.rule_id)).toEqual(["critical-many", "critical-few", "minor-many", "unknown"]);
  expect(grouped[0].count).toBe(4);
});

test("counts elements across rules", () => {
  expect(totalElements([make("a", "minor", 2), make("b", "minor", 3)])).toBe(5);
});
