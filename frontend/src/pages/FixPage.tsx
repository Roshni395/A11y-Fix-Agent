import { motion } from "framer-motion";
import { ClipboardCheck, Play, Square, WandSparkles } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { Status } from "../api";
import CountUp from "../components/CountUp";
import ErrorMessage from "../components/ErrorMessage";
import MaxElementsInput from "../components/MaxElementsInput";
import PageHeader from "../components/PageHeader";
import { Loading } from "../components/States";
import StatusBadge from "../components/StatusBadge";
import Warning from "../components/Warning";
import { useJob } from "../hooks/useJob";
import { useReducedMotion } from "../hooks/useReducedMotion";
import { count, parseMax } from "../lib/plural";
import { STATUS } from "../lib/status";

const STATUSES = Object.keys(STATUS) as Status[];

export default function FixPage() {
  const scanId = Number(useParams().scanId);
  const { job, error, loaded, start, cancel, running } = useJob(scanId);
  const [max, setMax] = useState("5");
  const reduce = useReducedMotion();

  if (!loaded) return <Loading />;
  const { done, total } = job?.progress ?? { done: 0, total: 0 };
  const percent = total ? Math.round((done / total) * 100) : 0;
  const statuses = job?.summary?.statuses ?? job?.statuses ?? {};

  return (
    <div className="space-y-6">
      <PageHeader title={`Fix scan ${scanId}`} icon={WandSparkles}>
        <Link to={`/scan/${scanId}`} className="link inline-block py-1">
          Back to the scan results
        </Link>
      </PageHeader>
      {error && <ErrorMessage message={error} />}
      {job?.error && <ErrorMessage message={job.error.message} />}

      {job && (
        <section aria-label="Progress" className="card edge space-y-4 border-l-primary">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p role="status" className="text-lg font-semibold">
              {job.status === "queued" && "Waiting to start…"}
              {job.status === "running" && "Fixing elements…"}
              {job.status === "done" && "Finished."}
              {job.status === "failed" && "The job failed."}
              {job.status === "cancelled" && "Cancelled."} {done} of {count(total, "element")}.
            </p>
            <span aria-hidden="true" className="text-4xl font-bold tabular-nums text-accent-text">
              <CountUp value={percent} />%
            </span>
          </div>
          <div
            role="progressbar"
            aria-label="Fix progress"
            aria-valuemin={0}
            aria-valuemax={total}
            aria-valuenow={done}
            className="h-5 overflow-hidden rounded-full border border-field bg-subtle"
          >
            <motion.div
              className="relative h-full overflow-hidden rounded-full bg-gradient-to-r from-primary to-teal"
              initial={false}
              animate={{ width: `${percent}%` }}
              transition={{ duration: reduce ? 0 : 0.6, ease: "easeOut" }}
            >
              {running && !reduce && (
                <motion.span
                  aria-hidden="true"
                  className="absolute inset-y-0 w-16 bg-gradient-to-r from-transparent via-white/50 to-transparent"
                  animate={{ left: ["-20%", "110%"] }}
                  transition={{ duration: 1.4, repeat: Infinity, ease: "linear" }}
                />
              )}
            </motion.div>
          </div>
        </section>
      )}

      {job && (
        <ul aria-label="Elements by status" className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {STATUSES.map((status) => (
            <li key={status} className={`card edge lift space-y-2 !p-4 ${STATUS[status].edge}`}>
              <StatusBadge status={status} />
              <p className="text-3xl font-bold tabular-nums">
                <CountUp value={statuses[status] ?? 0} />
              </p>
            </li>
          ))}
        </ul>
      )}

      {job?.summary?.stopped_reason && (
        <Warning>{job.summary.stopped_reason} Run again later to continue with the remaining elements.</Warning>
      )}

      <div className="card space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <MaxElementsInput value={max} onChange={setMax} />
          <button type="button" onClick={() => start(parseMax(max))} disabled={running} className="btn btn-primary">
            <Play aria-hidden="true" className="size-4" />
            {job ? "Run again" : "Start fixing"}
          </button>
          {running && (
            <button type="button" onClick={cancel} className="btn btn-danger">
              <Square aria-hidden="true" className="size-4" />
              Cancel
            </button>
          )}
          {(job?.status === "done" || job?.status === "cancelled") && (
            <Link to={`/scan/${scanId}/review`} className="btn btn-secondary">
              <ClipboardCheck aria-hidden="true" className="size-4" />
              Review fixes
            </Link>
          )}
        </div>
        {job && !running && (
          <p className="text-sm text-muted">Running again replaces the fixes and any decisions made on them.</p>
        )}
      </div>
    </div>
  );
}
