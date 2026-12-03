import { render, screen } from "@testing-library/react";
import type { Fix, FixSummary } from "../api";
import Summary from "./Summary";

const summary = {
  violations_before: { rules: 5, elements: 12 },
  violations_after: { rules: 2, elements: 3 },
  total_tokens: 400,
} as FixSummary;

const verified = (resolved: boolean) => ({ status: "verified", resolved_by_other: resolved }) as Fix;

test("shows before, after and how many were fixed", () => {
  const fixes = [verified(false), verified(false), verified(true)];
  render(<Summary summary={summary} fixes={fixes} />);

  const region = screen.getByRole("region", { name: "Before and after" });
  expect(region).toHaveTextContent("Before1212 elements in 5 rules");
  expect(region).toHaveTextContent("After the agent run33 elements in 2 rules");
  expect(region).toHaveTextContent("Fixed by the agent2+ 1 resolved by other fixes · 400 tokens");
});

test("still shows decisions without a summary", () => {
  const fix = { proposed_attributes: { alt: "x" }, review_decision: "approved" } as unknown as Fix;

  render(<Summary fixes={[fix]} />);

  expect(screen.getByText(/1 approved, 0 edited, 0 rejected, 0 waiting/)).toBeInTheDocument();
});

test("uses singular forms for one", () => {
  const one = { ...summary, violations_before: { rules: 1, elements: 1 }, total_tokens: 1 } as FixSummary;

  render(<Summary summary={one} fixes={[]} />);

  expect(screen.getByText("1 element in 1 rule")).toBeInTheDocument();
  expect(screen.getByText(/· 1 token$/)).toBeInTheDocument();
});
