"""Endpoint task: create/list/get/cancel + hasil task (GET /api/results)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth import get_current_admin
from app.db import get_db, utcnow
from app.logging_config import log_event
from app.models import Task
from app.routers.workers import task_to_dict
from app.schemas import (
    OkResponse,
    TaskCreateRequest,
    TaskIdResponse,
    TaskResponse,
    TaskResultResponse,
)

router = APIRouter(prefix="/api", tags=["tasks"])


@router.post("/tasks", response_model=TaskIdResponse)
def create_task(
    payload: TaskCreateRequest,
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    task_id = str(uuid.uuid4())
    task = Task(
        id=task_id,
        type=payload.type,
        model=payload.model,
        worker_id=payload.worker_id,
        prompt=payload.prompt,
        params=payload.params,
        priority=payload.priority,
        status="queued",
    )
    db.add(task)
    db.commit()
    log_event(db, "INFO", "task",
              f"task '{task_id}' created (type={payload.type}, model={payload.model})",
              task_id=task_id)
    return TaskIdResponse(task_id=task_id)


@router.get("/tasks", response_model=list[TaskResponse])
def list_tasks(
    status: str | None = Query(default=None),
    worker_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    q = db.query(Task)
    if status:
        q = q.filter(Task.status == status)
    if worker_id:
        q = q.filter(Task.worker_id == worker_id)
    tasks = q.order_by(Task.created_at.desc()).limit(limit).all()
    return [task_to_dict(t) for t in tasks]


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: str,
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task_to_dict(task)


@router.post("/tasks/{task_id}/cancel", response_model=TaskResponse)
def cancel_task(
    task_id: str,
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status not in ("queued", "running"):
        raise HTTPException(
            status_code=409, detail=f"Cannot cancel task with status {task.status}"
        )
    task.status = "cancelled"
    task.finished_at = utcnow()
    db.commit()
    log_event(db, "INFO", "task", f"task '{task_id}' cancelled", task_id=task_id)
    return task_to_dict(task)


@router.get("/results/{task_id}", response_model=TaskResultResponse)
def get_result(
    task_id: str,
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return TaskResultResponse(
        task_id=task.id, status=task.status, result=task.result,
        error=task.error,
    )
