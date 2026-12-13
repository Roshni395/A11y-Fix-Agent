import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { MemoryRouter } from "react-router-dom";
import App from "./App";
import fixtures from "./test/api-fixtures.json";

// Every page, in jsdom. jsdom has no layout, so colour contrast and target size cannot be
// judged here; backend/tests/test_dashboard_a11y.py checks those in a real browser.

const answers: Record<string, unknown> = fixtures;

function serve(overrides: Record<string, unknown> = {}) {
  vi.stubGlobal("fetch", async (input: string) => {
    const path = new URL(input).pathname;
    const body = { ...answers, ...overrides }[path];
    return new Response(JSON.stringify(body ?? { error: { code: "not_found", message: "Not found" } }), {
      status: body === undefined ? 404 : 200,
    });
  });
}

async function violations() {
  const result = await axe.run(document, {
    runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"],
    rules: { "color-contrast": { enabled: false } },
  });
  return result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`);
}

const open = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );

beforeAll(() => {
  document.documentElement.lang = "en"; // as in index.html
});

beforeEach(() => {
  localStorage.clear();
  serve();
});

afterEach(() => vi.unstubAllGlobals());

test.each([
  ["home", "/", "All scans"],
  ["scan results", "/scan/1", "Show selectors"],
  ["finished fix job", "/scan/1/fix", "Review fixes"],
  ["running fix job", "/scan/2/fix", "Cancel"],
  ["review", "/scan/1/review", "Proposed:"],
  ["review picker", "/review", "https://example.com/"],
  ["history", "/history", "Issues before"],
  ["evaluation", "/evaluation", "Role accuracy"],
  ["label, name form", "/label", "Your name"],
  ["rate, name form", "/rate", "Your name"],
])("%s has no axe violations", async (_name, path, ready) => {
  open(path);
  await screen.findAllByText(ready, { exact: false });

  expect(await violations()).toEqual([]);
  expect(document.title).toMatch(/· A11y Fix Agent$/);
});

test.each([
  ["label card", "/label", "Day one"],
  ["rating card", "/rate", "Two kayaks"],
])("%s has no axe violations", async (_name, path, ready) => {
  open(path);
  await userEvent.type(screen.getByLabelText("Your name"), "Asha");
  await userEvent.click(screen.getByRole("button", { name: "Start" }));
  await screen.findAllByText(ready, { exact: false });

  expect(await violations()).toEqual([]);
});

test.each([
  ["home with no scans", "/", { "/scans": [] }, "No scans yet"],
  ["history with no scans", "/history", { "/scans": [] }, "No scans yet"],
  [
    "evaluation with no data",
    "/evaluation",
    { "/eval/summary": { model: "m", labeller: "Asha", test: null, ratings: null } },
    "No evaluation data",
  ],
  ["a scan that does not exist", "/scan/9", {}, "Not found"],
])("%s has no axe violations", async (_name, path, overrides, ready) => {
  serve(overrides);
  open(path);
  await screen.findByText(ready);

  expect(await violations()).toEqual([]);
});

test("navigation marks the current page and moves focus to it", async () => {
  open("/");
  await userEvent.click(screen.getByRole("link", { name: "History" }));

  expect(screen.getByRole("link", { name: "History" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("main")).toHaveFocus();
});

test("the first Tab reaches the skip link", async () => {
  open("/");
  await userEvent.tab();

  expect(screen.getByRole("link", { name: "Skip to content" })).toHaveFocus();
});

test("an evaluation variant without results is named, not drawn as zero", async () => {
  open("/evaluation");

  expect((await screen.findAllByText(/Not run on these images: C3/)).length).toBe(3);
  expect(screen.getAllByRole("cell", { name: "not run" }).length).toBe(3);
});

test("turning keyboard shortcuts off stops the label keys", async () => {
  const fetched = vi.fn(globalThis.fetch);
  vi.stubGlobal("fetch", fetched);
  open("/label");
  await userEvent.type(screen.getByLabelText("Your name"), "Asha");
  await userEvent.click(screen.getByRole("button", { name: "Start" }));
  await screen.findByText("Day one");

  await userEvent.click(screen.getByLabelText("Keyboard shortcuts"));
  await userEvent.keyboard("1");

  expect(fetched).toHaveBeenCalledTimes(1);
});

test("the theme button switches to dark and remembers it", async () => {
  open("/");
  const toggle = screen.getByRole("button", { name: "Dark mode" });
  expect(toggle).toHaveAttribute("aria-pressed", "false");

  await userEvent.click(toggle);

  expect(document.documentElement).toHaveClass("dark");
  expect(localStorage.getItem("theme")).toBe("dark");
  expect(toggle).toHaveAttribute("aria-pressed", "true");
  await userEvent.click(toggle);
  expect(document.documentElement).not.toHaveClass("dark");
  expect(localStorage.getItem("theme")).toBe("light");
});

test("a rule or severity button filters the scan's list", async () => {
  open("/scan/1");
  const rules = within(await screen.findByRole("group", { name: "Filter by rule" }));
  const listed = () => screen.queryAllByRole("link", { name: /opens in a new tab/ }).length;
  expect(listed()).toBe(4);

  await userEvent.click(rules.getByRole("button", { name: "heading-order" }));
  expect(listed()).toBe(1);
  expect(screen.getByText(/Showing 1 of 4 rules/)).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Clear filter" }));
  expect(listed()).toBe(4);

  const severities = within(screen.getByRole("group", { name: "Filter by severity" }));
  await userEvent.click(severities.getByRole("button", { name: /critical/i }));
  expect(listed()).toBe(1);
});

test("a filtered scan has no axe violations", async () => {
  open("/scan/1");
  await userEvent.click(await screen.findByRole("button", { name: "heading-order" }));

  expect(await violations()).toEqual([]);
});
