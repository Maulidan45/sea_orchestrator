"""Endpoint gambar: generate (buat task image), history, serving file.

Semua endpoint di sini butuh auth admin, termasuk serving file artifact
(GET /api/images/{task_id}); frontend mengambil gambar lewat fetch dengan
header Authorization lalu memakai blob URL.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.auth import get_current_admin
from app.db import get_db
from app.logging_config import log_event
from app.models import Image, Task
from app.schemas import ImageGenerateRequest, ImageHistoryItem, TaskIdResponse
from app.storage import artifact_url_for, get_storage

router = APIRouter(prefix="/api/images", tags=["images"])


@router.post("/generate", response_model=TaskIdResponse)
def generate_image(
    payload: ImageGenerateRequest,
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    task_id = str(uuid.uuid4())
    params = payload.model_dump()
    task = Task(
        id=task_id, type="image", model=payload.model,
        worker_id=payload.worker_id, prompt=payload.prompt,
        params=params, priority=5, status="queued",
    )
    db.add(task)
    db.add(Image(task_id=task_id, prompt=payload.prompt,
                 model=payload.model, status="queued"))
    db.commit()
    log_event(db, "INFO", "task",
              f"image task '{task_id}' created (model={payload.model})",
              task_id=task_id)
    return TaskIdResponse(task_id=task_id)


@router.get("", response_model=list[ImageHistoryItem])
def list_images(
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    rows = (
        db.query(Task, Image)
        .outerjoin(Image, Image.task_id == Task.id)
        .filter(Task.type == "image")
        .order_by(Task.created_at.desc())
        .all()
    )
    out = []
    for task, img in rows:
        out.append(ImageHistoryItem(
            task_id=task.id,
            prompt=task.prompt,
            model=task.model,
            status=task.status,
            artifact_url=(img.artifact_url if img else None)
            or artifact_url_for(task.id) if (img and img.artifact_path) else None,
            created_at=task.created_at,
        ))
    return out


@router.get("/{task_id}")
def get_image_file(
    task_id: str,
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    img = db.query(Image).filter(Image.task_id == task_id).first()
    if img is None or not img.artifact_path:
        raise HTTPException(status_code=404, detail="Image not found")
    storage = get_storage()
    if storage.kind == "local":
        path = storage.get_path(img.artifact_path)
        if path is None:
            raise HTTPException(status_code=404, detail="Image file not found")
        return FileResponse(path)
    data = storage.get_bytes(img.artifact_path)
    if data is None:
        raise HTTPException(status_code=404, detail="Image file not found")
    return Response(content=data, media_type="image/png")
