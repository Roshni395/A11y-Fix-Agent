import { render, screen } from "@testing-library/react";
import type { Fix, FixSummary } from "../api";
import Summary from "./Summary";

const summary = {
  violations_before: { rules: 5, elements: 12 },
  violations_after: { rules: 2, elements: 3 },
  total_tokens: 400,
} as FixSummary;

test("shows before, after and the difference", () => {
  render(<Summary summary={summary} fixes={[]} />);

  const region = screen.getByRole("region", { name: "Before and after" });
  expect(region).toHaveTextContent("Before12elements in 5 rules");
  expect(region).toHaveTextContent("After the agent run3elements in 2 rules");
  expect(region).toHaveTextContent("Fixed by the agent9");
});

test("still shows decisions without a summary", () => {
  const fix = { proposed_attributes: { alt: "x" }, review_decision: "approved" } as unknown as Fix;

  render(<Summary fixes={[fix]} />);

  expect(screen.getByText(/1 approved, 0 edited, 0 rejected, 0 waiting/)).toBeInTheDocument();
});
