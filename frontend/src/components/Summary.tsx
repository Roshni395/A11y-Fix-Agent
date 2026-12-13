import type { Count, Fix, FixSummary } from "../api";
import { reviewTally, verifiedCounts } from "../lib/fixes";
import { count } from "../lib/plural";
import Bars from "./charts/Bars";
import { DataTable } from "./charts/ChartCard";
import CountUp from "./CountUp";

function Figure({ label, figure }: { label: string; figure: Count }) {
  return (
    <div>
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="text-4xl font-bold tabular-nums">
        <CountUp value={figure.elements} />
      </dd>
      <dd className="text-xs text-muted">
        {count(figure.elements, "element")} in {count(figure.rules, "rule")}
      </dd>
    </div>
  );
}

export default function Summary({ summary, fixes }: { summary?: FixSummary; fixes: Fix[] }) {
  const tally = reviewTally(fixes);
  const verified = verifiedCounts(fixes);
  return (
    <section aria-label="Before and after" className="card edge space-y-4 border-l-teal">
      {summary && (
        <>
          <dl className="grid gap-4 sm:grid-cols-3">
            <Figure label="Before" figure={summary.violations_before} />
            <Figure label="After the agent run" figure={summary.violations_after} />
            <div>
              <dt className="text-sm text-muted">Fixed by the agent</dt>
              <dd className="text-4xl font-bold tabular-nums text-good-ink">
                <CountUp value={verified.fixed} />
              </dd>
              <dd className="text-xs text-muted">
                + {verified.resolved} resolved by other fixes · {count(summary.total_tokens, "token")}
              </dd>
            </div>
          </dl>
          <p className="text-xs text-muted">
            Measured on the page as reopened for the run. Fixes you approve later are checked one by one and are not
            added to the &quot;after&quot; figure.
          </p>
          <div aria-hidden="true" className="max-w-md">
            <Bars
              data={[
                { name: "Before", elements: summary.violations_before.elements },
                { name: "After", elements: summary.violations_after.elements },
              ]}
              series={[{ key: "elements", name: "Failing elements", color: "var(--primary)" }]}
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
