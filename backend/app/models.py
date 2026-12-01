from pydantic import BaseModel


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
