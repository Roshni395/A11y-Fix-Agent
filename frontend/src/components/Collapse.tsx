import { motion } from "framer-motion";
import { ChevronDown } from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import { useReducedMotion } from "../hooks/useReducedMotion";

/** A section that opens and closes smoothly. Closed content cannot be reached. */
export default function Collapse({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const reduce = useReducedMotion();
  const id = useId();
  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="inline-flex min-h-8 items-center gap-1 rounded-lg text-sm font-semibold text-accent-text"
      >
        <ChevronDown aria-hidden="true" className={`size-4 transition-transform ${open ? "rotate-180" : ""}`} />
        {label}
      </button>
      <motion.div
        id={id}
        className="overflow-hidden"
        initial={false}
        animate={open ? { height: "auto", visibility: "visible" } : { height: 0, visibility: "hidden" }}
        transition={{ duration: reduce ? 0 : 0.25 }}
        style={{ visibility: "hidden", height: 0 }}
      >
        {children}
      </motion.div>
    </div>
  );
}
