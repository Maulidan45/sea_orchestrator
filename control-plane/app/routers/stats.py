"""GET /api/health (tanpa auth) dan GET /api/stats (admin)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_current_admin
from app.db import get_db
from app.services.registry import aggregate_stats

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
    return {
        "status": "ok",
        "version": "0.1.0",
        "time": datetime.now(timezone.utc).isoformat(),
        "db": db_status,
    }


@router.get("/stats")
def stats(
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    return aggregate_stats(db)
