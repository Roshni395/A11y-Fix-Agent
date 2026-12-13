import { useEffect, useState } from "react";

/** Lets Escape put a hover tooltip away without moving the pointer (WCAG 1.4.13). */
export function useDismissableTooltip() {
  const [dismissed, setDismissed] = useState(false);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setDismissed(true);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return {
    tooltip: { active: dismissed ? false : undefined },
    reset: () => setDismissed(false),
  };
}

export const TOOLTIP_STYLE = {
  contentStyle: {
    background: "var(--card)",
    border: "1px solid var(--field)",
    borderRadius: 12,
    color: "var(--ink)",
    fontSize: 13,
  },
  itemStyle: { color: "var(--ink)" },
  labelStyle: { color: "var(--ink)", fontWeight: 600 },
  cursor: { fill: "var(--subtle)" },
  isAnimationActive: false,
};
