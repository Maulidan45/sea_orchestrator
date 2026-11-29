"""GET /api/models — katalog statis model.

available = true HANYA bila ada worker ONLINE yang melaporkan model itu di
daftar models-nya. worker_id = worker online pertama yang melaporkannya.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import get_current_admin
from app.db import get_db
from app.models import Worker
from app.schemas import ModelCatalogItem
from app.services.registry import is_online

router = APIRouter(prefix="/api", tags=["models"])

CATALOG: list[tuple[str, str]] = [
    ("qwen3:8b", "llm"),
    ("qwen2.5vl:3b", "vision"),
    ("nomic-embed-text", "embedding"),
    ("faster-whisper-base", "audio"),
    ("faster-whisper-small", "audio"),
    ("sdxl-base-1.0", "image"),
]


@router.get("/models", response_model=list[ModelCatalogItem])
def list_models(
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    online_workers = [w for w in db.query(Worker).all() if is_online(w)]
    out = []
    for name, mtype in CATALOG:
        holder = next(
            (w for w in online_workers if name in (w.models or [])), None
        )
        out.append(ModelCatalogItem(
            name=name,
            type=mtype,
            worker_id=holder.id if holder else None,
            available=holder is not None,
        ))
    return out
