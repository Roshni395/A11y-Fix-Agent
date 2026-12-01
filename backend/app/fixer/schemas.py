from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum):
    DECORATIVE = "decorative"
    INFORMATIVE = "informative"
    FUNCTIONAL = "functional"
    TEXT_IMAGE = "text-image"
    COMPLEX = "complex"


class Status(StrEnum):
    VERIFIED = "verified"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"
    # Inserted by an ad network, so not fixable in the site's code.
    THIRD_PARTY = "third_party"
    NOT_SUPPORTED = "not_supported"
    # The model stopped being available before this element.
    NOT_ATTEMPTED = "not_attempted"


class ReviewDecision(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    EDITED = "edited"
    REJECTED = "rejected"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Classification(Strict):
    role: Role
    visible_text: str = Field(description="Text readable in the image, or empty")
    reasoning: str = Field(description="One line")


class Attributes(Strict):
    """Set only the ones the task asks for; leave the rest null."""

    alt: str | None = None
    aria_label: str | None = None
    aria_hidden: str | None = None
    title: str | None = None
    lang: str | None = None
    text: str | None = Field(None, description="Content of the page <title>")

    def to_dom(self) -> dict[str, str]:
        values = self.model_dump(exclude_none=True)
        return {name.replace("_", "-"): value.strip() for name, value in values.items()}


class FixDraft(Strict):
    role: Role | None = Field(None, description="Image role; null if not an image")
    attributes: Attributes
    visible_text: str = Field("", description="Text readable in the screenshot")
    confidence: float = Field(ge=0, le=1)
    reasoning: str = Field(description="One line")
