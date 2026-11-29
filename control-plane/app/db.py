"""Database setup (SQLAlchemy 2.0).

DATABASE_URL env; default SQLite file ``storage/orchestrator.db`` di root
project (direktori control-plane). Untuk Postgres di production set
``DATABASE_URL=postgresql+psycopg2://user:pass@host:port/db?sslmode=require``.

Khusus TiDB Cloud (Postgres): host ``*.tidbcloud.com`` otomatis ditambah
``sslmode=require`` bila belum ada di URL, karena TiDB Cloud mewajibkan TLS.
Contoh: ``postgresql+psycopg2://<user>:<password>@<host>:5432/postgres?sslmode=require``.
Jangan pernah menulis password asli di file ini atau di repo — isi lewat
environment variable (Railway: Variables service control-plane).
Folder ``storage/`` dibuat otomatis bila belum ada.
"""

import os
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BASE_DIR / "storage"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_SQLITE_URL = f"sqlite:///{STORAGE_DIR / 'orchestrator.db'}"


def _normalize_database_url(url: str) -> str:
    """Normalisasi DATABASE_URL untuk Postgres/TiDB Cloud.

    - ``postgres://`` -> ``postgresql+psycopg2://`` (skema yang diterima SQLAlchemy).
    - Host ``*.tidbcloud.com`` tanpa parameter ``sslmode`` -> tambah
      ``sslmode=require`` (TiDB Cloud mewajibkan koneksi TLS).
    - URL lain (termasuk SQLite) dibiarkan apa adanya.
    """
    if url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    if url.startswith("postgresql+psycopg2://"):
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        query = dict(parse_qsl(parts.query))
        if host.endswith("tidbcloud.com") and "sslmode" not in query:
            query["sslmode"] = "require"
            url = urlunsplit(
                (parts.scheme, parts.netloc, parts.path,
                 urlencode(query), parts.fragment)
            )
    return url


DATABASE_URL = _normalize_database_url(
    os.environ.get("DATABASE_URL") or DEFAULT_SQLITE_URL
)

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
