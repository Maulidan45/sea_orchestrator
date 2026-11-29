"""Pemilihan task dari antrean untuk worker.

Aturan: task tertua yang berstatus queued, yang type-nya ada di capabilities
worker, DAN (task.worker_id null atau == id worker), DAN worker.dispatch_enabled
true. Urutan: priority desc, lalu created_at asc. Saat diambil, task berubah
menjadi running (started_at=now), worker.current_task_id terisi dan status
worker menjadi busy.
"""

from sqlalchemy import or_

from app.db import utcnow
from app.models import Task, Worker


def claim_next_task(db, worker: Worker):
    """Ambil satu task untuk worker; kembalikan Task atau None."""
    if not worker.dispatch_enabled:
        return None
    capabilities = worker.capabilities or []
    if not capabilities:
        return None
    task = (
        db.query(Task)
        .filter(
            Task.status == "queued",
            Task.type.in_(capabilities),
            or_(Task.worker_id.is_(None), Task.worker_id == worker.id),
        )
        .order_by(Task.priority.desc(), Task.created_at.asc())
        .first()
    )
    if task is None:
        return None
    task.status = "running"
    task.started_at = utcnow()
    worker.current_task_id = task.id
    worker.status = "busy"
    worker.updated_at = utcnow()
    db.commit()
    return task
