"""GET /api/logs — baca log dari tabel logs (admin)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth import get_current_admin
from app.db import get_db
from app.models import Log
from app.schemas import LogItem

router = APIRouter(prefix="/api", tags=["logs"])


@router.get("/logs", response_model=list[LogItem])
def list_logs(
    level: str | None = Query(default=None),
    source: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    q = db.query(Log)
    if level:
        q = q.filter(Log.level == level.upper())
    if source:
        q = q.filter(Log.source == source)
    rows = q.order_by(Log.created_at.desc(), Log.id.desc()).limit(limit).all()
    return [
        LogItem(
            id=r.id, level=r.level, source=r.source, message=r.message,
            task_id=r.task_id, worker_id=r.worker_id, created_at=r.created_at,
        )
        for r in rows
    ]
