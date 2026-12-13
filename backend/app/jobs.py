"""Runs fix jobs one at a time on a background thread."""

import logging
import queue
import threading
from uuid import uuid4

from sqlmodel import Session

from app.config import Settings
from app.db import get_engine
from app.errors import JobFinished, ScanError
from app.fixer.service import elements_to_process, fix_scan
from app.llm.base import LLMProvider
from app.models import Job, JobStatus, Scan

logger = logging.getLogger(__name__)

ACTIVE = (JobStatus.QUEUED, JobStatus.RUNNING)


class JobRunner:
    def __init__(self):
        self._queue: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        # Job id to (database, scan id), for jobs queued or running in this process.
        self._active: dict[str, tuple[str, int]] = {}
        self._cancelled: dict[str, threading.Event] = {}
        self._thread: threading.Thread | None = None

    def submit(
        self,
        db: Session,
        scan: Scan,
        provider: LLMProvider,
        settings: Settings,
        max_elements: int | None = None,
    ) -> Job:
        target = (settings.database_url, scan.id)
        with self._lock:
            # Two jobs for one scan would overwrite each other's results.
            for job_id, active in self._active.items():
                if active == target:
                    return db.get(Job, job_id)
            rule_ids = [
                violation["rule_id"]
                for violation in scan.violations
                for _ in violation["nodes"]
            ]
            total = elements_to_process(rule_ids, max_elements)
            job = Job(id=uuid4().hex, scan_id=scan.id, total=total)
            db.add(job)
            db.commit()
            db.refresh(job)
            self._active[job.id] = target
            self._cancelled[job.id] = threading.Event()
            self._queue.put((job.id, scan.id, provider, settings, max_elements))
            if self._thread is None:
                # A daemon, so that stopping the server does not wait for a job.
                self._thread = threading.Thread(target=self._work, daemon=True)
                self._thread.start()
        return job

    def cancel(self, db: Session, job: Job) -> Job:
        """Stop a job: a queued one at once, a running one before its next element."""
        with self._lock:
            event = self._cancelled.get(job.id)
            if event is None or job.id not in self._active:
                raise JobFinished("This job has already finished.")
            event.set()
            if job.status == JobStatus.QUEUED:
                self._active.pop(job.id)
                job.status = JobStatus.CANCELLED
                db.add(job)
                db.commit()
                db.refresh(job)
        return job

    def scan_is_active(self, database_url: str, scan_id: int) -> bool:
        return (database_url, scan_id) in self._active.values()

    def is_active(self, job_id: str) -> bool:
        return job_id in self._active

    def _work(self) -> None:
        while True:
            job_id, scan_id, provider, settings, max_elements = self._queue.get()
            try:
                self._run(job_id, scan_id, provider, settings, max_elements)
            except Exception:
                logger.exception("Could not record the result of job %s", job_id)
            finally:
                with self._lock:
                    self._active.pop(job_id, None)
                    self._cancelled.pop(job_id, None)

    def _run(
        self,
        job_id: str,
        scan_id: int,
        provider: LLMProvider,
        settings: Settings,
        max_elements: int | None,
    ) -> None:
        with Session(get_engine(settings.database_url)) as db:

            def update(**values):
                job = db.get(Job, job_id)
                job.sqlmodel_update(values)
                db.add(job)
                db.commit()

            cancelled = self._cancelled[job_id]
            if cancelled.is_set():
                return
            update(status=JobStatus.RUNNING)
            try:
                summary = fix_scan(
                    db.get(Scan, scan_id),
                    db,
                    provider,
                    settings,
                    on_progress=lambda done, statuses: update(done=done, statuses=statuses),
                    max_elements=max_elements,
                    cancelled=cancelled.is_set,
                )
            except ScanError as error:
                db.rollback()
                failure = {"code": error.code, "message": str(error)}
                update(status=JobStatus.FAILED, error=failure)
            except Exception:
                logger.exception("Job %s crashed", job_id)
                db.rollback()
                failure = {
                    "code": "internal_error",
                    "message": "The job crashed. See the server log.",
                }
                update(status=JobStatus.FAILED, error=failure)
            else:
                status = JobStatus.CANCELLED if cancelled.is_set() else JobStatus.DONE
                update(
                    status=status,
                    total=summary.elements_total,
                    # The final check can turn a verified fix into a failed one.
                    statuses=summary.statuses,
                    summary=summary.model_dump(mode="json"),
                )


runner = JobRunner()


def current_state(db: Session, job: Job) -> Job:
    """A job left unfinished by a stopped server would otherwise stay "running"."""
    if job.status in ACTIVE and not runner.is_active(job.id):
        db.refresh(job)
        if job.status in ACTIVE:
            job.status = JobStatus.FAILED
            job.error = {
                "code": "interrupted",
                "message": "The server stopped before this job finished.",
            }
            db.add(job)
            db.commit()
            db.refresh(job)
    return job
