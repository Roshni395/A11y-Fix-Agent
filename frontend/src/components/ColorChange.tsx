import { CircleCheck, CircleX } from "lucide-react";
import { useState } from "react";
import type { Contrast } from "../api";
import { contrastRatio } from "../lib/contrast";

type Side = "before" | "after";

/** The two colours as buttons, each with its ratio worked out here; the sample shows the
 * one that is pressed. */
export default function ColorChange({ contrast }: { contrast: Contrast }) {
  const [side, setSide] = useState<Side>("after");
  const { background, required_ratio: required } = contrast;
  const sides = {
    before: { label: "Before", color: contrast.old_color, stored: contrast.old_ratio },
    after: { label: "After", color: contrast.new_color, stored: contrast.new_ratio },
  };
  return (
    <div className="space-y-2">
      <div role="group" aria-label="Preview colour" className="grid grid-cols-2 gap-3">
        {(Object.keys(sides) as Side[]).map((key) => {
          const { label, color, stored } = sides[key];
          const ratio = contrastRatio(color, background) ?? stored;
          const passes = ratio >= required;
          const Icon = passes ? CircleCheck : CircleX;
          return (
            <button
              key={key}
              type="button"
              aria-pressed={side === key}
              onClick={() => setSide(key)}
              className="space-y-1.5 rounded-xl border-2 border-line bg-card p-2.5 text-left text-sm transition-colors hover:bg-subtle aria-pressed:border-accent-text"
            >
              <span className="flex items-center gap-2 font-semibold">
                <span aria-hidden="true" className="size-6 rounded-md border border-field" style={{ backgroundColor: color }} />
                {label}
              </span>
              <code className="block">{color}</code>
              <span className={`badge !normal-case ${passes ? "bg-good-soft text-good-ink" : "bg-critical-soft text-critical-ink"}`}>
                <Icon aria-hidden="true" className="size-3.5" />
                {Number(ratio.toFixed(2))}:1 {passes ? "passes" : "fails"}
              </span>
            </button>
          );
        })}
      </div>
      {/* The colours found on the scanned page, which may well fail contrast. */}
      <div
        aria-hidden="true"
        data-sample
        className="rounded-xl border border-field px-4 py-3 text-center text-lg font-semibold transition-colors"
        style={{ color: sides[side].color, backgroundColor: background }}
      >
        Aa The quick brown fox
      </div>
      <p className="text-xs text-muted">
        Needs {required}:1 on <code>{background}</code>. Colour difference (ΔE 2000): {contrast.delta_e}.
        {contrast.important && " Set with !important to beat the page's own style."}
      </p>
    </div>
  );
}
