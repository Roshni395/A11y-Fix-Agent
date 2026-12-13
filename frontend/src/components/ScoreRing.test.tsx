import { render, screen } from "@testing-library/react";
import { accessibilityScore, scoreBand } from "../lib/score";
import { setReducedMotion } from "../setupTests";
import ScoreRing from "./ScoreRing";

const failed = (...impacts: (string | null)[]) => impacts.map((impact) => ({ impact }));

test("the score weighs failed rules by severity", () => {
  expect(accessibilityScore(24, failed("critical", "serious", "moderate", "minor"))).toBe(70);
  expect(accessibilityScore(6, failed("critical"))).toBe(60);
  expect(accessibilityScore(6, failed("minor"))).toBe(85);
  expect(accessibilityScore(9, failed(null))).toBe(90);
});

test("only a page with no failures scores 100, and no rules means no score", () => {
  expect(accessibilityScore(24, [])).toBe(100);
  expect(accessibilityScore(5000, failed("minor"))).toBe(99);
  expect(accessibilityScore(0, failed("critical"))).toBe(0);
  expect(accessibilityScore(0, [])).toBeNull();
});

test.each([
  [100, "Good", "var(--good)"],
  [90, "Good", "var(--good)"],
  [89, "Needs work", "var(--moderate)"],
  [70, "Needs work", "var(--moderate)"],
  [69, "Poor", "var(--critical)"],
])("%i is %s", (score, label, color) => {
  expect(scoreBand(score)).toMatchObject({ label, color });
});

test("the ring says the score and its band, and shows them", () => {
  render(<ScoreRing score={72} />);

  expect(screen.getByRole("img", { name: "Accessibility score 72 out of 100: Needs work" })).toHaveTextContent("72");
  expect(screen.getByText("Needs work")).toBeInTheDocument();
  expect(screen.getByTestId("score-arc")).toHaveAttribute("stroke", "var(--moderate)");
});

const arc = () => {
  const circle = screen.getByTestId("score-arc");
  return Number(circle.getAttribute("stroke-dashoffset")) / Number(circle.getAttribute("stroke-dasharray"));
};

test("with reduced motion the ring is complete at once", () => {
  render(<ScoreRing score={75} />);

  expect(screen.getByRole("img")).toHaveTextContent("75");
  expect(arc()).toBeCloseTo(0.25);
});

test("otherwise it fills from empty, while its name already gives the final score", async () => {
  setReducedMotion(false);
  render(<ScoreRing score={75} />);

  expect(screen.getByRole("img")).toHaveTextContent(/^0$/);
  expect(screen.getByRole("img")).toHaveAccessibleName(/75 out of 100/);
  await vi.waitFor(() => expect(screen.getByRole("img")).toHaveTextContent("75"), { timeout: 4000 });
  expect(arc()).toBeCloseTo(0.25);
});
