import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import * as api from "../api";
import ScanPage from "./ScanPage";

vi.mock("../api", async (original) => ({
  ...(await original<typeof import("../api")>()),
  getScan: vi.fn(),
  startFix: vi.fn(),
}));

const scan = {
  scan_id: 3,
  url: "https://example.com",
  final_url: "https://example.com/",
  created_at: "",
  warnings: [],
  passes_count: 1,
  violations: [
    {
      rule_id: "image-alt",
      impact: "critical",
      wcag_tags: [],
      help: "Images must have alt text",
      help_url: "https://example.com/help",
      nodes: [{ selector: "img", html: "<img>", failure_summary: "" }],
    },
  ],
};

function show() {
  vi.mocked(api.getScan).mockResolvedValue(scan);
  render(
    <MemoryRouter initialEntries={["/scan/3"]}>
      <Routes>
        <Route path="/scan/:scanId" element={<ScanPage />} />
        <Route path="/scan/:scanId/fix" element={<p>fix page</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

test("uses singular forms for one", async () => {
  show();

  expect(await screen.findByText(/1 rule failed on 1 element\. 1 rule passed\./)).toBeInTheDocument();
  expect(screen.getByText("1 element")).toBeInTheDocument();
});

test("starts a job limited to the number typed, default 5", async () => {
  vi.mocked(api.startFix).mockResolvedValue({} as api.Job);
  show();
  const input = await screen.findByLabelText("Max elements");
  expect(input).toHaveValue(5);

  await userEvent.clear(input);
  await userEvent.type(input, "2");
  await userEvent.click(screen.getByRole("button", { name: "Fix with AI" }));

  expect(api.startFix).toHaveBeenCalledWith(3, 2);
  expect(await screen.findByText("fix page")).toBeInTheDocument();
});

test("an empty box means all elements", async () => {
  vi.mocked(api.startFix).mockResolvedValue({} as api.Job);
  show();

  await userEvent.clear(await screen.findByLabelText("Max elements"));
  await userEvent.click(screen.getByRole("button", { name: "Fix with AI" }));

  expect(api.startFix).toHaveBeenCalledWith(3, null);
});
