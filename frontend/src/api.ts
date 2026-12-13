const BASE = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

export type ViolationNode = { selector: string; html: string; failure_summary: string };
export type Violation = {
  rule_id: string;
  impact: string | null;
  wcag_tags: string[];
  help: string;
  help_url: string;
  nodes: ViolationNode[];
};
export type Scan = {
  scan_id: number;
  url: string;
  final_url: string;
  created_at: string;
  warnings: string[];
  violations: Violation[];
  passes_count: number;
};

export type Status =
  | "verified"
  | "needs_review"
  | "failed"
  | "third_party"
  | "not_supported"
  | "not_attempted";
export type Decision = "pending" | "approved" | "edited" | "rejected";

export type Contrast = {
  old_color: string;
  new_color: string;
  background: string;
  old_ratio: number;
  new_ratio: number;
  required_ratio: number;
  delta_e: number;
  important: boolean;
};

export type Fix = {
  id: number;
  scan_id: number;
  rule_id: string;
  selector: string;
  role: string | null;
  original_html: string;
  proposed_attributes: Record<string, string> | null;
  confidence: number | null;
  reasoning: string;
  status: Status;
  reason: string;
  screenshot_url: string | null;
  resolved_by_other: boolean;
  contrast: Contrast | null;
  review_decision: Decision;
  edited_text: string | null;
  reviewed_at: string | null;
};

export type Count = { rules: number; elements: number };
export type FixSummary = {
  statuses: Record<Status, number>;
  violations_before: Count;
  violations_after: Count;
  total_tokens: number;
  elements_total: number;
  elements_done: number;
  stopped_reason: string | null;
  warnings: string[];
};
export type Job = {
  job_id: string;
  scan_id: number;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  progress: { done: number; total: number };
  // How many elements have each status so far; missing from an older server.
  statuses?: Partial<Record<Status, number>>;
  summary: FixSummary | null;
  error: { code: string; message: string } | null;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, init);
  } catch {
    throw new ApiError("Cannot reach the server. Is the backend running?", "network", 0);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const error = body?.error;
    throw new ApiError(error?.message ?? response.statusText, error?.code ?? "error", response.status);
  }
  return response.json();
}

export function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export const assetUrl = (path: string) => `${BASE}${path}`;
export const startScan = (url: string) => post<Scan>("/scan", { url });
export const getScan = (id: number) => request<Scan>(`/scan/${id}`);
export type ScanListItem = {
  scan_id: number;
  url: string;
  final_url: string;
  created_at: string;
  issues_before: number;
  issues_after: number | null;
  fix_count: number;
};
export const getScans = () => request<ScanListItem[]>("/scans");

export type EvalVariant = {
  id: string;
  name: string;
  images: number;
  accuracy: number | null;
  unanswered: number | null;
  tokens_per_image: number | null;
};
export type EvalSide = { total: number; variants: EvalVariant[] };
export type EvalRating = {
  id: string;
  name: string;
  n: number;
  accuracy: number;
  usefulness: number;
  made_up: number;
};
export type EvalSummary = {
  model: string;
  labeller: string;
  test: { content: EvalSide; all: EvalSide } | null;
  ratings: { rated: number; set_size: number; variants: EvalRating[] } | null;
};
export const getEvalSummary = () => request<EvalSummary>("/eval/summary");

export const startFix = (scanId: number, maxElements: number | null = null) =>
  post<Job>(`/scan/${scanId}/fix`, maxElements === null ? undefined : { max_elements: maxElements });
export const cancelJob = (jobId: string) => post<Job>(`/jobs/${jobId}/cancel`);
export const getJob = (jobId: string) => request<Job>(`/jobs/${jobId}`);
export const getLatestJob = (scanId: number) => request<Job>(`/scan/${scanId}/job`);
export const getFixes = (scanId: number) => request<Fix[]>(`/scan/${scanId}/fixes`);
export const approveFix = (id: number) => post<Fix>(`/fixes/${id}/approve`);
export const rejectFix = (id: number) => post<Fix>(`/fixes/${id}/reject`);
export const editFix = (id: number, text: string) => post<Fix>(`/fixes/${id}/edit`, { text });

export const GOLD_LABELS = ["decorative", "informative", "functional", "text-image", "complex"] as const;
export type GoldLabel = (typeof GOLD_LABELS)[number] | "skip";
export type GoldLinks = {
  in_link: boolean;
  link_has_own_text: boolean;
  link_to_self: boolean;
  decided_role: "decorative" | "functional" | null;
};
export type GoldCandidate = {
  id: string;
  page_url: string;
  alt: string | null;
  alt_kind: "missing" | "text" | "empty";
  width: number;
  height: number;
  context: Record<string, string>;
  // Missing from an older server, or partly filled.
  links?: Partial<GoldLinks> | null;
  image_url: string;
  screenshot_url: string | null;
};
export type GoldState = {
  candidate: GoldCandidate | null;
  done: number;
  total: number;
  // The roles this name may give; a re-check pass can offer fewer than all five.
  choices?: GoldLabel[];
};

export const getNextGold = (labeller: string) =>
  request<GoldState>(`/gold/next?labeller=${encodeURIComponent(labeller)}`);
export const labelGold = (imageId: string, labeller: string, label: GoldLabel) =>
  post<GoldState>("/gold/labels", { image_id: imageId, labeller, label });
export const undoGold = (labeller: string) => post<GoldState>("/gold/undo", { labeller });

export type RateText = { slot: number; text: string | null };
export type RateItem = {
  image_id: string;
  page_url: string;
  image_url: string;
  screenshot_url: string;
  context: Record<string, string>;
  texts: RateText[];
};
export type RateState = { item: RateItem | null; done: number; total: number; waiting: number };
export type SlotRating = { slot: number; accuracy: number; usefulness: number; made_up: boolean };

export const getNextRating = (rater: string) =>
  request<RateState>(`/eval/next?rater=${encodeURIComponent(rater)}`);
export const sendRatings = (imageId: string, rater: string, ratings: SlotRating[]) =>
  post<RateState>("/eval/ratings", { image_id: imageId, rater, ratings });
