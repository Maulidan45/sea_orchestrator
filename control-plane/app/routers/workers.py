"""Endpoint worker: register, heartbeat, next-task, result, artifact,
serta manajemen worker oleh admin (list/get/delete/patch)."""

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.auth import get_current_admin, get_worker_token
from app.db import get_db, utcnow
from app.logging_config import log_event
from app.models import Image, Task, Worker
from app.schemas import (
    ArtifactResponse,
    HeartbeatRequest,
    OkResponse,
    TaskResultRequest,
    TaskResponse,
    WorkerPatchRequest,
    WorkerRegisterRequest,
    WorkerRegisterResponse,
    WorkerResponse,
)
from app.services.queue import claim_next_task
from app.services.registry import is_online, worker_status
from app.storage import artifact_url_for, get_storage

router = APIRouter(prefix="/api/workers", tags=["workers"])


def worker_to_dict(w: Worker) -> dict:
    return {
        "worker_id": w.id,
        "name": w.name,
        "type": w.type,
        "capabilities": w.capabilities or [],
        "models": w.models or [],
        "gpu": w.gpu,
        "vram_mb": w.vram_mb,
        "cpu_cores": w.cpu_cores,
        "ram_mb": w.ram_mb,
        "disk_gb": w.disk_gb,
        "status": worker_status(w),
        "online": is_online(w),
        "dispatch_enabled": w.dispatch_enabled,
        "last_heartbeat": w.last_heartbeat,
        "gpu_util_percent": w.gpu_util_percent,
        "vram_used_mb": w.vram_used_mb,
        "cpu_percent": w.cpu_percent,
        "ram_percent": w.ram_percent,
        "disk_percent": w.disk_percent,
        "current_task_id": w.current_task_id,
        "created_at": w.created_at,
        "updated_at": w.updated_at,
    }


def task_to_dict(t: Task) -> dict:
    return {
        "task_id": t.id,
        "type": t.type,
        "model": t.model,
        "worker_id": t.worker_id,
        "prompt": t.prompt,
        "params": t.params or {},
        "priority": t.priority,
        "status": t.status,
        "result": t.result,
        "error": t.error,
        "created_at": t.created_at,
        "started_at": t.started_at,
        "finished_at": t.finished_at,
    }


def _get_worker_or_404(db: Session, worker_id: str) -> Worker:
    w = db.query(Worker).filter(Worker.id == worker_id).first()
    if w is None:
        raise HTTPException(status_code=404, detail="Worker not found")
    return w


# --- Worker-auth endpoints ---

@router.post("/register", response_model=WorkerRegisterResponse)
def register_worker(
    payload: WorkerRegisterRequest,
    db: Session = Depends(get_db),
    _token: str = Depends(get_worker_token),
):
    worker_id = payload.worker_id or str(uuid.uuid4())
    now = utcnow()
    existing = db.query(Worker).filter(Worker.id == worker_id).first()
    if existing:
        w = existing
        w.name = payload.name
        w.type = payload.type
        w.capabilities = payload.capabilities
        w.models = payload.models
        w.gpu = payload.gpu
        w.vram_mb = payload.vram_mb
        w.cpu_cores = payload.cpu_cores
        w.ram_mb = payload.ram_mb
        w.disk_gb = payload.disk_gb
        w.last_heartbeat = now
        w.updated_at = now
    else:
        w = Worker(
            id=worker_id,
            name=payload.name,
            type=payload.type,
            capabilities=payload.capabilities,
            models=payload.models,
            gpu=payload.gpu,
            vram_mb=payload.vram_mb,
            cpu_cores=payload.cpu_cores,
            ram_mb=payload.ram_mb,
            disk_gb=payload.disk_gb,
            status="idle",
            dispatch_enabled=True,
            last_heartbeat=now,
        )
        db.add(w)
    db.commit()
    log_event(db, "INFO", "worker",
              f"worker '{worker_id}' ({payload.name}) registered",
              worker_id=worker_id)
    return WorkerRegisterResponse(worker_id=worker_id)


