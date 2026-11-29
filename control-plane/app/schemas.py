"""Pydantic v2 schemas untuk semua request/response."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


# --- Auth ---

class LoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# --- Workers ---

class WorkerRegisterRequest(BaseModel):
    worker_id: Optional[str] = None
    name: str = Field(min_length=1)
    type: str = "gpu"
    capabilities: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    gpu: Optional[str] = None
    vram_mb: Optional[int] = Field(default=None, ge=0)
    cpu_cores: Optional[int] = Field(default=None, ge=0)
    ram_mb: Optional[int] = Field(default=None, ge=0)
    disk_gb: Optional[float] = Field(default=None, ge=0)


class WorkerRegisterResponse(BaseModel):
    worker_id: str


class HeartbeatRequest(BaseModel):
    status: str = "idle"
    gpu_util_percent: Optional[float] = Field(default=None, ge=0, le=100)
    vram_used_mb: Optional[int] = Field(default=None, ge=0)
    cpu_percent: Optional[float] = Field(default=None, ge=0, le=100)
    ram_percent: Optional[float] = Field(default=None, ge=0, le=100)
    disk_percent: Optional[float] = Field(default=None, ge=0, le=100)
    current_task_id: Optional[str] = None


class OkResponse(BaseModel):
    ok: bool = True


class WorkerResponse(BaseModel):
    worker_id: str
    name: str
    type: str
    capabilities: list[str]
    models: list[str]
    gpu: Optional[str]
    vram_mb: Optional[int]
    cpu_cores: Optional[int]
    ram_mb: Optional[int]
    disk_gb: Optional[float]
    status: str
    online: bool
    dispatch_enabled: bool
    last_heartbeat: Optional[datetime]
    gpu_util_percent: Optional[float]
    vram_used_mb: Optional[int]
    cpu_percent: Optional[float]
    ram_percent: Optional[float]
    disk_percent: Optional[float]
    current_task_id: Optional[str]
    created_at: Optional[datetime]
    updated_at: Optional[datetime]


class WorkerPatchRequest(BaseModel):
    dispatch_enabled: bool


class TaskResultRequest(BaseModel):
    status: str = Field(pattern="^(completed|failed)$")
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None


class ArtifactResponse(BaseModel):
    artifact_url: str


# --- Tasks / chat / images ---

class ChatMessageIn(BaseModel):
    role: str = Field(min_length=1)
    content: str


class ChatRequest(BaseModel):
    model: str = Field(min_length=1)
    worker_id: Optional[str] = None
    messages: list[ChatMessageIn] = Field(min_length=1)
    system: Optional[str] = None


class TaskCreateRequest(BaseModel):
    type: str = Field(pattern="^(chat|image|vision|embedding|transcribe)$")
    model: str = Field(min_length=1)
    worker_id: Optional[str] = None
    prompt: str = Field(default="")
    params: dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(default=5, ge=1, le=10)


class TaskIdResponse(BaseModel):
    task_id: str


class TaskResponse(BaseModel):
    task_id: str
    type: str
    model: str
    worker_id: Optional[str]
    prompt: str
    params: dict[str, Any]
    priority: int
    status: str
    result: Optional[dict[str, Any]]
    error: Optional[str]
    created_at: Optional[datetime]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]


class TaskResultResponse(BaseModel):
    task_id: str
    status: str
    result: Optional[dict[str, Any]]
    error: Optional[str]


class ImageGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1)
    negative_prompt: Optional[str] = None
    model: str = "sdxl-base-1.0"
    width: int = Field(default=1024, ge=64, le=4096)
    height: int = Field(default=1024, ge=64, le=4096)
    steps: int = Field(default=30, ge=1, le=150)
    cfg: float = Field(default=7.0, ge=0, le=30)
    seed: Optional[int] = None
    worker_id: Optional[str] = None


class ImageHistoryItem(BaseModel):
    task_id: str
    prompt: str
    model: str
    status: str
    artifact_url: Optional[str]
    created_at: Optional[datetime]


class ModelCatalogItem(BaseModel):
    name: str
    type: str
    worker_id: Optional[str] = None
    available: bool


class LogItem(BaseModel):
    id: int
    level: str
    source: str
    message: str
    task_id: Optional[str]
    worker_id: Optional[str]
    created_at: Optional[datetime]
