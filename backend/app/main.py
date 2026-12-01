from fastapi import Depends, FastAPI, HTTPException
from sqlmodel import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.models import Scan, ScanRequest, ScanResponse
from app.scanner import scan_page

app = FastAPI(title="A11y Fix Agent")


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
    result = scan_page(request.url, settings)
    scan = Scan(
        url=request.url,
        final_url=result.final_url,
        warnings=result.warnings,
        violations=[v.model_dump() for v in result.violations],
    )
    session.add(scan)
    session.commit()
    session.refresh(scan)
    return ScanResponse.from_scan(scan)


@app.get("/scan/{scan_id}")
def read_scan(scan_id: int, session: Session = Depends(get_session)) -> ScanResponse:
    scan = session.get(Scan, scan_id)
    if scan is None:
        raise HTTPException(404, f"No scan with id {scan_id}.")
    return ScanResponse.from_scan(scan)
