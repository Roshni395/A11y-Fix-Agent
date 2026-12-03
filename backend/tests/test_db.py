import logging
import sqlite3

from sqlmodel import Session

from app.db import get_engine
from app.models import Fix


def test_an_older_database_gets_the_missing_columns(tmp_path, caplog):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as old:
        old.execute(
            "CREATE TABLE fix (id INTEGER PRIMARY KEY, scan_id INTEGER, rule_id TEXT,"
            " selector TEXT, role TEXT, original_html TEXT, proposed_attributes JSON,"
            " confidence FLOAT, reasoning TEXT, status TEXT, reason TEXT, attempts INTEGER,"
            " tokens INTEGER, cached BOOLEAN, classification_cached BOOLEAN)"
        )
        old.execute(
            "INSERT INTO fix VALUES (1, 1, 'image-alt', 'img', NULL, '<img>', NULL, NULL,"
            " '', 'verified', '', 1, 5, 0, 0)"
        )

    with caplog.at_level(logging.INFO, logger="app.db"):
        engine = get_engine(f"sqlite:///{path.as_posix()}")

    with Session(engine) as session:
        fix = session.get(Fix, 1)
    assert (fix.tokens, fix.resolved_by_other, fix.review_decision) == (5, False, "pending")
    assert fix.screenshot_path is None
    added = [r.getMessage() for r in caplog.records]
    assert "Added column fix.resolved_by_other" in added
    assert "Added column fix.review_decision" in added
    engine.dispose()


def test_a_current_database_is_left_alone(tmp_path, caplog):
    with caplog.at_level(logging.INFO, logger="app.db"):
        engine = get_engine(f"sqlite:///{(tmp_path / 'new.db').as_posix()}")

    assert not [r for r in caplog.records if r.getMessage().startswith("Added column")]
    engine.dispose()
