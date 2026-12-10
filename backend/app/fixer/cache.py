"""Two caches. An image's role is keyed by its bytes alone; a drafted fix is keyed
by the element or image, the rule and the surrounding context.
"""

import hashlib

from sqlmodel import Session

from app.fixer.context import ElementContext
from app.fixer.schemas import Classification, FixDraft
from app.models import ClassificationCache, FixCache


# Changes when the rules for drafting change, so older drafts are not reused.
RULES_VERSION = "link-rules-2"


def draft_key(rule_id: str, context: ElementContext) -> str:
    parts = (context.content_hash(), rule_id, context.context_hash(), RULES_VERSION)
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def load_draft(session: Session, key: str) -> FixDraft | None:
    entry = session.get(FixCache, key)
    return FixDraft.model_validate(entry.draft) if entry else None


def store_draft(session: Session, key: str, draft: FixDraft) -> None:
    session.merge(FixCache(key=key, draft=draft.model_dump(mode="json")))
    session.commit()


def classification_key(context: ElementContext) -> str | None:
    """None when there are no image bytes that identify the picture."""
    if not context.source_bytes or context.placeholder:
        return None
    return hashlib.sha256(context.source_bytes).hexdigest()


def load_classification(
    session: Session, context: ElementContext
) -> Classification | None:
    key = classification_key(context)
    entry = key and session.get(ClassificationCache, key)
    if not entry:
        return None
    return Classification(role=entry.role, visible_text=entry.visible_text, reasoning="")


def store_classification(
    session: Session, context: ElementContext, classification: Classification
) -> None:
    if key := classification_key(context):
        session.merge(
            ClassificationCache(
                key=key,
                role=classification.role,
                visible_text=classification.visible_text,
            )
        )
        session.commit()
