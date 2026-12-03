"""Human decisions on proposed fixes, re-checked with axe where needed."""

from datetime import datetime, timezone

from playwright.sync_api import Error
from sqlmodel import Session

from app.config import Settings
from app.errors import ReviewError, ScanError, VerificationFailed
from app.fixer.dom import apply_fix, check_element, find_element, identity
from app.fixer.guardrails import LANGUAGE_TAG, MAX_TEXT
from app.fixer.rules import ALLOWED_ATTRIBUTES, IMAGE_RULES
from app.fixer.schemas import ReviewDecision, Status
from app.models import Fix, Scan
from app.scanner.session import open_page


def attributes_for(rule_id: str, text: str) -> dict[str, str]:
    """The one attribute a person's text goes into; empty marks an image decorative."""
    if rule_id == "image-alt":
        return {"alt": text}
    if rule_id == "role-img-alt" and not text:
        return {"aria-hidden": "true"}
    (name,) = ALLOWED_ATTRIBUTES[rule_id] - {"aria-hidden"}
    return {name: text}


def approve(db: Session, fix: Fix, scan: Scan, settings: Settings) -> Fix:
    if not fix.proposed_attributes:
        raise ReviewError("This fix has no proposal to approve.")
    # The agent already checked a verified fix with axe.
    if fix.status != Status.VERIFIED:
        _verify(fix, scan, fix.proposed_attributes, settings)
    return _record(db, fix, ReviewDecision.APPROVED)


def edit(db: Session, fix: Fix, scan: Scan, settings: Settings, text: str) -> Fix:
    if fix.rule_id not in ALLOWED_ATTRIBUTES or fix.rule_id == "color-contrast":
        raise ReviewError(f"{fix.rule_id} cannot be edited in this version.")
    text = " ".join(text.split())
    if problem := _check_text(fix.rule_id, text):
        raise ReviewError(problem)
    _verify(fix, scan, attributes_for(fix.rule_id, text), settings)
    fix.edited_text = text
    return _record(db, fix, ReviewDecision.EDITED)


def reject(db: Session, fix: Fix) -> Fix:
    if not fix.proposed_attributes:
        raise ReviewError("This fix has no proposal to reject.")
    return _record(db, fix, ReviewDecision.REJECTED)


def _check_text(rule_id: str, text: str) -> str:
    if not text and rule_id not in IMAGE_RULES:
        return "The text must not be empty."
    if len(text) > MAX_TEXT:
        return f"The text is {len(text)} characters; the limit is {MAX_TEXT}."
    if rule_id == "html-has-lang" and not LANGUAGE_TAG.match(text):
        return "lang must be a language tag such as en or hi-IN."
    return ""


def _verify(fix: Fix, scan: Scan, attributes: dict, settings: Settings) -> None:
    try:
        with open_page(scan.url, settings) as session:
            element = find_element(session.page, fix.selector)
            found = element and identity(element.evaluate("e => e.outerHTML"))
            if found != identity(fix.original_html):
                raise VerificationFailed("The element was not found; the page changed.")
            apply_fix(element, attributes)
            failure = check_element(element, fix.rule_id)
    except Error as error:
        raise ScanError(f"The browser failed: {error.message.splitlines()[0]}") from error
    if failure:
        raise VerificationFailed(f"axe still fails: {failure}")


def _record(db: Session, fix: Fix, decision: ReviewDecision) -> Fix:
    fix.review_decision = decision
    fix.reviewed_at = datetime.now(timezone.utc)
    if decision != ReviewDecision.EDITED:
        fix.edited_text = None
    db.add(fix)
    db.commit()
    db.refresh(fix)
    return fix
