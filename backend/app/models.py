from datetime import datetime, timezone
from enum import StrEnum

from pydantic import BaseModel, field_validator
from sqlmodel import JSON, Column, Field, SQLModel, Text


class ViolationNode(BaseModel):
    selector: str
    html: str
    failure_summary: str


class Violation(BaseModel):
    rule_id: str
    impact: str | None
    wcag_tags: list[str]
    help: str
    help_url: str
    nodes: list[ViolationNode]


class Scan(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    url: str
    final_url: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    warnings: list[str] = Field(sa_column=Column(JSON, nullable=False))
    violations: list[dict] = Field(sa_column=Column(JSON, nullable=False))
    incomplete: list[dict] = Field(sa_column=Column(JSON, nullable=False))
    passes_count: int
    axe_version: str
    page_html: str = Field(sa_column=Column(Text, nullable=False))
    screenshot_path: str | None = None


class Fix(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    scan_id: int = Field(index=True, foreign_key="scan.id")
    rule_id: str
    selector: str
    role: str | None = None
    original_html: str = Field(sa_column=Column(Text, nullable=False))
    proposed_attributes: dict | None = Field(default=None, sa_column=Column(JSON))
    confidence: float | None = None
    reasoning: str = ""
    status: str
    # Why it is not verified, or how it came to be.
    reason: str = ""
    attempts: int = 0
    tokens: int = 0
    # Whether the draft, and the image role, came from the cache.
    cached: bool = False
    classification_cached: bool = False
    screenshot_path: str | None = None
    # Passes only because another fix changed the page, so no fix of its own.
    resolved_by_other: bool = False
    # For colour fixes: old and new colour, ratios and how different they look.
    contrast: dict | None = Field(default=None, sa_column=Column(JSON))
    # What a person decided, kept apart from the agent's outcome in status.
    review_decision: str = "pending"
    edited_text: str | None = None
    reviewed_at: datetime | None = None


class FixResponse(BaseModel):
    id: int
    scan_id: int
    rule_id: str
    selector: str
    role: str | None
    original_html: str
    proposed_attributes: dict | None
    confidence: float | None
    reasoning: str
    status: str
    reason: str
    attempts: int
    tokens: int
    cached: bool
    classification_cached: bool
    screenshot_url: str | None
    resolved_by_other: bool
    contrast: dict | None
    review_decision: str
    edited_text: str | None
    reviewed_at: datetime | None

    @field_validator("reviewed_at")
    @classmethod
    def as_utc(cls, value: datetime | None) -> datetime | None:
        return value and value.replace(tzinfo=timezone.utc)

    @classmethod
    def from_fix(cls, fix: Fix) -> "FixResponse":
        url = f"/fixes/{fix.id}/screenshot" if fix.screenshot_path else None
        return cls(screenshot_url=url, **fix.model_dump(exclude={"screenshot_path"}))


class FixCache(SQLModel, table=True):
    key: str = Field(primary_key=True)
    draft: dict = Field(sa_column=Column(JSON, nullable=False))


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Job(SQLModel, table=True):
    id: str = Field(primary_key=True)
    scan_id: int = Field(index=True, foreign_key="scan.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: str = JobStatus.QUEUED
    done: int = 0
    total: int
    # How many elements have each status so far in this run.
    statuses: dict | None = Field(default=None, sa_column=Column(JSON))
    summary: dict | None = Field(default=None, sa_column=Column(JSON))
    error: dict | None = Field(default=None, sa_column=Column(JSON))


class Progress(BaseModel):
    done: int
    total: int


class ViolationCount(BaseModel):
    rules: int
    elements: int


class FixSummary(BaseModel):
    scan_id: int
    statuses: dict[str, int]
    violations_in_stored_scan: ViolationCount
    # Both measured on the page as reopened, so they are comparable.
    violations_before: ViolationCount
    violations_after: ViolationCount
    total_tokens: int
    classification_cache_hits: int
    draft_cache_hits: int
    elements_total: int
    elements_done: int
    # Why model calls stopped before every element was handled.
    stopped_reason: str | None
    fixed_page_path: str
    warnings: list[str]


class JobResponse(BaseModel):
    job_id: str
    scan_id: int
    status: JobStatus
    progress: Progress
    statuses: dict[str, int]
    summary: FixSummary | None
    error: dict[str, str] | None

    @classmethod
    def from_job(cls, job: Job) -> "JobResponse":
        return cls(
            job_id=job.id,
            scan_id=job.scan_id,
            status=job.status,
            progress=Progress(done=job.done, total=job.total),
            statuses=job.statuses or {},
            summary=job.summary,
            error=job.error,
        )


class ClassificationCache(SQLModel, table=True):
    # Hash of the image file, so the same image is classified once.
    key: str = Field(primary_key=True)
    role: str
    visible_text: str


class FixRequest(BaseModel):
    # How many fixable elements to process; all of them when left out.
    max_elements: int | None = Field(None, ge=1)


class EditRequest(BaseModel):
    text: str


class ScanRequest(BaseModel):
    url: str


class ScanListItem(BaseModel):
    scan_id: int
    url: str
    final_url: str
    created_at: datetime
    # Failing elements. After is None until a fix job has measured it.
    issues_before: int
    issues_after: int | None
    fix_count: int

    @field_validator("created_at")
    @classmethod
    def as_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc)


class ScanResponse(BaseModel):
    scan_id: int
    url: str
    final_url: str
    created_at: datetime
    warnings: list[str]
    violations: list[Violation]
    incomplete: list[Violation]
    passes_count: int
    axe_version: str
    screenshot_path: str | None

    # SQLite drops the timezone; every stored value is UTC.
    @field_validator("created_at")
    @classmethod
    def as_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc)

    @classmethod
    def from_scan(cls, scan: Scan) -> "ScanResponse":
        return cls(scan_id=scan.id, **scan.model_dump(exclude={"id", "page_html"}))
