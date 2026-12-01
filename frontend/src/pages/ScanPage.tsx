import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getScan, startFix, type Scan } from "../api";
import ErrorMessage from "../components/ErrorMessage";
import ImpactBadge from "../components/ImpactBadge";
import MaxElementsInput from "../components/MaxElementsInput";
import { count, parseMax } from "../lib/plural";
import { groupByRule, totalElements } from "../lib/violations";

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

  if (!scan) return error ? <ErrorMessage message={error} /> : <p>Loading…</p>;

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
        {count(rules.length, "rule")} failed on {count(totalElements(scan.violations), "element")}.{" "}
        {count(scan.passes_count, "rule")} passed.
      </p>
      {error && <ErrorMessage message={error} />}
      <div className="flex items-center gap-3">
        <MaxElementsInput value={max} onChange={setMax} />
        <button
          type="button"
          onClick={startFixing}
          disabled={starting}
          className="rounded bg-blue-700 px-4 py-2 text-white disabled:opacity-50"
        >
          {starting ? "Starting…" : "Fix with AI"}
        </button>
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
            <span className="text-sm tabular-nums">{count(rule.count, "element")}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
