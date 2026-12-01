import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getFixes, getLatestJob, type Fix, type FixSummary } from "../api";
import ErrorMessage from "../components/ErrorMessage";
import FixCard from "../components/FixCard";
import Summary from "../components/Summary";
import { availableFilters, countByStatus, filterFixes, sortFixes, type Filter } from "../lib/fixes";

export default function ReviewPage() {
  const scanId = Number(useParams().scanId);
  const [fixes, setFixes] = useState<Fix[]>();
  const [filter, setFilter] = useState<Filter>("all");
  const [summary, setSummary] = useState<FixSummary>();
  const [error, setError] = useState("");

  useEffect(() => {
    getFixes(scanId).then(setFixes, (failure: Error) => setError(failure.message));
    getLatestJob(scanId).then((job) => setSummary(job.summary ?? undefined), () => {});
  }, [scanId]);

  const sorted = useMemo(() => sortFixes(fixes ?? []), [fixes]);
  if (error) return <ErrorMessage message={error} />;
  if (!fixes) return <p>Loading…</p>;
  if (fixes.length === 0) {
    return (
      <p>
        No fixes yet. <Link to={`/scan/${scanId}/fix`} className="text-blue-800 underline">Start a fix job</Link>.
      </p>
    );
  }

  const counts = countByStatus(fixes);
  const replace = (updated: Fix) =>
    setFixes((current) => current?.map((fix) => (fix.id === updated.id ? updated : fix)));

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Review fixes for scan {scanId}</h1>
      <Summary summary={summary} fixes={fixes} />
      <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by status">
        {availableFilters(fixes).map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={filter === name}
            onClick={() => setFilter(name)}
            className={`rounded-full border px-3 py-1 text-sm ${
              filter === name ? "border-blue-700 bg-blue-700 text-white" : "border-slate-300 bg-white"
            }`}
          >
            {name.replace("_", " ")} ({counts[name]})
          </button>
        ))}
      </div>
      <div className="space-y-4">
        {filterFixes(sorted, filter).map((fix) => (
          <FixCard key={fix.id} fix={fix} onChange={replace} />
        ))}
      </div>
    </div>
  );
}
