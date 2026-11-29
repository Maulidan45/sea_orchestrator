"""Database setup (SQLAlchemy 2.0).

DATABASE_URL env; default SQLite file ``storage/orchestrator.db`` di root
project (direktori control-plane). Untuk Postgres di Railway set
``DATABASE_URL=postgresql+psycopg2://user:pass@host:port/db``.
Folder ``storage/`` dibuat otomatis bila belum ada.
"""

import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BASE_DIR / "storage"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_SQLITE_URL = f"sqlite:///{STORAGE_DIR / 'orchestrator.db'}"

DATABASE_URL = os.environ.get("DATABASE_URL") or DEFAULT_SQLITE_URL

if DATABASE_URL.startswith("sqlite:///:memory:"):
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
elif DATABASE_URL.startswith("sqlite:"):
    engine = create_engine(
        DATABASE_URL, connect_args={"check_same_thread": False}
    )
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency: satu session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def utcnow():
    """Naive UTC datetime — dipakai konsisten di seluruh model."""
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(tzinfo=None)
