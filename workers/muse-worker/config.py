"""Worker configuration — 100% from environment variables.

No secrets are ever hard-coded here. CONTROL_PLANE_URL and WORKER_TOKEN
are mandatory; everything else has a safe default.
"""
from __future__ import annotations

import os
import socket
import uuid
from dataclasses import dataclass


class ConfigError(ValueError):
    """Raised when a required environment variable is missing/invalid."""


def _default_worker_id() -> str:
    return f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"


@dataclass(frozen=True)
class WorkerConfig:
    control_plane_url: str
    worker_token: str
    worker_id: str
    worker_name: str
    worker_type: str = "gpu-colab"
    ollama_url: str = "http://127.0.0.1:11434"
    comfyui_url: str = "http://127.0.0.1:8188"
    poll_interval: int = 5
    heartbeat_interval: int = 15

    @property
    def register_url(self) -> str:
        return f"{self.control_plane_url.rstrip('/')}/api/workers/register"

    @property
    def heartbeat_url(self) -> str:
        return (
            f"{self.control_plane_url.rstrip('/')}"
            f"/api/workers/{self.worker_id}/heartbeat"
        )

    @property
    def next_task_url(self) -> str:
        return (
            f"{self.control_plane_url.rstrip('/')}"
            f"/api/workers/{self.worker_id}/next-task"
        )

    def result_url(self, task_id: str) -> str:
        return (
            f"{self.control_plane_url.rstrip('/')}"
            f"/api/tasks/{task_id}/result"
        )

    def task_status_url(self, task_id: str) -> str:
        return (
            f"{self.control_plane_url.rstrip('/')}"
            f"/api/tasks/{task_id}"
        )


def load_config(env: dict | None = None) -> WorkerConfig:
    """Load configuration from the environment (or a supplied mapping).

    Raises ConfigError with a clear message when a required variable is
    missing, so the worker fails fast instead of polling a wrong URL.
    """
    source = os.environ if env is None else env

    control_plane_url = str(source.get("CONTROL_PLANE_URL", "") or "").strip()
    worker_token = str(source.get("WORKER_TOKEN", "") or "").strip()

    if not control_plane_url:
        raise ConfigError(
            "CONTROL_PLANE_URL is required but is not set. "
            "Set it to your control-plane base URL, e.g. "
            "CONTROL_PLANE_URL=http://localhost:8000"
        )
    if not worker_token:
        raise ConfigError(
            "WORKER_TOKEN is required but is not set. "
            "Set WORKER_TOKEN to the token issued by the control plane. "
            "Never commit a real token to git."
        )

    worker_id = str(source.get("WORKER_ID", "") or "").strip() or _default_worker_id()
    worker_name = str(source.get("WORKER_NAME", "") or "").strip() or worker_id

    return WorkerConfig(
        control_plane_url=control_plane_url,
        worker_token=worker_token,
        worker_id=worker_id,
        worker_name=worker_name,
        worker_type=str(source.get("WORKER_TYPE", "") or "gpu-colab").strip()
        or "gpu-colab",
        ollama_url=str(source.get("OLLAMA_URL", "") or "http://127.0.0.1:11434").strip()
        or "http://127.0.0.1:11434",
        comfyui_url=str(source.get("COMFYUI_URL", "") or "http://127.0.0.1:8188").strip()
        or "http://127.0.0.1:8188",
        poll_interval=_get_int_from(source, "WORKER_POLL_INTERVAL", 5),
        heartbeat_interval=_get_int_from(source, "WORKER_HEARTBEAT_INTERVAL", 15),
    )


def _get_int_from(source: dict, name: str, default: int) -> int:
    raw = str(source.get(name, "") or "")
    if raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(
            f"Environment variable {name} must be an integer, got {raw!r}."
        ) from exc
