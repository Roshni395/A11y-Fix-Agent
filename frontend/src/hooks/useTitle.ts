import { useEffect } from "react";

/** Names the browser tab after the page (WCAG 2.4.2). */
export function useTitle(title: string) {
  useEffect(() => {
    document.title = `${title} · A11y Fix Agent`;
  }, [title]);
}
