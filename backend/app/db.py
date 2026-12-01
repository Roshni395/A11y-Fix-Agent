from collections.abc import Iterator
from functools import lru_cache

from fastapi import Depends
from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, create_engine

from app import models  # noqa: F401  (registers the tables)
from app.config import Settings, get_settings


@lru_cache
def get_engine(database_url: str) -> Engine:
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def get_session(settings: Settings = Depends(get_settings)) -> Iterator[Session]:
    with Session(get_engine(settings.database_url)) as session:
        yield session
