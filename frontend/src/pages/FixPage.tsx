import { Link, useParams } from "react-router-dom";
import ErrorMessage from "../components/ErrorMessage";
import { useJob } from "../hooks/useJob";

export default function FixPage() {
  const scanId = Number(useParams().scanId);
  const { job, error, loaded, start, running } = useJob(scanId);

  if (!loaded) return <p>Loading…</p>;
  const { done, total } = job?.progress ?? { done: 0, total: 0 };
  const percent = total ? Math.round((done / total) * 100) : 0;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Fix scan {scanId}</h1>
      {error && <ErrorMessage message={error} />}
      {job?.error && <ErrorMessage message={job.error.message} />}

      {job && (
        <div className="space-y-2">
          <p>
            {job.status === "queued" && "Waiting to start…"}
            {job.status === "running" && "Fixing elements…"}
            {job.status === "done" && "Finished."}
            {job.status === "failed" && "The job failed."} {done} of {total} elements.
          </p>
          <div
            role="progressbar"
            aria-label="Fix progress"
            aria-valuemin={0}
            aria-valuemax={total}
            aria-valuenow={done}
            className="h-3 overflow-hidden rounded bg-slate-200"
          >
            <div className="h-full bg-blue-700 transition-all" style={{ width: `${percent}%` }} />
          </div>
        </div>
      )}

      {job?.summary?.stopped_reason && (
        <p className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {job.summary.stopped_reason} Run again later to continue with the remaining elements.
        </p>
      )}

      <div className="flex gap-3">
        <button
          type="button"
          onClick={start}
          disabled={running}
          className="rounded bg-blue-700 px-4 py-2 text-white disabled:opacity-50"
        >
          {job ? "Run again" : "Start fixing"}
        </button>
        {job?.status === "done" && (
          <Link to={`/scan/${scanId}/review`} className="rounded border border-slate-300 px-4 py-2">
            Review fixes
          </Link>
        )}
      </div>
      {job && !running && (
        <p className="text-sm text-slate-600">Running again replaces the fixes and any decisions made on them.</p>
      )}
    </div>
  );
}
