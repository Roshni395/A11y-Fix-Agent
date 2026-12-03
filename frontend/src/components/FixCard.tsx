import { useState } from "react";
import { approveFix, assetUrl, editFix, rejectFix, type Decision, type Fix, type Status } from "../api";
import { canEdit, canReview, isDecorative, proposedText } from "../lib/fixes";
import ColorChange from "./ColorChange";
import ErrorMessage from "./ErrorMessage";

const STATUS_STYLE: Record<Status, string> = {
  verified: "bg-green-100 text-green-800",
  needs_review: "bg-amber-100 text-amber-900",
  failed: "bg-red-100 text-red-800",
  third_party: "bg-purple-100 text-purple-800",
  not_supported: "bg-slate-100 text-slate-700",
  not_attempted: "bg-slate-100 text-slate-700",
};

const DECISION_LABEL: Record<Decision, string> = {
  pending: "Not reviewed",
  approved: "Approved",
  edited: "Edited",
  rejected: "Rejected",
};

export default function FixCard({ fix, onChange }: { fix: Fix; onChange: (fix: Fix) => void }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function act(action: () => Promise<Fix>) {
    setBusy(true);
    setError("");
    try {
      onChange(await action());
      setEditing(false);
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const startEditing = () => {
    setText(fix.edited_text ?? proposedText(fix));
    setEditing(true);
  };
  const proposed = fix.proposed_attributes;

  return (
    <article className="space-y-3 rounded border border-slate-200 bg-white p-4" aria-label={`${fix.rule_id} ${fix.selector}`}>
      <header className="flex flex-wrap items-center gap-2">
        <span className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_STYLE[fix.status]}`}>
          {fix.status.replace("_", " ")}
        </span>
        <span className="font-medium">{fix.rule_id}</span>
        <span className="ml-auto text-sm text-slate-600">{DECISION_LABEL[fix.review_decision]}</span>
      </header>

      <div className="flex gap-4">
        {fix.screenshot_url && (
          <img
            src={assetUrl(fix.screenshot_url)}
            alt="Screenshot of the element"
            className="size-24 shrink-0 rounded border border-slate-200 bg-slate-100 object-contain"
          />
        )}
        <div className="min-w-0 flex-1 space-y-2">
          <pre className="overflow-x-auto rounded bg-slate-100 p-2 text-xs whitespace-pre-wrap break-all">
            {fix.original_html}
          </pre>
          {fix.contrast && <ColorChange contrast={fix.contrast} />}
          {proposed && !fix.contrast && (
            <p>
              <span className="text-sm text-slate-600">Proposed: </span>
              {isDecorative(fix) ? (
                <em>decorative (no text alternative)</em>
              ) : (
                <strong>{proposedText(fix)}</strong>
              )}
            </p>
          )}
          {fix.edited_text !== null && fix.review_decision === "edited" && (
            <p>
              <span className="text-sm text-slate-600">Your text: </span>
              <strong>{fix.edited_text || "decorative (no text alternative)"}</strong>
            </p>
          )}
        </div>
      </div>

      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
        {fix.role && (
          <>
            <dt className="text-slate-600">Role</dt>
            <dd>{fix.role}</dd>
          </>
        )}
        {fix.confidence !== null && (
          <>
            <dt className="text-slate-600">Confidence</dt>
            <dd>{fix.confidence.toFixed(2)}</dd>
          </>
        )}
        {fix.reasoning && (
          <>
            <dt className="text-slate-600">Reasoning</dt>
            <dd>{fix.reasoning}</dd>
          </>
        )}
        {fix.reason && (
          <>
            <dt className="text-slate-600">Note</dt>
            <dd>{fix.reason}</dd>
          </>
        )}
      </dl>

      {error && <ErrorMessage message={error} />}

      {editing ? (
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            act(() => editFix(fix.id, text));
          }}
        >
          <label className="sr-only" htmlFor={`edit-${fix.id}`}>
            Replacement text
          </label>
          <input
            id={`edit-${fix.id}`}
            value={text}
            onChange={(event) => setText(event.target.value)}
            className="min-w-60 flex-1 rounded border border-slate-300 px-3 py-1.5"
          />
          <button type="submit" disabled={busy} className="rounded bg-blue-700 px-3 py-1.5 text-white disabled:opacity-50">
            {busy ? "Checking with axe…" : "Save and re-verify"}
          </button>
          <button type="button" onClick={() => setEditing(false)} className="rounded border border-slate-300 px-3 py-1.5">
            Cancel
          </button>
        </form>
      ) : (
        canReview(fix) && (
          <div className="flex gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => act(() => approveFix(fix.id))}
              className="rounded bg-green-700 px-3 py-1.5 text-white disabled:opacity-50"
            >
              {busy ? "Checking…" : "Approve"}
            </button>
            {canEdit(fix) && (
              <button type="button" disabled={busy} onClick={startEditing} className="rounded border border-slate-300 px-3 py-1.5">
                Edit
              </button>
            )}
            <button
              type="button"
              disabled={busy}
              onClick={() => act(() => rejectFix(fix.id))}
              className="rounded border border-red-300 px-3 py-1.5 text-red-800 disabled:opacity-50"
            >
              Reject
            </button>
          </div>
        )
      )}
    </article>
  );
}
