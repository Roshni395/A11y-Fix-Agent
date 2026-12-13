import logging
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlmodel import Session, func, select
from starlette.exceptions import HTTPException

from app.config import Settings, get_settings
from app.db import get_session
from app import review
from app.errors import JobRunning, ScanError
from app.evaluation.api import router as eval_router
from app.gold.api import router as gold_router
from app.jobs import current_state, runner
from app.llm.base import LLMProvider
from app.llm.provider import get_provider
from app.models import (
    EditRequest,
    Fix,
    FixRequest,
    FixResponse,
    Job,
    JobResponse,
    Scan,
    ScanListItem,
    ScanRequest,
    ScanResponse,
)
from app.scanner import scan_page
from app.snapshots import save_screenshot

app = FastAPI(title="A11y Fix Agent")
app.include_router(gold_router)
app.include_router(eval_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().frontend_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# Shows token usage and fix progress in the server console.
app_logger = logging.getLogger("app")
app_logger.setLevel(logging.INFO)
app_logger.addHandler(logging.StreamHandler())


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code)


@app.exception_handler(ScanError)
def handle_scan_error(request: Request, error: ScanError) -> JSONResponse:
    return error_response(error.status_code, error.code, str(error))


@app.exception_handler(RequestValidationError)
def handle_bad_request(request: Request, error: RequestValidationError) -> JSONResponse:
    first = error.errors()[0]
    field = ".".join(str(part) for part in first["loc"])
    return error_response(422, "invalid_request", f"{field}: {first['msg']}")


@app.exception_handler(HTTPException)
def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
    code = "not_found" if error.status_code == 404 else "http_error"
    return error_response(error.status_code, code, error.detail)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Plain "def" so FastAPI runs the blocking Playwright calls in a worker thread.
@app.post("/scan", status_code=201)
def create_scan(
    request: ScanRequest,
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_session),
) -> ScanResponse:
    url = request.url.strip()
    result = scan_page(url, settings)
    scan = Scan(
        url=url,
        final_url=result.final_url,
        warnings=result.warnings,
        violations=[v.model_dump() for v in result.violations],
        incomplete=[v.model_dump() for v in result.incomplete],
        passes_count=result.passes_count,
        axe_version=result.axe_version,
        page_html=result.page_html,
        screenshot_path=(
            save_screenshot(result.screenshot, settings.data_dir)
            if result.screenshot
            else None
        ),
    )
    session.add(scan)
    session.commit()
    session.refresh(scan)
    return ScanResponse.from_scan(scan)


@app.get("/scans")
def list_scans(session: Session = Depends(get_session)) -> list[ScanListItem]:
    """Every scan, newest first, without the stored pages."""
    scans = session.exec(
        select(Scan.id, Scan.url, Scan.final_url, Scan.created_at, Scan.violations)
        .order_by(Scan.created_at.desc(), Scan.id.desc())
    )
    fix_counts = dict(session.exec(select(Fix.scan_id, func.count()).group_by(Fix.scan_id)).all())
    measured: dict[int, dict] = {}
    for job in session.exec(select(Job).order_by(Job.created_at.desc())):
        if job.summary:
            measured.setdefault(job.scan_id, job.summary)
    items = []
    for scan_id, url, final_url, created_at, violations in scans:
        summary = measured.get(scan_id)
        stored = sum(len(violation["nodes"]) for violation in violations)
        items.append(
            ScanListItem(
                scan_id=scan_id,
                url=url,
                final_url=final_url,
                created_at=created_at,
                # A job measures both on the page as reopened, so they compare.
                issues_before=summary["violations_before"]["elements"] if summary else stored,
                issues_after=summary["violations_after"]["elements"] if summary else None,
                fix_count=fix_counts.get(scan_id, 0),
            )
        )
    return items


@app.get("/scan/{scan_id}")
def read_scan(scan_id: int, session: Session = Depends(get_session)) -> ScanResponse:
    return ScanResponse.from_scan(find_scan(session, scan_id))


