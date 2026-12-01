import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import * as api from "../api";
import FixPage from "./FixPage";

vi.mock("../api", async (original) => ({
  ...(await original<typeof import("../api")>()),
  getLatestJob: vi.fn(),
  getJob: vi.fn(),
  startFix: vi.fn(),
  cancelJob: vi.fn(),
}));

const job = (status: api.Job["status"], done = 0, total = 5): api.Job => ({
  job_id: "j1",
  scan_id: 2,
  status,
  progress: { done, total },
  summary: null,
  error: null,
});

function show() {
  render(
    <MemoryRouter initialEntries={["/scan/2/fix"]}>
      <Routes>
        <Route path="/scan/:scanId/fix" element={<FixPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

test("shows the limited total and a cancel button while queued", async () => {
  vi.mocked(api.getLatestJob).mockResolvedValue(job("queued"));
  vi.mocked(api.getJob).mockResolvedValue(job("queued"));

  show();

  expect(await screen.findByText(/Waiting to start/)).toHaveTextContent("0 of 5 elements");
  expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();
  expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuemax", "5");
});

test("cancel stops the job and offers the partial review", async () => {
  vi.mocked(api.getLatestJob).mockResolvedValue(job("running", 2));
  vi.mocked(api.getJob).mockResolvedValue(job("running", 2));
  vi.mocked(api.cancelJob).mockResolvedValue(job("cancelled", 2));
  show();

  await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));

  expect(api.cancelJob).toHaveBeenCalledWith("j1");
  expect(await screen.findByText(/Cancelled\./)).toHaveTextContent("2 of 5 elements");
  expect(screen.queryByRole("button", { name: "Cancel" })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Review fixes" })).toBeInTheDocument();
});

test("one element is singular", async () => {
  vi.mocked(api.getLatestJob).mockResolvedValue(job("done", 1, 1));

  show();

  expect(await screen.findByText(/Finished/)).toHaveTextContent("1 of 1 element.");
});
