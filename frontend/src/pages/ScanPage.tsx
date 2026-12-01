import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getScan, type Scan } from "../api";
import ErrorMessage from "../components/ErrorMessage";
import ImpactBadge from "../components/ImpactBadge";
import { groupByRule, totalElements } from "../lib/violations";

export default function ScanPage() {
  const id = Number(useParams().scanId);
  const [scan, setScan] = useState<Scan>();
  const [error, setError] = useState("");

  useEffect(() => {
    getScan(id).then(setScan, (failure: Error) => setError(failure.message));
  }, [id]);

  if (error) return <ErrorMessage message={error} />;
  if (!scan) return <p>Loading…</p>;

  const rules = groupByRule(scan.violations);
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Scan {scan.scan_id}</h1>
        <p className="break-all text-sm text-slate-600">{scan.final_url}</p>
      </div>
      {scan.warnings.map((warning) => (
        <p key={warning} className="text-sm text-amber-800">
          {warning}
        </p>
      ))}
      <p>
        {rules.length} rules failed on {totalElements(scan.violations)} elements. {scan.passes_count} rules passed.
      </p>
      <div className="flex gap-3">
        <Link to={`/scan/${id}/fix`} className="rounded bg-blue-700 px-4 py-2 text-white">
          Fix with AI
        </Link>
        <Link to={`/scan/${id}/review`} className="rounded border border-slate-300 px-4 py-2">
          Review fixes
        </Link>
      </div>
      <ul className="divide-y rounded border border-slate-200 bg-white">
        {rules.map((rule) => (
          <li key={rule.rule_id} className="flex items-center gap-3 px-4 py-3">
            <ImpactBadge impact={rule.impact} />
            <div className="flex-1">
              <a href={rule.help_url} target="_blank" rel="noreferrer" className="font-medium text-blue-800 underline">
                {rule.rule_id}
              </a>
              <p className="text-sm text-slate-600">{rule.help}</p>
            </div>
            <span className="text-sm tabular-nums">{rule.count} elements</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
