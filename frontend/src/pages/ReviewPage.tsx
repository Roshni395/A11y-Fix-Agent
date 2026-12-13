import { useEffect, useMemo, useState } from "react";
import { ClipboardCheck } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { getFixes, getLatestJob, type Fix, type FixSummary } from "../api";
import ErrorMessage from "../components/ErrorMessage";
import FixCard from "../components/FixCard";
import PageHeader from "../components/PageHeader";
import { EmptyState, Loading } from "../components/States";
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
  const header = (
    <PageHeader title={`Review fixes for scan ${scanId}`} icon={ClipboardCheck}>
      <Link to={`/scan/${scanId}`} className="link inline-block py-1">
        Back to the scan results
      </Link>
    </PageHeader>
  );
  if (error || !fixes || fixes.length === 0) {
    return (
      <div className="space-y-6">
        {header}
        {error ? (
          <ErrorMessage message={error} />
        ) : !fixes ? (
          <Loading />
        ) : (
          <EmptyState title="No fixes yet">
            <Link to={`/scan/${scanId}/fix`} className="link inline-block py-1">
              Start a fix job
            </Link>
          </EmptyState>
        )}
      </div>
    );
  }

  const counts = countByStatus(fixes);
  const replace = (updated: Fix) =>
    setFixes((current) => current?.map((fix) => (fix.id === updated.id ? updated : fix)));

  return (
    <div className="space-y-6">
      {header}
      <Summary summary={summary} fixes={fixes} />
      <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by status">
        {availableFilters(fixes).map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={filter === name}
            onClick={() => setFilter(name)}
            className={`btn btn-sm !rounded-full capitalize ${filter === name ? "btn-primary" : "btn-secondary"}`}
          >
            {name.replace("_", " ")} ({counts[name]})
          </button>
        ))}
      </div>
      <p className="text-sm text-muted">
        With a fix selected (click it or Tab to it): <kbd className="kbd">A</kbd> approve, <kbd className="kbd">E</kbd> edit,{" "}
        <kbd className="kbd">R</kbd> reject.
      </p>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        {filterFixes(sorted, filter).map((fix) => (
          <FixCard key={fix.id} fix={fix} onChange={replace} />
        ))}
      </div>
    </div>
  );
}
