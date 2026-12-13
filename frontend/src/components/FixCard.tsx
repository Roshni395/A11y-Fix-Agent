import { Check, Pencil, X } from "lucide-react";
import { useRef, useState } from "react";
import { approveFix, assetUrl, editFix, rejectFix, type Decision, type Fix } from "../api";
import { canEdit, canReview, isDecorative, proposedText } from "../lib/fixes";
import { STATUS } from "../lib/status";
import BeforeAfter from "./BeforeAfter";
import Collapse from "./Collapse";
import ColorChange from "./ColorChange";
import ErrorMessage from "./ErrorMessage";
import StatusBadge from "./StatusBadge";
import { useToast } from "./Toasts";

/** The agent's confidence; the number carries it, the bar is a picture of it. */
function Confidence({ value }: { value: number }) {
  return (
    <span className="flex items-center gap-2">
      <span aria-hidden="true" className="h-2.5 w-full max-w-40 overflow-hidden rounded-full bg-subtle">
        <span
          className={`block h-full rounded-full ${value >= 0.7 ? "bg-teal" : "bg-moderate"}`}
          style={{ width: `${value * 100}%` }}
        />
      </span>
      <span className="font-semibold tabular-nums">{value.toFixed(2)}</span>
    </span>
  );
}

const DECISION: Record<Decision, { label: string; badge: string }> = {
  pending: { label: "Not reviewed", badge: "bg-subtle text-muted" },
  approved: { label: "Approved", badge: "bg-good-soft text-good-ink" },
  edited: { label: "Edited", badge: "bg-primary-soft text-accent-text" },
  rejected: { label: "Rejected", badge: "bg-critical-soft text-critical-ink" },
};

function Key({ children }: { children: string }) {
  return (
    <kbd aria-hidden="true" className="kbd">
      {children}
    </kbd>
  );
}

export default function FixCard({ fix, onChange }: { fix: Fix; onChange: (fix: Fix) => void }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const card = useRef<HTMLElement>(null);
  const notify = useToast();

  async function act(action: () => Promise<Fix>, done: string) {
    // The buttons are about to be disabled; keep the focus, and so the keys, on the card.
    card.current?.focus();
    setBusy(true);
    setError("");
    try {
      onChange(await action());
      setEditing(false);
      notify("success", done);
    } catch (failure) {
      setError((failure as Error).message);
      notify("error", `${fix.rule_id}: ${(failure as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  const approve = () => act(() => approveFix(fix.id), `Approved the ${fix.rule_id} fix.`);
  const reject = () => act(() => rejectFix(fix.id), `Rejected the ${fix.rule_id} fix.`);
  const startEditing = () => {
    setText(fix.edited_text ?? proposedText(fix));
    setEditing(true);
  };

  const stopEditing = () => {
    setEditing(false);
    card.current?.focus();
  };

  /** Single keys act only while this card has the focus (WCAG 2.1.4). */
  function onKeyDown(event: React.KeyboardEvent) {
    if (event.ctrlKey || event.metaKey || event.altKey || event.repeat || busy || editing) return;
    if ((event.target as HTMLElement).closest("input, textarea, select") || !canReview(fix)) return;
    const key = event.key.toLowerCase();
    if (key === "a") approve();
    else if (key === "r") reject();
    else if (key === "e" && canEdit(fix)) startEditing();
    else return;
    event.preventDefault();
  }

  const proposed = fix.proposed_attributes;
  const decision = DECISION[fix.review_decision];

  return (
    <article
      ref={card}
      tabIndex={0}
      onKeyDown={onKeyDown}
      className={`card edge min-w-0 space-y-4 ${STATUS[fix.status].edge}`}
      aria-label={`${fix.rule_id} ${fix.selector}`}
    >
      <header className="flex flex-wrap items-center gap-2">
        <StatusBadge status={fix.status} />
        <h2 className="font-semibold">{fix.rule_id}</h2>
        <span className={`badge ml-auto !normal-case ${decision.badge}`}>{decision.label}</span>
      </header>

      <div className="flex flex-col gap-4 sm:flex-row">
        {fix.screenshot_url && (
          <img
            src={assetUrl(fix.screenshot_url)}
            alt="Screenshot of the element"
            className="checkerboard size-24 shrink-0 rounded-xl border border-line object-contain sm:size-32"
          />
        )}
        <div className="min-w-0 flex-1 space-y-3">
          <BeforeAfter fix={fix} />
          {fix.contrast && <ColorChange contrast={fix.contrast} />}
          {proposed && !fix.contrast && (
            <p className="rounded-xl bg-primary-soft px-3 py-2">
              <span className="text-sm text-accent-text">Proposed: </span>
              {isDecorative(fix) ? <em>decorative (no text alternative)</em> : <strong>{proposedText(fix)}</strong>}
            </p>
          )}
          {fix.edited_text !== null && fix.review_decision === "edited" && (
            <p>
              <span className="text-sm text-muted">Your text: </span>
              <strong>{fix.edited_text || "decorative (no text alternative)"}</strong>
            </p>
          )}
        </div>
      </div>

      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
        {fix.role && (
          <>
            <dt className="text-muted">Role</dt>
            <dd>{fix.role}</dd>
          </>
        )}
        {fix.confidence !== null && (
          <>
            <dt className="text-muted">Confidence</dt>
            <dd>
              <Confidence value={fix.confidence} />
            </dd>
          </>
        )}
        {fix.reason && (
          <>
            <dt className="text-muted">Note</dt>
            <dd>{fix.reason}</dd>
          </>
        )}
      </dl>
      {fix.reasoning && (
        <Collapse label="Reasoning">
          <p className="rounded-xl bg-subtle p-3 text-sm">{fix.reasoning}</p>
        </Collapse>
      )}

      {error && <ErrorMessage message={error} />}

      {editing ? (
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            act(() => editFix(fix.id, text), `Saved your text for ${fix.rule_id}.`);
          }}
          onKeyDown={(event) => event.key === "Escape" && stopEditing()}
        >
          <label className="sr-only" htmlFor={`edit-${fix.id}`}>
            Replacement text
          </label>
          <input
            id={`edit-${fix.id}`}
            autoFocus
            value={text}
            onChange={(event) => setText(event.target.value)}
            className="input glow min-w-0 flex-1 basis-60"
          />
          <button type="submit" disabled={busy} className="btn btn-primary">
            {busy ? "Checking with axe…" : "Save and re-verify"}
          </button>
          <button type="button" onClick={stopEditing} className="btn btn-secondary">
            Cancel
          </button>
        </form>
      ) : (
        canReview(fix) && (
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={approve} aria-keyshortcuts="A" className="btn btn-primary">
              <Check aria-hidden="true" className="size-4" />
              {busy ? "Checking…" : "Approve"}
              <Key>A</Key>
            </button>
            {canEdit(fix) && (
              <button type="button" disabled={busy} onClick={startEditing} aria-keyshortcuts="E" className="btn btn-secondary">
                <Pencil aria-hidden="true" className="size-4" />
                Edit
                <Key>E</Key>
              </button>
            )}
            <button type="button" disabled={busy} onClick={reject} aria-keyshortcuts="R" className="btn btn-danger">
              <X aria-hidden="true" className="size-4" />
              Reject
              <Key>R</Key>
            </button>
          </div>
        )
      )}
    </article>
  );
}
