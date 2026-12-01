import logging

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlmodel import Session, select
from starlette.exceptions import HTTPException

from app.config import Settings, get_settings
from app.db import get_session
from app.errors import ScanError
from app.jobs import current_state, runner
from app.llm.base import LLMProvider
from app.llm.provider import get_provider
from app.models import Fix, Job, JobResponse, Scan, ScanRequest, ScanResponse
from app.scanner import scan_page
from app.snapshots import save_screenshot

app = FastAPI(title="A11y Fix Agent")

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


@app.get("/scan/{scan_id}")
def read_scan(scan_id: int, session: Session = Depends(get_session)) -> ScanResponse:
    return ScanResponse.from_scan(find_scan(session, scan_id))


@app.post("/scan/{scan_id}/fix", status_code=202)
def create_fix_job(
    scan_id: int,
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_session),
    provider: LLMProvider = Depends(get_provider),
) -> JobResponse:
    scan = find_scan(session, scan_id)
    return JobResponse.from_job(runner.submit(session, scan, provider, settings))


@app.get("/jobs/{job_id}")
def read_job(job_id: str, session: Session = Depends(get_session)) -> JobResponse:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(404, f"No job with id {job_id}.")
    return JobResponse.from_job(current_state(session, job))


@app.get("/scan/{scan_id}/fixes")
def read_fixes(scan_id: int, session: Session = Depends(get_session)) -> list[Fix]:
    find_scan(session, scan_id)
    return session.exec(select(Fix).where(Fix.scan_id == scan_id).order_by(Fix.id)).all()


def find_scan(session: Session, scan_id: int) -> Scan:
    scan = session.get(Scan, scan_id)
    if scan is None:
        raise HTTPException(404, f"No scan with id {scan_id}.")
    return scan
