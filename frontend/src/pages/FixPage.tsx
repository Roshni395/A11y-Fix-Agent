import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { Status } from "../api";
import ErrorMessage from "../components/ErrorMessage";
import MaxElementsInput from "../components/MaxElementsInput";
import PageHeader from "../components/PageHeader";
import { Loading } from "../components/States";
import StatusBadge from "../components/StatusBadge";
import { useJob } from "../hooks/useJob";
import { count, parseMax } from "../lib/plural";

const STATUSES: Status[] = ["verified", "needs_review", "failed", "third_party", "not_supported", "not_attempted"];

export default function FixPage() {
  const scanId = Number(useParams().scanId);
  const { job, error, loaded, start, cancel, running } = useJob(scanId);
  const [max, setMax] = useState("5");

  if (!loaded) return <Loading />;
  const { done, total } = job?.progress ?? { done: 0, total: 0 };
  const percent = total ? Math.round((done / total) * 100) : 0;
  const statuses = job?.summary?.statuses ?? job?.statuses ?? {};

  return (
    <div className="space-y-6">
      <PageHeader title={`Fix scan ${scanId}`}>
        <Link to={`/scan/${scanId}`} className="link inline-block py-1">
          Back to the scan results
        </Link>
      </PageHeader>
      {error && <ErrorMessage message={error} />}
      {job?.error && <ErrorMessage message={job.error.message} />}

      {job && (
        <section aria-label="Progress" className="card space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p role="status" className="font-semibold">
              {job.status === "queued" && "Waiting to start…"}
              {job.status === "running" && "Fixing elements…"}
              {job.status === "done" && "Finished."}
              {job.status === "failed" && "The job failed."}
              {job.status === "cancelled" && "Cancelled."} {done} of {count(total, "element")}.
            </p>
            <span aria-hidden="true" className="text-2xl font-bold tabular-nums">
              {percent}%
            </span>
          </div>
          <div
            role="progressbar"
            aria-label="Fix progress"
            aria-valuemin={0}
            aria-valuemax={total}
            aria-valuenow={done}
            className="h-3 overflow-hidden rounded-full bg-slate-200"
          >
            <div className="h-full rounded-full bg-indigo-700 transition-all motion-reduce:transition-none" style={{ width: `${percent}%` }} />
          </div>
        </section>
      )}

      {job && (
        <ul aria-label="Elements by status" className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {STATUSES.map((status) => (
            <li key={status} className="card space-y-2 !p-4">
              <StatusBadge status={status} />
              <p className="text-2xl font-bold tabular-nums">{statuses[status] ?? 0}</p>
            </li>
          ))}
        </ul>
      )}

      {job?.summary?.stopped_reason && (
        <p className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {job.summary.stopped_reason} Run again later to continue with the remaining elements.
        </p>
      )}

      <div className="card space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <MaxElementsInput value={max} onChange={setMax} />
          <button type="button" onClick={() => start(parseMax(max))} disabled={running} className="btn btn-primary">
            {job ? "Run again" : "Start fixing"}
          </button>
          {running && (
            <button type="button" onClick={cancel} className="btn btn-danger">
              Cancel
            </button>
          )}
          {(job?.status === "done" || job?.status === "cancelled") && (
            <Link to={`/scan/${scanId}/review`} className="btn btn-secondary">
              Review fixes
            </Link>
          )}
        </div>
        {job && !running && (
          <p className="text-sm text-slate-600">Running again replaces the fixes and any decisions made on them.</p>
        )}
      </div>
    </div>
  );
}
