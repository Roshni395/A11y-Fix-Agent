import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import * as api from "../api";
import LabelPage from "./LabelPage";

vi.mock("../api", async (original) => ({
  ...(await original<typeof import("../api")>()),
  getNextGold: vi.fn(),
  labelGold: vi.fn(),
  undoGold: vi.fn(),
}));

function candidate(id: string, alt: string | null = "Two kayaks on a river"): api.GoldCandidate {
  return {
    id,
    page_url: "https://example.com/trip",
    alt,
    alt_kind: alt === null ? "missing" : alt ? "text" : "empty",
    width: 80,
    height: 60,
    context: { outer_html: `<img id="${id}">`, nearest_heading: "Our trip", figcaption: "Day one" },
    links: { in_link: true, link_has_own_text: false, link_to_self: false, decided_role: "functional" },
    image_url: `/gold/files/${id}/image`,
    screenshot_url: `/gold/files/${id}/screenshot`,
  };
}

const first: api.GoldState = { candidate: candidate("a"), done: 0, total: 2 };
const second: api.GoldState = { candidate: candidate("b", ""), done: 1, total: 2 };

beforeEach(() => {
  localStorage.clear();
  vi.mocked(api.getNextGold).mockResolvedValue(first);
  vi.mocked(api.labelGold).mockResolvedValue(second);
  vi.mocked(api.undoGold).mockResolvedValue(first);
});

async function startAs(name: string) {
  render(<LabelPage />);
  await userEvent.type(screen.getByLabelText("Your name"), name);
  await userEvent.click(screen.getByRole("button", { name: "Start" }));
  await screen.findByText("Our trip");
}

test("a name is needed before labelling, and is remembered", async () => {
  render(<LabelPage />);
  expect(screen.getByRole("button", { name: "Start" })).toBeDisabled();

  await userEvent.type(screen.getByLabelText("Your name"), "  Asha ");
  await userEvent.click(screen.getByRole("button", { name: "Start" }));

  expect(api.getNextGold).toHaveBeenCalledWith("Asha");
  expect(localStorage.getItem("gold-labeller")).toBe("Asha");
});

test("shows the image, its original alt and context", async () => {
  await startAs("Asha");

  expect(screen.getByText("Two kayaks on a river")).toBeInTheDocument();
  expect(screen.getByText("Day one")).toBeInTheDocument();
  expect(screen.getByText(/0 of 2 done/)).toBeInTheDocument();
  expect(screen.getByAltText("The image file")).toHaveAttribute(
    "src",
    expect.stringContaining("/gold/files/a/image"),
  );
});

test.each([
  ["1", "decorative"],
  ["2", "informative"],
  ["3", "functional"],
  ["4", "text-image"],
  ["5", "complex"],
  ["s", "skip"],
])("key %s labels the image %s", async (key, label) => {
  await startAs("Asha");

  await userEvent.keyboard(key);

  expect(api.labelGold).toHaveBeenCalledWith("a", "Asha", label);
  expect(await screen.findByText('empty (alt="")')).toBeInTheDocument();
});

test("z undoes the last label", async () => {
  await startAs("Asha");
  await userEvent.keyboard("1");
  await screen.findByText(/1 of 2 done/);

  await userEvent.keyboard("z");

  expect(api.undoGold).toHaveBeenCalledWith("Asha");
  expect(await screen.findByText(/0 of 2 done/)).toBeInTheDocument();
});

test("typing a name does not label anything", async () => {
  render(<LabelPage />);
  await userEvent.type(screen.getByLabelText("Your name"), "1s5z");

  expect(api.labelGold).not.toHaveBeenCalled();
  expect(api.undoGold).not.toHaveBeenCalled();
});

test("no suggestion is shown", async () => {
  await startAs("Asha");

  expect(screen.queryByText(/suggest|confidence/i)).not.toBeInTheDocument();
  expect(screen.queryByText(/\bAI\b/)).not.toBeInTheDocument();
});

test("says when everything is labelled", async () => {
  vi.mocked(api.getNextGold).mockResolvedValue({ candidate: null, done: 2, total: 2 });
  render(<LabelPage />);
  await userEvent.type(screen.getByLabelText("Your name"), "Ravi");
  await userEvent.click(screen.getByRole("button", { name: "Start" }));

  expect(await screen.findByText(/All images are labelled/)).toBeInTheDocument();
});

test("an image with no alt attribute says so", async () => {
  vi.mocked(api.getNextGold).mockResolvedValue({ candidate: candidate("c", null), done: 0, total: 1 });
  await startAs("Asha");

  expect(screen.getByText("none (no alt attribute)")).toBeInTheDocument();
});

test("the card shows the link facts and what the rule says", async () => {
  await startAs("Asha");

  const facts = screen.getByRole("list", { name: "Link facts" });
  expect(facts).toHaveTextContent("In a link or button: yes");
  expect(facts).toHaveTextContent("Link has its own text or name: no");
  expect(facts).toHaveTextContent("Link rule: functional");
});

test("a card with no link facts still shows, and says so", async () => {
  const bare = { ...candidate("a"), links: undefined };
  vi.mocked(api.getNextGold).mockResolvedValue({ candidate: bare, done: 0, total: 2 });

  await startAs("Asha");

  expect(screen.getByText(/the server sent no link facts/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /decorative/ })).toBeEnabled();
});

test("partly filled link facts show what is known and mark the rest unknown", async () => {
  const partial = { ...candidate("a"), links: { in_link: true } };
  vi.mocked(api.getNextGold).mockResolvedValue({ candidate: partial, done: 0, total: 2 });

  await startAs("Asha");

  const facts = screen.getByRole("list", { name: "Link facts" });
  expect(facts).toHaveTextContent("In a link or button: yes");
  expect(facts).toHaveTextContent("Link has its own text or name: unknown");
  expect(facts).toHaveTextContent("Link rule: unknown");
});

test("one card that cannot be drawn shows a message, and the next card is fine", async () => {
  const broken = { ...candidate("a"), context: null } as unknown as api.GoldCandidate;
  vi.mocked(api.getNextGold).mockResolvedValue({ candidate: broken, done: 0, total: 2 });
  vi.spyOn(console, "error").mockImplementation(() => {});

  render(<LabelPage />);
  await userEvent.type(screen.getByLabelText("Your name"), "Asha");
  await userEvent.click(screen.getByRole("button", { name: "Start" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("This image could not be shown");
  expect(screen.getByText(/0 of 2 done/)).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: /skip/ }));
  expect(await screen.findByText("Our trip")).toBeInTheDocument();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a pass with four choices offers only those, with keys in their order", async () => {
  const four: api.GoldState = {
    ...first,
    choices: ["decorative", "informative", "text-image", "complex"],
  };
  vi.mocked(api.getNextGold).mockResolvedValue(four);
  vi.mocked(api.labelGold).mockResolvedValue({ ...second, choices: four.choices });
  await startAs("Roshni-recheck");

  const buttons = screen.getByRole("group", { name: "Labels" });
  expect(within(buttons).queryByRole("button", { name: /functional/ })).toBeNull();
  expect(within(buttons).getByRole("button", { name: /3\s*text-image/ })).toBeInTheDocument();

  await userEvent.keyboard("3");
  expect(api.labelGold).toHaveBeenCalledWith("a", "Roshni-recheck", "text-image");
  await userEvent.keyboard("5");
  expect(api.labelGold).toHaveBeenCalledTimes(1);
});
