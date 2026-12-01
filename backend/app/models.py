from datetime import datetime, timezone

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
    cached: bool = False


class FixCache(SQLModel, table=True):
    key: str = Field(primary_key=True)
    draft: dict = Field(sa_column=Column(JSON, nullable=False))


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
    fixed_page_path: str
    warnings: list[str]


class ScanRequest(BaseModel):
    url: str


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
