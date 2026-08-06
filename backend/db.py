"""
SQLAlchemy engine/session setup - the one place other modules get a DB
connection from.

Sync engine deliberately: this needs to work identically whether called from
an async FastAPI route or a sync Temporal Activity (Activities run in a
thread pool, so a sync DB call fits naturally there without extra async
plumbing).
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from config import DATABASE_URL

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass
