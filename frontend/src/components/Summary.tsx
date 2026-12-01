import type { Count, Fix, FixSummary } from "../api";
import { reviewTally } from "../lib/fixes";

function Figure({ label, count }: { label: string; count: Count }) {
  return (
    <div>
      <dt className="text-sm text-slate-600">{label}</dt>
      <dd className="text-2xl font-semibold tabular-nums">{count.elements}</dd>
      <dd className="text-xs text-slate-600">elements in {count.rules} rules</dd>
    </div>
  );
}

export default function Summary({ summary, fixes }: { summary?: FixSummary; fixes: Fix[] }) {
  const tally = reviewTally(fixes);
  return (
    <section aria-label="Before and after" className="space-y-3 rounded border border-slate-200 bg-white p-4">
      {summary && (
        <>
          <dl className="grid grid-cols-3 gap-4">
            <Figure label="Before" count={summary.violations_before} />
            <Figure label="After the agent run" count={summary.violations_after} />
            <div>
              <dt className="text-sm text-slate-600">Fixed by the agent</dt>
              <dd className="text-2xl font-semibold tabular-nums">
                {summary.violations_before.elements - summary.violations_after.elements}
              </dd>
              <dd className="text-xs text-slate-600">{summary.total_tokens} tokens</dd>
            </div>
          </dl>
          <p className="text-xs text-slate-600">
            Measured on the page as reopened for the run. Fixes you approve later are checked one by one and are not
            added to the &quot;after&quot; figure.
          </p>
        </>
      )}
      <p className="text-sm">
        Reviewed: {tally.approved} approved, {tally.edited} edited, {tally.rejected} rejected, {tally.pending} waiting.
      </p>
    </section>
  );
}
