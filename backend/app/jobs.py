"""Runs fix jobs one at a time on a background thread."""

import logging
import queue
import threading
from uuid import uuid4

from sqlmodel import Session

from app.config import Settings
from app.db import get_engine
from app.errors import ScanError
from app.fixer.service import fix_scan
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
        self._thread: threading.Thread | None = None

    def submit(
        self, db: Session, scan: Scan, provider: LLMProvider, settings: Settings
    ) -> Job:
        target = (settings.database_url, scan.id)
        with self._lock:
            # Two jobs for one scan would overwrite each other's results.
            for job_id, active in self._active.items():
                if active == target:
                    return db.get(Job, job_id)
            total = sum(len(violation["nodes"]) for violation in scan.violations)
            job = Job(id=uuid4().hex, scan_id=scan.id, total=total)
            db.add(job)
            db.commit()
            db.refresh(job)
            self._active[job.id] = target
            self._queue.put((job.id, scan.id, provider, settings))
            if self._thread is None:
                # A daemon, so that stopping the server does not wait for a job.
                self._thread = threading.Thread(target=self._work, daemon=True)
                self._thread.start()
        return job

    def scan_is_active(self, database_url: str, scan_id: int) -> bool:
        return (database_url, scan_id) in self._active.values()

    def is_active(self, job_id: str) -> bool:
        return job_id in self._active

    def _work(self) -> None:
        while True:
            job_id, scan_id, provider, settings = self._queue.get()
            try:
                self._run(job_id, scan_id, provider, settings)
            except Exception:
                logger.exception("Could not record the result of job %s", job_id)
            finally:
                with self._lock:
                    self._active.pop(job_id, None)

    def _run(
        self, job_id: str, scan_id: int, provider: LLMProvider, settings: Settings
    ) -> None:
        with Session(get_engine(settings.database_url)) as db:

            def update(**values):
                job = db.get(Job, job_id)
                job.sqlmodel_update(values)
                db.add(job)
                db.commit()

            update(status=JobStatus.RUNNING)
            try:
                summary = fix_scan(
                    db.get(Scan, scan_id),
                    db,
                    provider,
                    settings,
                    on_progress=lambda done: update(done=done),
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
                update(status=JobStatus.DONE, summary=summary.model_dump(mode="json"))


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
