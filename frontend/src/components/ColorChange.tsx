import type { Contrast } from "../api";

function Swatch({ label, color, ratio, background }: { label: string; color: string; ratio: number; background: string }) {
  return (
    <div className="space-y-1 text-sm">
      <div className="text-slate-600">{label}</div>
      <div
        aria-hidden="true"
        className="rounded border border-slate-300 px-3 py-2 text-lg font-semibold"
        style={{ color, backgroundColor: background }}
      >
        Aa
      </div>
      <div>
        <code>{color}</code> · {ratio}:1
      </div>
    </div>
  );
}

export default function ColorChange({ contrast }: { contrast: Contrast }) {
  return (
    <div className="space-y-1">
      <div className="flex gap-4">
        <Swatch label="Before" color={contrast.old_color} ratio={contrast.old_ratio} background={contrast.background} />
        <Swatch label="After" color={contrast.new_color} ratio={contrast.new_ratio} background={contrast.background} />
      </div>
      <p className="text-xs text-slate-600">
        Needs {contrast.required_ratio}:1 on <code>{contrast.background}</code>. Colour difference (ΔE 2000):{" "}
        {contrast.delta_e}.{contrast.important && " Set with !important to beat the page's own style."}
      </p>
    </div>
  );
}
