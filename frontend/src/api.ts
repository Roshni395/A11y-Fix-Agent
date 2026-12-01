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
