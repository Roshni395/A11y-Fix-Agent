import type { Contrast } from "../api";

function Swatch({ label, color, ratio, background }: { label: string; color: string; ratio: number; background: string }) {
  return (
    <div className="space-y-1 text-sm">
      <div className="font-medium text-slate-600">{label}</div>
      {/* A sample of the colours found on the scanned page, which may well fail contrast. */}
      <div
        aria-hidden="true"
        data-sample
        className="rounded-lg border border-slate-300 px-3 py-3 text-center text-2xl font-semibold"
        style={{ color, backgroundColor: background }}
      >
        Aa
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        <span aria-hidden="true" className="size-4 rounded border border-slate-500" style={{ backgroundColor: color }} />
        <code>{color}</code>
      </div>
      <div>{ratio}:1</div>
    </div>
  );
}

export default function ColorChange({ contrast }: { contrast: Contrast }) {
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-2 gap-3">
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
