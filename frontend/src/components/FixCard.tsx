import { useState } from "react";
import { approveFix, assetUrl, editFix, rejectFix, type Decision, type Fix } from "../api";
import { canEdit, canReview, isDecorative, proposedText } from "../lib/fixes";
import ColorChange from "./ColorChange";
import ErrorMessage from "./ErrorMessage";
import StatusBadge from "./StatusBadge";

/** The agent's confidence; the number carries it, the bar is a picture of it. */
function Confidence({ value }: { value: number }) {
  return (
    <span className="flex items-center gap-2">
      <span aria-hidden="true" className="h-2 w-full max-w-40 overflow-hidden rounded-full bg-slate-200">
        <span className="block h-full rounded-full bg-indigo-700" style={{ width: `${value * 100}%` }} />
      </span>
      <span className="font-semibold tabular-nums">{value.toFixed(2)}</span>
    </span>
  );
}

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
    <article className="card min-w-0 space-y-4" aria-label={`${fix.rule_id} ${fix.selector}`}>
      <header className="flex flex-wrap items-center gap-2">
        <StatusBadge status={fix.status} />
        <h2 className="font-semibold">{fix.rule_id}</h2>
        <span className="ml-auto text-sm text-slate-600">{DECISION_LABEL[fix.review_decision]}</span>
      </header>

      <div className="flex flex-col gap-4 sm:flex-row">
        {fix.screenshot_url && (
          <img
            src={assetUrl(fix.screenshot_url)}
            alt="Screenshot of the element"
            className="checkerboard size-24 shrink-0 rounded-lg border border-slate-200 object-contain sm:size-32"
          />
        )}
        <div className="min-w-0 flex-1 space-y-2">
          <pre className="rounded-lg bg-slate-100 p-3 text-xs whitespace-pre-wrap break-all">
            {fix.original_html}
          </pre>
          {fix.contrast && <ColorChange contrast={fix.contrast} />}
          {proposed && !fix.contrast && (
            <p className="rounded-lg border border-indigo-100 bg-indigo-50 px-3 py-2">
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
            <dd>
              <Confidence value={fix.confidence} />
            </dd>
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
            className="input min-w-0 flex-1 basis-60"
          />
          <button type="submit" disabled={busy} className="btn btn-primary">
            {busy ? "Checking with axe…" : "Save and re-verify"}
          </button>
          <button type="button" onClick={() => setEditing(false)} className="btn btn-secondary">
            Cancel
          </button>
        </form>
      ) : (
        canReview(fix) && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => act(() => approveFix(fix.id))}
              className="btn btn-primary"
            >
              {busy ? "Checking…" : "Approve"}
            </button>
            {canEdit(fix) && (
              <button type="button" disabled={busy} onClick={startEditing} className="btn btn-secondary">
                Edit
              </button>
            )}
            <button
              type="button"
              disabled={busy}
              onClick={() => act(() => rejectFix(fix.id))}
              className="btn btn-danger"
            >
              Reject
            </button>
          </div>
        )
      )}
    </article>
  );
}