@app.post("/scan/{scan_id}/fix", status_code=202)
def create_fix_job(
    scan_id: int,
    request: FixRequest | None = None,
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_session),
    provider: LLMProvider = Depends(get_provider),
) -> JobResponse:
    scan = find_scan(session, scan_id)
    max_elements = request.max_elements if request else None
    job = runner.submit(session, scan, provider, settings, max_elements)
    return JobResponse.from_job(job)


@app.get("/jobs/{job_id}")
def read_job(job_id: str, session: Session = Depends(get_session)) -> JobResponse:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(404, f"No job with id {job_id}.")
    return JobResponse.from_job(current_state(session, job))


@app.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, session: Session = Depends(get_session)) -> JobResponse:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(404, f"No job with id {job_id}.")
    return JobResponse.from_job(runner.cancel(session, job))


@app.get("/scan/{scan_id}/job")
def read_latest_job(
    scan_id: int, session: Session = Depends(get_session)
) -> JobResponse:
    find_scan(session, scan_id)
    query = select(Job).where(Job.scan_id == scan_id).order_by(Job.created_at.desc())
    job = session.exec(query).first()
    if job is None:
        raise HTTPException(404, f"No job for scan {scan_id}.")
    return JobResponse.from_job(current_state(session, job))


@app.get("/scan/{scan_id}/fixes")
def read_fixes(
    scan_id: int, session: Session = Depends(get_session)
) -> list[FixResponse]:
    find_scan(session, scan_id)
    fixes = session.exec(select(Fix).where(Fix.scan_id == scan_id).order_by(Fix.id))
    return [FixResponse.from_fix(fix) for fix in fixes]


@app.get("/fixes/{fix_id}/screenshot")
def read_fix_screenshot(
    fix_id: int, session: Session = Depends(get_session)
) -> FileResponse:
    fix = find_fix(session, fix_id)
    if not fix.screenshot_path or not Path(fix.screenshot_path).is_file():
        raise HTTPException(404, f"Fix {fix_id} has no screenshot.")
    return FileResponse(fix.screenshot_path)


# Plain "def" so the browser calls run in a worker thread.
@app.post("/fixes/{fix_id}/approve")
def approve_fix(
    fix_id: int,
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_session),
) -> FixResponse:
    fix, scan = find_reviewable(session, fix_id, settings)
    return FixResponse.from_fix(review.approve(session, fix, scan, settings))


@app.post("/fixes/{fix_id}/edit")
def edit_fix(
    fix_id: int,
    request: EditRequest,
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_session),
) -> FixResponse:
    fix, scan = find_reviewable(session, fix_id, settings)
    return FixResponse.from_fix(review.edit(session, fix, scan, settings, request.text))


@app.post("/fixes/{fix_id}/reject")
def reject_fix(
    fix_id: int,
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_session),
) -> FixResponse:
    fix, _ = find_reviewable(session, fix_id, settings)
    return FixResponse.from_fix(review.reject(session, fix))


def find_fix(session: Session, fix_id: int) -> Fix:
    fix = session.get(Fix, fix_id)
    if fix is None:
        raise HTTPException(404, f"No fix with id {fix_id}.")
    return fix


def find_reviewable(
    session: Session, fix_id: int, settings: Settings
) -> tuple[Fix, Scan]:
    """A fix whose scan is not being rewritten by a running job."""
    fix = find_fix(session, fix_id)
    if runner.scan_is_active(settings.database_url, fix.scan_id):
        raise JobRunning("A fix job is running for this scan. Review when it finishes.")
    return fix, session.get(Scan, fix.scan_id)


def find_scan(session: Session, scan_id: int) -> Scan:
    scan = session.get(Scan, scan_id)
    if scan is None:
        raise HTTPException(404, f"No scan with id {scan_id}.")
    return scan
