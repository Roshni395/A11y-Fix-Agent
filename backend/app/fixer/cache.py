import hashlib

from sqlmodel import Session

from app.fixer.context import ElementContext
from app.fixer.schemas import FixDraft
from app.models import FixCache


def cache_key(rule_id: str, context: ElementContext) -> str:
    parts = (context.content_hash(), rule_id, context.context_hash())
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def load(session: Session, key: str) -> FixDraft | None:
    entry = session.get(FixCache, key)
    return FixDraft.model_validate(entry.draft) if entry else None


def store(session: Session, key: str, draft: FixDraft) -> None:
    session.merge(FixCache(key=key, draft=draft.model_dump(mode="json")))
    session.commit()
