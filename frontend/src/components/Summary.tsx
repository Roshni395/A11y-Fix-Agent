import type { Count, Fix, FixSummary } from "../api";
import { reviewTally, verifiedCounts } from "../lib/fixes";
import { count } from "../lib/plural";
import Bars from "./charts/Bars";
import { DataTable } from "./charts/ChartCard";
import { ACCENT } from "./charts/colors";

function Figure({ label, figure }: { label: string; figure: Count }) {
  return (
    <div>
      <dt className="text-sm text-slate-600">{label}</dt>
      <dd className="text-3xl font-bold tabular-nums">{figure.elements}</dd>
      <dd className="text-xs text-slate-600">
        {count(figure.elements, "element")} in {count(figure.rules, "rule")}
      </dd>
    </div>
  );
}

export default function Summary({ summary, fixes }: { summary?: FixSummary; fixes: Fix[] }) {
  const tally = reviewTally(fixes);
  const verified = verifiedCounts(fixes);
  return (
    <section aria-label="Before and after" className="card space-y-4">
      {summary && (
        <>
          <dl className="grid gap-4 sm:grid-cols-3">
            <Figure label="Before" figure={summary.violations_before} />
            <Figure label="After the agent run" figure={summary.violations_after} />
            <div>
              <dt className="text-sm text-slate-600">Fixed by the agent</dt>
              <dd className="text-3xl font-bold tabular-nums">{verified.fixed}</dd>
              <dd className="text-xs text-slate-600">
                + {verified.resolved} resolved by other fixes · {count(summary.total_tokens, "token")}
              </dd>
            </div>
          </dl>
          <p className="text-xs text-slate-600">
            Measured on the page as reopened for the run. Fixes you approve later are checked one by one and are not
            added to the &quot;after&quot; figure.
          </p>
          <div aria-hidden="true" className="max-w-md">
            <Bars
              data={[
                { name: "Before", elements: summary.violations_before.elements },
                { name: "After", elements: summary.violations_after.elements },
              ]}
              series={[{ key: "elements", name: "Failing elements", color: ACCENT }]}
              height={180}
            />
          </div>
          <DataTable
            caption="Failing elements before and after"
            table={{
              headers: ["When", "Elements", "Rules"],
              rows: [
                ["Before the run", summary.violations_before.elements, summary.violations_before.rules],
                ["After the run", summary.violations_after.elements, summary.violations_after.rules],
              ],
            }}
          />
        </>
      )}
      <p className="text-sm">
        Reviewed: {tally.approved} approved, {tally.edited} edited, {tally.rejected} rejected, {tally.pending} waiting.
      </p>
    </section>
  );
}
