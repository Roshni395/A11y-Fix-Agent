/** Chart colours. The severity set was checked for colour-blind separation and 3:1
 * contrast on white; severity is also written beside every bar. */
export const ACCENT = "#4338ca";
export const MUTED = "#64748b";
export const INK = "#334155";

export const SEVERITY: Record<string, string> = {
  critical: "#b4232f",
  serious: "#e8710a",
  moderate: "#7c6f00",
  minor: "#2a78d6",
};

export const severityColor = (impact: string | null) => SEVERITY[impact ?? ""] ?? MUTED;
