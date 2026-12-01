import { useId } from "react";

export default function MaxElementsInput({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="text-sm">
        Max elements
      </label>
      <input
        id={id}
        type="number"
        min={1}
        value={value}
        placeholder="all"
        onChange={(event) => onChange(event.target.value)}
        className="w-20 rounded border border-slate-300 px-2 py-2"
      />
    </div>
  );
}
