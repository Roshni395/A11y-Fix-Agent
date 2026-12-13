import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getScan, startFix, type Scan } from "../api";
import RuleChart from "../components/charts/RuleChart";
import ErrorMessage from "../components/ErrorMessage";
import ImpactBadge from "../components/ImpactBadge";
import MaxElementsInput from "../components/MaxElementsInput";
import PageHeader from "../components/PageHeader";
import { EmptyState, Loading, Stat } from "../components/States";
import { count, parseMax } from "../lib/plural";
import { groupByImpact, groupByRule, totalElements } from "../lib/violations";

export default function ScanPage() {
  const id = Number(useParams().scanId);
  const [scan, setScan] = useState<Scan>();
  const [error, setError] = useState("");
  const [max, setMax] = useState("5");
  const [starting, setStarting] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    getScan(id).then(setScan, (failure: Error) => setError(failure.message));
  }, [id]);

  if (!scan) return error ? <ErrorMessage message={error} /> : <Loading />;

  function startFixing() {
    setStarting(true);
    setError("");
    startFix(id, parseMax(max)).then(
      () => navigate(`/scan/${id}/fix`),
      (failure: Error) => {
        setError(failure.message);
        setStarting(false);
      },
    );
  }

  const rules = groupByRule(scan.violations);
  const total = totalElements(scan.violations);
  const severe = totalElements(scan.violations.filter((v) => v.impact === "critical" || v.impact === "serious"));
  return (
    <div className="space-y-6">
      <PageHeader title={`Scan ${scan.scan_id}`}>
        <p className="break-all">{scan.final_url}</p>
      </PageHeader>
      {scan.warnings.map((warning) => (
        <p key={warning} className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {warning}
        </p>
      ))}

      <dl className="grid gap-4 sm:grid-cols-3">
        <Stat label="Total issues" value={total} note="Failing elements" />
        <Stat label="Critical or serious" value={severe} note="Fix these first" />
        <Stat label="Rules passed" value={scan.passes_count} note="axe rules with no failures" />
      </dl>
      <p className="text-sm text-slate-600">
        {count(rules.length, "rule")} failed on {count(total, "element")}. {count(scan.passes_count, "rule")} passed.
      </p>

      {error && <ErrorMessage message={error} />}
      <div className="card flex flex-wrap items-center gap-3">
        <MaxElementsInput value={max} onChange={setMax} />
        <button type="button" onClick={startFixing} disabled={starting} className="btn btn-primary">
          {starting ? "Starting…" : "Fix with AI"}
        </button>
        <Link to={`/scan/${id}/review`} className="btn btn-secondary">
          Review fixes
        </Link>
      </div>

      {rules.length === 0 ? (
        <EmptyState title="No violations found">Automated checks cannot find every problem.</EmptyState>
      ) : (
        <>
          <RuleChart rules={rules} />
          {groupByImpact(rules).map(([impact, group]) => (
            <section key={impact} aria-labelledby={`impact-${impact}`} className="space-y-3">
              <h2 id={`impact-${impact}`} className="flex items-center gap-2 text-lg font-bold">
                <ImpactBadge impact={impact} />
                <span className="text-sm font-medium text-slate-600">{count(group.length, "rule")}</span>
              </h2>
              <ul className="card divide-y divide-slate-100 !py-1">
                {group.map((rule) => (
                  <li key={rule.rule_id} className="py-3">
                    <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                      <a href={rule.help_url} target="_blank" rel="noreferrer" className="link inline-block py-0.5">
                        {rule.rule_id}
                        <span className="sr-only"> (help, opens in a new tab)</span>
                      </a>
                      <span className="text-sm font-semibold tabular-nums">{count(rule.count, "element")}</span>
                    </div>
                    <p className="text-sm text-slate-600">{rule.help}</p>
                    <details className="mt-1 text-sm">
                      <summary className="inline-block py-1 text-slate-700">Show selectors</summary>
                      <ul className="mt-1 space-y-1">
                        {rule.nodes.map((node, index) => (
                          <li key={index}>
                            <code className="break-all rounded bg-slate-100 px-1.5 py-0.5 text-xs">{node.selector}</code>
                          </li>
                        ))}
                      </ul>
                    </details>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </>
      )}
    </div>
  );
}
