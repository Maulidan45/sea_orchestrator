"""POST /api/chat — buat task type 'chat', simpan chat_messages."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import get_current_admin
from app.db import get_db
from app.logging_config import log_event
from app.models import ChatMessage, Task
from app.schemas import ChatRequest, TaskIdResponse

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=TaskIdResponse)
def create_chat(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    _admin: str = Depends(get_current_admin),
):
    task_id = str(uuid.uuid4())
    # Prompt task = konten pesan user terakhir (atau pesan terakhir apa pun).
    last_content = payload.messages[-1].content if payload.messages else ""
    params = {
        "model": payload.model,
        "messages": [m.model_dump() for m in payload.messages],
        "system": payload.system,
    }
    task = Task(
        id=task_id, type="chat", model=payload.model,
        worker_id=payload.worker_id, prompt=last_content,
        params=params, priority=5, status="queued",
    )
    db.add(task)
    if payload.system:
        db.add(ChatMessage(task_id=task_id, role="system", content=payload.system))
    for m in payload.messages:
        db.add(ChatMessage(task_id=task_id, role=m.role, content=m.content))
    db.commit()
    log_event(db, "INFO", "task",
              f"chat task '{task_id}' created (model={payload.model})",
              task_id=task_id)
    return TaskIdResponse(task_id=task_id)
