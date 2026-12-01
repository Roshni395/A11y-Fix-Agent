import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, cancelJob, getJob, getLatestJob, startFix, type Job } from "../api";

const POLL_MS = 1000;
const ACTIVE = ["queued", "running"];

/** Follows the latest fix job of a scan, and can start a new one. */
export function useJob(scanId: number) {
  const [job, setJob] = useState<Job>();
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);
  const timer = useRef<number>(undefined);

  const follow = useCallback((current: Job) => {
    setJob(current);
    window.clearTimeout(timer.current);
    if (!ACTIVE.includes(current.status)) return;
    timer.current = window.setTimeout(() => {
      getJob(current.job_id).then(follow, (failure: Error) => setError(failure.message));
    }, POLL_MS);
  }, []);

  useEffect(() => {
    getLatestJob(scanId)
      .then(follow)
      .catch((failure: Error) => {
        if (!(failure instanceof ApiError && failure.status === 404)) setError(failure.message);
      })
      .finally(() => setLoaded(true));
    return () => window.clearTimeout(timer.current);
  }, [scanId, follow]);

  const start = (maxElements: number | null) => {
    setError("");
    startFix(scanId, maxElements).then(follow, (failure: Error) => setError(failure.message));
  };

  const cancel = () => {
    if (job) cancelJob(job.job_id).then(follow, (failure: Error) => setError(failure.message));
  };

  return { job, error, loaded, start, cancel, running: job !== undefined && ACTIVE.includes(job.status) };
}
