"""Semua tabel SQLAlchemy 2.0 dalam satu file model.

Tabel: workers, tasks, chat_messages, images, logs.
"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)

from app.db import Base, utcnow


class Worker(Base):
    __tablename__ = "workers"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False)
    type = Column(String, nullable=False, default="gpu")
    capabilities = Column(JSON, nullable=False, default=list)
    models = Column(JSON, nullable=False, default=list)
    gpu = Column(String, nullable=True)
    vram_mb = Column(Integer, nullable=True)
    cpu_cores = Column(Integer, nullable=True)
    ram_mb = Column(Integer, nullable=True)
    disk_gb = Column(Float, nullable=True)
    # Status terakhir yang dilaporkan worker via heartbeat ("idle"/"busy"/...).
    # Online/offline DIHITUNG dari last_heartbeat (lihat services/registry.py),
    # bukan dari kolom ini.
    status = Column(String, nullable=False, default="idle")
    dispatch_enabled = Column(Boolean, nullable=False, default=True)
    last_heartbeat = Column(DateTime, nullable=False, default=utcnow)
    gpu_util_percent = Column(Float, nullable=True)
    vram_used_mb = Column(Integer, nullable=True)
    cpu_percent = Column(Float, nullable=True)
    ram_percent = Column(Float, nullable=True)
    disk_percent = Column(Float, nullable=True)
    current_task_id = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class Task(Base):
    __tablename__ = "tasks"

    id = Column(String, primary_key=True, index=True)
    type = Column(String, nullable=False)  # chat|image|vision|embedding|transcribe
    model = Column(String, nullable=False)
    worker_id = Column(String, ForeignKey("workers.id"), nullable=True)
    prompt = Column(Text, nullable=False, default="")
    params = Column(JSON, nullable=False, default=dict)
    priority = Column(Integer, nullable=False, default=5)
    status = Column(String, nullable=False, default="queued")
    # queued|running|completed|failed|cancelled
    result = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(String, ForeignKey("tasks.id"), nullable=False, index=True)
    role = Column(String, nullable=False)  # system|user|assistant
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Image(Base):
    __tablename__ = "images"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(String, ForeignKey("tasks.id"), nullable=False, unique=True, index=True)
    prompt = Column(Text, nullable=False, default="")
    model = Column(String, nullable=False, default="sdxl-base-1.0")
    artifact_path = Column(String, nullable=True)  # path lokal / key S3
    artifact_url = Column(String, nullable=True)  # URL publik pengambilan
    status = Column(String, nullable=False, default="queued")
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Log(Base):
    __tablename__ = "logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    level = Column(String, nullable=False, default="INFO")
    source = Column(String, nullable=False, default="api")
    message = Column(Text, nullable=False)
    task_id = Column(String, nullable=True)
    worker_id = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
