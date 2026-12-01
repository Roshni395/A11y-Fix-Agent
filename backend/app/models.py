from datetime import datetime, timezone

from pydantic import BaseModel, field_validator
from sqlmodel import JSON, Column, Field, SQLModel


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


class ScanRequest(BaseModel):
    url: str


class ScanResponse(BaseModel):
    scan_id: int
    url: str
    final_url: str
    created_at: datetime
    warnings: list[str]
    violations: list[Violation]

    # SQLite drops the timezone; every stored value is UTC.
    @field_validator("created_at")
    @classmethod
    def as_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc)

    @classmethod
    def from_scan(cls, scan: Scan) -> "ScanResponse":
        return cls(scan_id=scan.id, **scan.model_dump(exclude={"id"}))
