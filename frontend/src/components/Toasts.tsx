import { AnimatePresence, motion } from "framer-motion";
import { CircleCheck, CircleX, X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useReducedMotion } from "../hooks/useReducedMotion";

type Kind = "success" | "error";
type Toast = { id: number; kind: Kind; text: string };
type Notify = (kind: Kind, text: string) => void;

const Context = createContext<Notify>(() => {});
export const useToast = () => useContext(Context);

const SHOWN_MS = 6000;

function Item({ toast, dismiss }: { toast: Toast; dismiss: (id: number) => void }) {
  const [held, setHeld] = useState(false);
  const reduce = useReducedMotion();
  // Errors stay until dismissed; good news leaves by itself, unless it is being read.
  useEffect(() => {
    if (toast.kind === "error" || held) return;
    const timer = window.setTimeout(() => dismiss(toast.id), SHOWN_MS);
    return () => window.clearTimeout(timer);
  }, [toast, held, dismiss]);
  const Icon = toast.kind === "success" ? CircleCheck : CircleX;
  return (
    <motion.div
      layout={!reduce}
      initial={reduce ? false : { opacity: 0, x: 40 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: reduce ? 0 : 0.2 }}
      onMouseEnter={() => setHeld(true)}
      onMouseLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={() => setHeld(false)}
      className={`card edge pointer-events-auto flex items-start gap-3 !p-3 ${
        toast.kind === "success" ? "border-l-good" : "border-l-critical"
      }`}
    >
      <Icon aria-hidden="true" className={`mt-0.5 size-5 shrink-0 ${toast.kind === "success" ? "text-good-ink" : "text-critical-ink"}`} />
      <p className="min-w-0 flex-1 break-words text-sm font-medium">{toast.text}</p>
      <button
        type="button"
        onClick={() => dismiss(toast.id)}
        aria-label="Dismiss notification"
        className="grid size-6 shrink-0 place-items-center rounded text-muted hover:bg-subtle"
      >
        <X aria-hidden="true" className="size-4" />
      </button>
    </motion.div>
  );
}

export default function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const next = useRef(0);
  const notify = useCallback<Notify>((kind, text) => {
    const id = next.current++;
    setToasts((current) => [...current.slice(-2), { id, kind, text }]);
  }, []);
  const dismiss = useCallback((id: number) => setToasts((current) => current.filter((t) => t.id !== id)), []);
  return (
    <Context.Provider value={notify}>
      {children}
      {/* Always present, so that what is added to it is announced. */}
      <div
        role="status"
        aria-label="Notifications"
        className="pointer-events-none fixed inset-x-4 bottom-4 z-20 flex flex-col gap-2 sm:left-auto sm:w-80"
      >
        <AnimatePresence>
          {toasts.map((toast) => (
            <Item key={toast.id} toast={toast} dismiss={dismiss} />
          ))}
        </AnimatePresence>
      </div>
    </Context.Provider>
  );
}
