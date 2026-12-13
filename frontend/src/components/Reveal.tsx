import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { useReducedMotion } from "../hooks/useReducedMotion";

type Props = { children: ReactNode; delay?: number; className?: string; as?: "div" | "li" };

/** Slides its content in; plain when motion is reduced. */
export default function Reveal({ children, delay = 0, className, as = "div" }: Props) {
  const reduce = useReducedMotion();
  const Plain = as;
  if (reduce) return <Plain className={className}>{children}</Plain>;
  const Moving = motion[as];
  return (
    <Moving
      className={className}
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, delay }}
    >
      {children}
    </Moving>
  );
}
