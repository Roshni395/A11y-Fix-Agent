import { useState } from "react";
import type { Fix } from "../api";
import { withAttributes } from "../lib/markup";
import { attributesFor } from "../lib/fixes";

/** The element's HTML, switched between as found and as fixed. */
export default function BeforeAfter({ fix }: { fix: Fix }) {
  const [after, setAfter] = useState(false);
  // A colour fix has its own before/after, on the swatches.
  const attributes = fix.contrast ? null : attributesFor(fix);
  if (!attributes) {
    return <pre className="whitespace-pre-wrap break-all rounded-xl bg-subtle p-3 text-xs">{fix.original_html}</pre>;
  }
  const fixed =
    withAttributes(fix.original_html, attributes) ??
    `${fix.original_html}\n\nSets ${Object.entries(attributes).map(([name, value]) => `${name}="${value}"`).join(" ")}`;
  return (
    <div className="space-y-2">
      <div role="group" aria-label="Show the element" className="inline-flex rounded-xl border border-field bg-card p-0.5">
        {[false, true].map((value) => (
          <button
            key={String(value)}
            type="button"
            aria-pressed={after === value}
            onClick={() => setAfter(value)}
            className="min-h-7 rounded-lg px-3 py-1 text-xs font-semibold text-muted aria-pressed:bg-primary aria-pressed:text-on-primary"
          >
            {value ? "After" : "Before"}
          </button>
        ))}
      </div>
      <pre className={`whitespace-pre-wrap break-all rounded-xl border-l-4 bg-subtle p-3 text-xs ${after ? "border-l-good" : "border-l-critical"}`}>
        {after ? fixed : fix.original_html}
      </pre>
    </div>
  );
}
