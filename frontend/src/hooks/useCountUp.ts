import { animate } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "./useReducedMotion";

/** Runs a number from where it is to `value`; jumps there when motion is reduced. */
export function useCountUp(value: number, seconds = 0.9): number {
  const reduce = useReducedMotion();
  const [shown, setShown] = useState(reduce ? value : 0);
  const current = useRef(shown);

  useEffect(() => {
    if (reduce) return;
    const controls = animate(current.current, value, {
      duration: seconds,
      ease: "easeOut",
      onUpdate: (latest) => {
        current.current = latest;
        setShown(latest);
      },
    });
    return () => controls.stop();
  }, [value, seconds, reduce]);

  return reduce ? value : Math.round(shown);
}
