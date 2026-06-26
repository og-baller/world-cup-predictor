"""
Database engine and session factory.

The connection string comes from the DATABASE_URL environment variable, with
a SQLite file under <repo-root>/data/matches.db as the zero-setup default.
Swapping to Postgres later is just setting DATABASE_URL — no query changes.
"""

import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Base

# backend/app/db/session.py -> parents[3] is the repo root (world-cup-predictor).
_repo_root = Path(__file__).resolve().parents[3]
_default_db_path = _repo_root / "data" / "matches.db"
_default_db_path.parent.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{_default_db_path}")

# check_same_thread is a SQLite-only flag (lets the connection be shared across
# threads, which FastAPI needs). It must not be passed to other backends.
_connect_args = (
    {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
)

engine = create_engine(DATABASE_URL, connect_args=_connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    """Create any missing tables."""
    Base.metadata.create_all(bind=engine)


def get_session():
    """FastAPI-style dependency that yields a session and always closes it."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