@router.post("/{worker_id}/heartbeat", response_model=OkResponse)
def heartbeat(
    worker_id: str,
    payload: HeartbeatRequest,
    db: Session = Depends(get_db),
    _token: str = Depends(get_worker_token),
):
    w = _get_worker_or_404(db, worker_id)
    now = utcnow()
    w.status = payload.status
    w.gpu_util_percent = payload.gpu_util_percent
    w.vram_used_mb = payload.vram_used_mb
    w.cpu_percent = payload.cpu_percent
    w.ram_percent = payload.ram_percent
    w.disk_percent = payload.disk_percent
    w.current_task_id = payload.current_task_id
    w.last_heartbeat = now
    w.updated_at = now
    db.commit()
    return OkResponse(ok=True)


@router.get("/{worker_id}/next-task")
def next_task(
    worker_id: str,
    db: Session = Depends(get_db),
    _token: str = Depends(get_worker_token),
):
    w = _get_worker_or_404(db, worker_id)
    task = claim_next_task(db, w)
    if task is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return task_to_dict(task)


@router.post("/{worker_id}/tasks/{task_id}/result", response_model=TaskResponse)
def task_result(
    worker_id: str,
    task_id: str,
    payload: TaskResultRequest,
    db: Session = Depends(get_db),
    _token: str = Depends(get_worker_token),
):
    _get_worker_or_404(db, worker_id)
    task = db.query(Task).filter(Task.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status == "cancelled":
        # Task di-cancel saat running: hasil ditolak, worker harus berhenti.
        raise HTTPException(
            status_code=409, detail="Task was cancelled; result not accepted"
        )
    if task.status not in ("running", "queued"):
        raise HTTPException(
            status_code=409, detail=f"Task already {task.status}"
        )
    task.status = payload.status
    task.result = payload.result
    task.error = payload.error
    task.finished_at = utcnow()
    worker = db.query(Worker).filter(Worker.id == worker_id).first()
    if worker is not None and worker.current_task_id == task_id:
        worker.current_task_id = None
        worker.status = "idle"
        worker.updated_at = utcnow()
    if task.type == "image" and payload.result:
        artifact_url = payload.result.get("artifact_url")
        if artifact_url:
            img = db.query(Image).filter(Image.task_id == task_id).first()
            if img is not None:
                img.artifact_url = artifact_url
                img.status = payload.status
    db.commit()
    log_event(
        db,
        "INFO" if payload.status == "completed" else "ERROR",
        "worker",
        f"task '{task_id}' {payload.status}",
        task_id=task_id, worker_id=worker_id,
    )
    return task_to_dict(task)


@router.post("/{worker_id}/tasks/{task_id}/artifact",
             response_model=ArtifactResponse)
async def task_artifact(
    worker_id: str,
    task_id: str,
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
    _token: str = Depends(get_worker_token),
):
    _get_worker_or_404(db, worker_id)
    task = db.query(Task).filter(Task.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    data = await image.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file upload")
    storage = get_storage()
    artifact_path = storage.save(task_id, image.filename or "artifact.png", data)
    url = artifact_url_for(task_id)
    if task.type == "image":
        img = db.query(Image).filter(Image.task_id == task_id).first()
        if img is None:
            img = Image(task_id=task_id, prompt=task.prompt,
                        model=task.model, status=task.status)
            db.add(img)
        img.artifact_path = artifact_path
        img.artifact_url = url
        img.status = "completed"
        db.commit()
    return ArtifactResponse(artifact_url=url)


# --- Admin endpoints ---

@router.get("", response_model=list[WorkerResponse])
def list_workers(
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    return [worker_to_dict(w) for w in db.query(Worker).all()]


@router.get("/{worker_id}", response_model=WorkerResponse)
def get_worker(
    worker_id: str,
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    return worker_to_dict(_get_worker_or_404(db, worker_id))


@router.delete("/{worker_id}", response_model=OkResponse)
def delete_worker(
    worker_id: str,
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    w = _get_worker_or_404(db, worker_id)
    db.delete(w)
    db.commit()
    log_event(db, "INFO", "worker", f"worker '{worker_id}' deleted",
              worker_id=worker_id)
    return OkResponse(ok=True)


@router.patch("/{worker_id}", response_model=WorkerResponse)
def patch_worker(
    worker_id: str,
    payload: WorkerPatchRequest,
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    w = _get_worker_or_404(db, worker_id)
    w.dispatch_enabled = payload.dispatch_enabled
    w.updated_at = utcnow()
    db.commit()
    return worker_to_dict(w)
