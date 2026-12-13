import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import * as api from "../api";
import type { Fix } from "../api";
import FixCard from "./FixCard";
import ToastProvider from "./Toasts";

vi.mock("../api", async (original) => ({
  ...(await original<typeof import("../api")>()),
  approveFix: vi.fn(),
  rejectFix: vi.fn(),
  editFix: vi.fn(),
}));

const fix: Fix = {
  id: 7,
  scan_id: 1,
  rule_id: "image-alt",
  selector: "#photo",
  role: "informative",
  original_html: '<img id="photo" src="a.png">',
  proposed_attributes: { alt: "A red flask" },
  confidence: 0.55,
  reasoning: "Looks like a flask.",
  status: "needs_review",
  reason: "",
  screenshot_url: null,
  resolved_by_other: false,
  contrast: null,
  review_decision: "pending",
  edited_text: null,
  reviewed_at: null,
};

beforeEach(() => {
  vi.mocked(api.approveFix).mockReset().mockResolvedValue(fix);
  vi.mocked(api.rejectFix).mockReset().mockResolvedValue(fix);
  vi.mocked(api.editFix).mockReset().mockResolvedValue(fix);
});

function show(shown: Fix = fix) {
  render(
    <ToastProvider>
      <FixCard fix={shown} onChange={() => {}} />
      <input aria-label="elsewhere" />
    </ToastProvider>,
  );
  return screen.getByRole("article");
}

const none = () => {
  expect(api.approveFix).not.toHaveBeenCalled();
  expect(api.rejectFix).not.toHaveBeenCalled();
  expect(screen.queryByLabelText("Replacement text")).not.toBeInTheDocument();
};

test("A approves the focused fix, says so, and keeps the focus on it", async () => {
  const card = show();
  card.focus();

  await userEvent.keyboard("a");

  expect(api.approveFix).toHaveBeenCalledWith(7);
  expect(await screen.findByText("Approved the image-alt fix.")).toBeInTheDocument();
  expect(card).toHaveFocus();
});

test("R rejects, also with the focus on a button inside the card", async () => {
  show();
  screen.getByRole("button", { name: "Approve" }).focus();

  await userEvent.keyboard("R");

  expect(api.rejectFix).toHaveBeenCalledWith(7);
  expect(await screen.findByText("Rejected the image-alt fix.")).toBeInTheDocument();
});

test("E opens the editor without typing an e, and Escape returns to the card", async () => {
  const card = show();
  card.focus();

  await userEvent.keyboard("e");
  const input = screen.getByLabelText("Replacement text");
  expect(input).toHaveFocus();
  expect(input).toHaveValue("A red flask");

  await userEvent.keyboard(" bare");
  expect(input).toHaveValue("A red flask bare");
  expect(api.approveFix).not.toHaveBeenCalled();
  expect(api.rejectFix).not.toHaveBeenCalled();

  await userEvent.keyboard("{Escape}");
  expect(screen.queryByLabelText("Replacement text")).not.toBeInTheDocument();
  expect(card).toHaveFocus();
});

test("the keys do nothing while the focus is elsewhere", async () => {
  show();

  await userEvent.keyboard("aer");
  await userEvent.type(screen.getByLabelText("elsewhere"), "aer");

  none();
});

test("shortcuts with a modifier are left to the browser", async () => {
  show().focus();

  await userEvent.keyboard("{Control>}a{/Control}{Meta>}r{/Meta}{Alt>}e{/Alt}");

  none();
});

test("a fix with no proposal ignores the keys", async () => {
  show({ ...fix, proposed_attributes: null }).focus();

  await userEvent.keyboard("aer");

  none();
});

test("a colour fix cannot be edited with E", async () => {
  show({
    ...fix,
    contrast: {
      old_color: "#999999",
      new_color: "#767676",
      background: "#ffffff",
      old_ratio: 2.85,
      new_ratio: 4.54,
      required_ratio: 4.5,
      delta_e: 8,
      important: false,
    },
  }).focus();

  await userEvent.keyboard("e");

  none();
});

test("the buttons show their keys but keep plain names", () => {
  show();

  for (const [name, key] of [["Approve", "A"], ["Edit", "E"], ["Reject", "R"]]) {
    expect(screen.getByRole("button", { name })).toHaveAttribute("aria-keyshortcuts", key);
    expect(screen.getByRole("button", { name })).toHaveTextContent(`${name}${key}`);
  }
});

test("a failure is shown on the card and as a notification that can be dismissed", async () => {
  vi.mocked(api.approveFix).mockRejectedValue(new Error("A job is running."));
  show().focus();

  await userEvent.keyboard("a");

  expect(await screen.findByRole("alert")).toHaveTextContent("A job is running.");
  expect(screen.getByRole("status", { name: "Notifications" })).toHaveTextContent("image-alt: A job is running.");
  await userEvent.click(screen.getByRole("button", { name: "Dismiss notification" }));
  await vi.waitFor(() => expect(screen.queryByText("image-alt: A job is running.")).not.toBeInTheDocument());
});

test("before and after switch the element's HTML", async () => {
  show();
  const after = screen.getByRole("button", { name: "After" });

  await userEvent.click(after);

  expect(after).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByText('<img id="photo" src="a.png" alt="A red flask">')).toBeInTheDocument();
});

test("reasoning opens and closes", async () => {
  show();
  const toggle = screen.getByRole("button", { name: "Reasoning" });
  expect(toggle).toHaveAttribute("aria-expanded", "false");

  await userEvent.click(toggle);

  expect(toggle).toHaveAttribute("aria-expanded", "true");
});
