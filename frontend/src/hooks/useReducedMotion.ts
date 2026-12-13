import { useSyncExternalStore } from "react";

const QUERY = "(prefers-reduced-motion: reduce)";

function subscribe(changed: () => void) {
  const media = window.matchMedia?.(QUERY);
  media?.addEventListener("change", changed);
  return () => media?.removeEventListener("change", changed);
}

/** Whether the person has asked for no animations. */
export const useReducedMotion = () =>
  useSyncExternalStore(subscribe, () => window.matchMedia?.(QUERY).matches ?? false);
