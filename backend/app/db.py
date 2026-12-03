import logging
from collections.abc import Iterator
from functools import lru_cache

from fastapi import Depends
from sqlalchemy import Column, Engine, inspect, text
from sqlmodel import Session, SQLModel, create_engine

from app import models  # noqa: F401  (registers the tables)
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


@lru_cache
def get_engine(database_url: str) -> Engine:
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    add_missing_columns(engine)
    return engine


def add_missing_columns(engine: Engine) -> None:
    """Bring a database made by an older version up to date, keeping its rows."""
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table in SQLModel.metadata.sorted_tables:
            existing = {column["name"] for column in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in existing:
                    connection.execute(text(_add_column(table.name, column, engine)))
                    logger.info("Added column %s.%s", table.name, column.name)


def _add_column(table: str, column: Column, engine: Engine) -> str:
    sql = f'ALTER TABLE "{table}" ADD COLUMN "{column.name}" {column.type.compile(engine.dialect)}'
    default = getattr(column.default, "arg", None)
    # SQLite cannot add a NOT NULL column without a plain default to a table with rows.
    if column.nullable or not isinstance(default, (bool, int, float, str)):
        return sql
    literal = f"'{default}'" if isinstance(default, str) else int(default)
    return f"{sql} NOT NULL DEFAULT {literal}"


def get_session(settings: Settings = Depends(get_settings)) -> Iterator[Session]:
    with Session(get_engine(settings.database_url)) as session:
        yield session
