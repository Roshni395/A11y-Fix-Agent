import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import * as api from "../api";
import type { Fix } from "../api";
import FixCard from "./FixCard";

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
  reason: "Confidence below 0.7; not applied.",
  screenshot_url: "/fixes/7/screenshot",
  resolved_by_other: false,
  contrast: null,
  review_decision: "pending",
  edited_text: null,
  reviewed_at: null,
};

test("shows what a reviewer needs", () => {
  render(<FixCard fix={fix} onChange={() => {}} />);

  expect(screen.getByAltText("Screenshot of the element")).toHaveAttribute("src", expect.stringContaining("/fixes/7/screenshot"));
  expect(screen.getByText('<img id="photo" src="a.png">')).toBeInTheDocument();
  expect(screen.getByText("A red flask")).toBeInTheDocument();
  expect(screen.getByText("informative")).toBeInTheDocument();
  expect(screen.getByText("0.55")).toBeInTheDocument();
  expect(screen.getByText("Looks like a flask.")).toBeInTheDocument();
  expect(screen.getByText("needs review")).toBeInTheDocument();
});

test("approve reports the updated fix", async () => {
  const approved = { ...fix, review_decision: "approved" as const };
  vi.mocked(api.approveFix).mockResolvedValue(approved);
  const onChange = vi.fn();
  render(<FixCard fix={fix} onChange={onChange} />);

  await userEvent.click(screen.getByRole("button", { name: "Approve" }));

  expect(api.approveFix).toHaveBeenCalledWith(7);
  expect(onChange).toHaveBeenCalledWith(approved);
});

test("edit sends the new text, and shows why axe refused it", async () => {
  vi.mocked(api.editFix).mockRejectedValue(new Error("axe still fails: no name"));
  const onChange = vi.fn();
  render(<FixCard fix={fix} onChange={onChange} />);

  await userEvent.click(screen.getByRole("button", { name: "Edit" }));
  const input = screen.getByLabelText("Replacement text");
  expect(input).toHaveValue("A red flask");
  await userEvent.clear(input);
  await userEvent.type(input, "Steel bottle");
  await userEvent.click(screen.getByRole("button", { name: "Save and re-verify" }));

  expect(api.editFix).toHaveBeenCalledWith(7, "Steel bottle");
  expect(await screen.findByRole("alert")).toHaveTextContent("axe still fails: no name");
  expect(onChange).not.toHaveBeenCalled();
});

test("reject reports the updated fix", async () => {
  const rejected = { ...fix, review_decision: "rejected" as const };
  vi.mocked(api.rejectFix).mockResolvedValue(rejected);
  const onChange = vi.fn();
  render(<FixCard fix={fix} onChange={onChange} />);

  await userEvent.click(screen.getByRole("button", { name: "Reject" }));

  expect(onChange).toHaveBeenCalledWith(rejected);
});

test("a fix with no proposal has no review buttons", () => {
  render(<FixCard fix={{ ...fix, proposed_attributes: null, status: "not_supported" }} onChange={() => {}} />);

  expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
});

test("a colour fix shows both colours, both ratios and no Edit button", () => {
  const colour: Fix = {
    ...fix,
    rule_id: "color-contrast",
    role: null,
    confidence: null,
    screenshot_url: null,
    status: "verified",
    proposed_attributes: { style: "color: #767676" },
    contrast: {
      old_color: "#999999",
      new_color: "#767676",
      background: "#ffffff",
      old_ratio: 2.85,
      new_ratio: 4.54,
      required_ratio: 4.5,
      delta_e: 8.12,
      important: false,
    },
  };

  render(<FixCard fix={colour} onChange={() => {}} />);

  expect(screen.getByText("#999999")).toBeInTheDocument();
  expect(screen.getByText("#767676")).toBeInTheDocument();
  expect(screen.getByText(/2\.85:1/)).toBeInTheDocument();
  expect(screen.getByText(/4\.54:1/)).toBeInTheDocument();
  expect(screen.getByText(/Needs 4\.5:1/)).toHaveTextContent("ΔE 2000): 8.12");
  expect(screen.getByRole("button", { name: "Approve" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
});
