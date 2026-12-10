import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import * as api from "../api";
import RatePage from "./RatePage";

vi.mock("../api", async (original) => ({
  ...(await original<typeof import("../api")>()),
  getNextRating: vi.fn(),
  sendRatings: vi.fn(),
}));

const item: api.RateItem = {
  image_id: "a",
  page_url: "https://example.com/trip",
  image_url: "/gold/files/a/image",
  screenshot_url: "/gold/files/a/screenshot",
  context: { nearest_heading: "Our trip" },
  texts: [
    { slot: 0, text: "Two kayaks" },
    { slot: 1, text: null },
    { slot: 2, text: "A river at dusk" },
  ],
};

beforeEach(() => {
  localStorage.clear();
  vi.mocked(api.getNextRating).mockResolvedValue({ item, done: 0, total: 2, waiting: 0 });
  vi.mocked(api.sendRatings).mockResolvedValue({ item: null, done: 2, total: 2, waiting: 0 });
});

async function start() {
  render(<RatePage />);
  await userEvent.type(screen.getByLabelText("Your name"), "Asha");
  await userEvent.click(screen.getByRole("button", { name: "Start" }));
  await screen.findByText("Our trip");
}

test("shows the texts without any variant name and needs every rating before saving", async () => {
  await start();

  expect(screen.queryByText(/variant/i)).toBeNull();
  expect(screen.getByText("(no alt text)")).toBeInTheDocument();
  const save = screen.getByRole("button", { name: "Save and next" });
  expect(save).toBeDisabled();

  for (const label of ["Text 1", "Text 2", "Text 3"]) {
    const section = within(screen.getByRole("region", { name: label }));
    await userEvent.click(section.getByLabelText("Accuracy 4"));
    await userEvent.click(section.getByLabelText("Usefulness 5"));
  }
  expect(save).toBeEnabled();

  await userEvent.click(within(screen.getByRole("region", { name: "Text 3" })).getByLabelText("Contains made-up info"));
  await userEvent.click(save);

  expect(api.sendRatings).toHaveBeenCalledWith("a", "Asha", [
    { slot: 0, accuracy: 4, usefulness: 5, made_up: false },
    { slot: 1, accuracy: 4, usefulness: 5, made_up: false },
    { slot: 2, accuracy: 4, usefulness: 5, made_up: true },
  ]);
  expect(await screen.findByText(/All images are rated/)).toBeInTheDocument();
});

test("says how many images are waiting for the model run", async () => {
  vi.mocked(api.getNextRating).mockResolvedValue({ item: null, done: 0, total: 60, waiting: 60 });
  render(<RatePage />);
  await userEvent.type(screen.getByLabelText("Your name"), "Asha");
  await userEvent.click(screen.getByRole("button", { name: "Start" }));

  expect(await screen.findByText(/60 images are still waiting/)).toBeInTheDocument();
});
