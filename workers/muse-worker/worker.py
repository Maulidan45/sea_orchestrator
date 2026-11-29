"""Muse worker connector — entry point: ``python -m worker``.

Loop: register -> heartbeat (periodic) -> poll next task -> execute the
matching adapter -> POST the result (multipart upload for images).
Reconnects with exponential backoff (1s, 2s, 4s, ... capped at 60s)
when the control plane is unreachable. A failed task never kills the
worker; only a missing/invalid config exits at startup.

No secret is ever logged (the worker token is redacted everywhere).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import time
from typing import Any

import requests

from adapters import WorkerAdapterError
from adapters import audio as audio_adapter
from adapters import comfyui as comfyui_adapter
from adapters import embedding as embedding_adapter
from adapters import ollama as ollama_adapter
from adapters import vision as vision_adapter
from config import ConfigError, WorkerConfig, load_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("muse-worker")

TASK_TYPES = ("chat", "image", "vision", "embedding", "transcribe")

# Backoff: 1, 2, 4, 8, 16, 32, 60, 60, ...
BACKOFF_INITIAL = 1.0
BACKOFF_MAX = 60.0


def backoff_delay(attempt: int) -> float:
    """Exponential backoff for attempt 0, 1, 2, ... capped at 60s."""
    return min(BACKOFF_INITIAL * (2 ** attempt), BACKOFF_MAX)


def _redact(obj: Any) -> Any:
    """Deep-copy a payload with anything token-like redacted (for logs)."""
    if isinstance(obj, dict):
        return {
            k: ("***" if "token" in k.lower() or "secret" in k.lower() else _redact(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_redact(v) for v in obj]
    return obj


def get_gpu_info() -> dict | None:
    """GPU info from nvidia-smi, or None when no NVIDIA GPU is present."""
    if shutil.which("nvidia-smi") is None:
        return None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,"
             "utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return None
    if not out:
        return None
    parts = [p.strip() for p in out.splitlines()[0].split(",")]
    if len(parts) < 3:
        return None
    try:
        info: dict[str, Any] = {
            "name": parts[0],
            "memory_total_mb": int(parts[1]),
            "memory_used_mb": int(parts[2]),
        }
    except ValueError:
        return {"name": parts[0]}
    if len(parts) >= 4:
        try:
            info["utilization_percent"] = int(parts[3])
        except ValueError:
            pass
    return info


def get_system_metrics() -> dict:
    """Best-effort CPU/RAM metrics; fields are None when psutil is absent."""
    metrics: dict[str, Any] = {"cpu_percent": None, "memory_percent": None}
    try:
        import psutil

        metrics["cpu_percent"] = psutil.cpu_percent(interval=None)
        metrics["memory_percent"] = psutil.virtual_memory().percent
    except ImportError:
        log.debug("psutil not installed; system metrics unavailable.")
    except Exception as exc:  # psutil can fail on exotic platforms
        log.debug("psutil metrics failed: %s", exc)
    gpu = get_gpu_info()
    if gpu is not None:
        metrics["gpu"] = gpu
    return metrics


def _auth_headers(cfg: WorkerConfig) -> dict:
    # Server (control-plane/app/auth.py) membaca HANYA header X-Worker-Token.
    # Authorization: Bearer tetap dikirim untuk kompatibilitas, tapi tanpa
    # X-Worker-Token semua endpoint worker menolak 401 — bug yang ditemukan
    # saat registrasi worker pertama (29 Nov 2026).
    return {
        "X-Worker-Token": cfg.worker_token,
        "Authorization": f"Bearer {cfg.worker_token}",
    }


def detect_capabilities(cfg: WorkerConfig) -> dict:
    """Probe local backends; capabilities list only what actually answers."""
    capabilities: list[str] = []
    models: list[str] = []
    try:
        models = ollama_adapter.list_models(cfg.ollama_url, timeout=10)
        if models:
            capabilities.extend(["chat", "embedding", "vision"])
    except WorkerAdapterError as exc:
        log.warning("Ollama not reachable at %s: %s", cfg.ollama_url, exc)
    try:
        resp = requests.get(f"{cfg.comfyui_url.rstrip('/')}/system_stats", timeout=10)
        if resp.status_code == 200:
            capabilities.append("image")
    except requests.RequestException as exc:
        log.warning("ComfyUI not reachable at %s: %s", cfg.comfyui_url, exc)
    if audio_adapter.WhisperModel is not None:
        capabilities.append("transcribe")
    # Deduplicate, keep a stable order.
    seen: list[str] = []
    for cap in capabilities:
        if cap not in seen:
            seen.append(cap)
    return {"capabilities": seen, "models": models}


def build_register_payload(cfg: WorkerConfig) -> dict:
    detected = detect_capabilities(cfg)
    gpu = get_gpu_info()
    # Server (WorkerRegisterRequest) mengharapkan gpu berupa STRING nama GPU
    # dan vram_mb integer. Mengirim dict mentah dari get_gpu_info() ditolak
    # 422 — bug yang ditemukan saat registrasi worker pertama (29 Nov 2026).
    payload: dict[str, Any] = {
        "worker_id": cfg.worker_id,
        "name": cfg.worker_name,
        "type": cfg.worker_type,
        "capabilities": detected["capabilities"],
        "models": detected["models"],
        "gpu": gpu["name"] if gpu else None,
        "vram_mb": gpu.get("memory_total_mb") if gpu else None,
        "ollama_url": cfg.ollama_url,
        "comfyui_url": cfg.comfyui_url,
    }
    # Info host best-effort (schema server mendukung ketiganya).
    try:
        import psutil

        payload["cpu_cores"] = psutil.cpu_count(logical=True)
        payload["ram_mb"] = int(psutil.virtual_memory().total // (1024 * 1024))
    except Exception:
        pass
    try:
        total, _used, _free = shutil.disk_usage("/")
        payload["disk_gb"] = round(total / (1024 ** 3), 1)
    except Exception:
        pass
    return payload


def register(cfg: WorkerConfig) -> bool:
    payload = build_register_payload(cfg)
    log.info("Registering worker %s (%s) ...", cfg.worker_id, cfg.worker_type)
    try:
        resp = requests.post(
            cfg.register_url, json=payload, headers=_auth_headers(cfg), timeout=30,
        )
    except requests.RequestException as exc:
        log.warning("Register failed (connection): %s", exc)
        return False
    if resp.status_code >= 400:
        log.warning("Register failed: HTTP %s: %s", resp.status_code, resp.text[:300])
        return False
    log.info("Registered. Capabilities: %s", payload.get("capabilities"))
    return True


def send_heartbeat(cfg: WorkerConfig) -> bool:
    # Payload HARUS datar mengikuti HeartbeatRequest server (status,
    # gpu_util_percent, vram_used_mb, cpu_percent, ram_percent,
    # disk_percent). Bentuk lama {"worker_id", "metrics": {...}} diabaikan
    # pydantic sebagai extra fields sehingga metrik tidak pernah tersimpan.
    metrics = get_system_metrics()
    gpu = metrics.get("gpu") or {}
    try:
        _total, _used, _free = shutil.disk_usage("/")
        disk_percent = round(_used / _total * 100, 1) if _total else None
    except Exception:
        disk_percent = None
    payload = {
        "status": "idle",
        "cpu_percent": metrics.get("cpu_percent"),
        "ram_percent": metrics.get("memory_percent"),
        "disk_percent": disk_percent,
        "vram_used_mb": gpu.get("memory_used_mb"),
        "gpu_util_percent": gpu.get("utilization_percent"),
    }
    try:
        resp = requests.post(
            cfg.heartbeat_url, json=payload, headers=_auth_headers(cfg), timeout=15,
        )
    except requests.RequestException as exc:
        log.warning("Heartbeat failed (connection): %s", exc)
        return False
    if resp.status_code >= 400:
        log.warning("Heartbeat failed: HTTP %s", resp.status_code)
        return False
    log.debug("Heartbeat OK.")
    return True


def poll_next_task(cfg: WorkerConfig) -> dict | None:
    """GET next task; returns the task dict, or None when there is none."""
    resp = requests.get(
        cfg.next_task_url, headers=_auth_headers(cfg), timeout=30,
    )
    if resp.status_code == 204:
        return None
    if resp.status_code >= 400:
        raise WorkerAdapterError(
            f"Poll next-task returned HTTP {resp.status_code}: {resp.text[:300]}"
        )
    try:
        data = resp.json()
    except ValueError as exc:
        raise WorkerAdapterError(f"Poll next-task returned non-JSON: {exc}") from exc
    if not data:
        return None
    # Control plane may return {"task": {...}} or the task directly.
    return data.get("task", data) if isinstance(data, dict) else data


def fetch_task_status(cfg: WorkerConfig, task_id: str) -> str | None:
    """Current status of a task, or None if it cannot be read."""
    try:
        resp = requests.get(
            cfg.task_status_url(task_id), headers=_auth_headers(cfg), timeout=15,
        )
        if resp.status_code != 200:
            return None
        return resp.json().get("status")
    except (requests.RequestException, ValueError):
        return None


def submit_result(cfg: WorkerConfig, task_id: str, *, status: str,
                  result: dict | None = None, error: str | None = None,
                  artifact: tuple[str, bytes, str] | None = None) -> bool:
    """POST a task result. ``artifact`` = (filename, bytes, mime) for images."""
    url = cfg.result_url(task_id)
    try:
        if artifact is not None:
            filename, blob, mime = artifact
            files = {"file": (filename, blob, mime)}
            data = {"status": status,
                    "result": json.dumps(result or {})}
            if error:
                data["error"] = error
            resp = requests.post(
                url, data=data, files=files, headers=_auth_headers(cfg), timeout=120,
            )
        else:
            payload: dict[str, Any] = {"status": status}
            if result is not None:
                payload["result"] = result
            if error:
                payload["error"] = error
            resp = requests.post(
                url, json=payload, headers=_auth_headers(cfg), timeout=60,
            )
    except requests.RequestException as exc:
        log.warning("Submit result for task %s failed (connection): %s", task_id, exc)
        return False
    if resp.status_code >= 400:
        log.warning("Submit result for task %s failed: HTTP %s",
                    task_id, resp.status_code)
        return False
    return True


def execute_task(cfg: WorkerConfig, task: dict) -> tuple[dict | None, tuple | None]:
    """Run one task through its adapter.

    Returns (result_dict, artifact_or_None). Raises WorkerAdapterError
    (or ValueError for bad input) on failure; the caller reports it.
    """
    task_id = task.get("id") or task.get("task_id") or "unknown"
    task_type = (task.get("type") or "").lower()
    params = task.get("params") or task.get("input") or {}

    # Cancellation guard: do not start heavy work on a cancelled task.
    status = fetch_task_status(cfg, str(task_id))
    if status in ("cancelled", "canceled"):
        raise WorkerAdapterError(f"Task {task_id} was cancelled before execution.")

    if task_type == "chat":
        text = ollama_adapter.chat(
            cfg.ollama_url,
            params.get("model", "qwen3:8b"),
            params.get("messages", []),
            system=params.get("system"),
        )
        return {"text": text, "model": params.get("model", "qwen3:8b")}, None

    if task_type == "embedding":
        vector = embedding_adapter.embed_text(
            cfg.ollama_url, params.get("text", ""),
            model=params.get("model", embedding_adapter.DEFAULT_MODEL),
        )
        return {"embedding": vector,
                "model": params.get("model", embedding_adapter.DEFAULT_MODEL)}, None

    if task_type == "vision":
        text = vision_adapter.analyze_image(
            cfg.ollama_url,
            prompt=params.get("prompt", "Describe this image."),
            image_base64=params.get("image_base64", params.get("image", "")),
            model=params.get("model", vision_adapter.DEFAULT_MODEL),
        )
        return {"text": text, "model": params.get("model", vision_adapter.DEFAULT_MODEL)}, None

    if task_type == "image":
        workflow_path = params.get("workflow_path") or os.environ.get(
            "COMFYUI_WORKFLOW_PATH"
        )
        image_bytes, filename = comfyui_adapter.generate(
            cfg.comfyui_url,
            prompt=params.get("prompt", ""),
            negative_prompt=params.get("negative_prompt", ""),
            width=int(params.get("width", 1024)),
            height=int(params.get("height", 1024)),
            steps=int(params.get("steps", 30)),
            cfg=float(params.get("cfg", 7.0)),
            seed=int(params.get("seed", 0)),
            workflow_path=workflow_path,
        )
        result = {"filename": filename,
                  "prompt": params.get("prompt", ""),
                  "width": int(params.get("width", 1024)),
                  "height": int(params.get("height", 1024))}
        return result, (filename, image_bytes, "image/png")

    if task_type == "transcribe":
        audio_path = params.get("audio_path") or params.get("file_path", "")
        result = audio_adapter.transcribe(
            audio_path, model_size=params.get("model_size", "base"),
        )
        return result, None

    raise WorkerAdapterError(
        f"Unknown task type {task_type!r}. Supported: {', '.join(TASK_TYPES)}."
    )


def run(cfg: WorkerConfig) -> None:
    """Main loop. Returns only on KeyboardInterrupt / fatal error."""
    log.info("Muse worker %s starting (type=%s).", cfg.worker_id, cfg.worker_type)
    log.info("Control plane: %s | Ollama: %s | ComfyUI: %s",
             cfg.control_plane_url, cfg.ollama_url, cfg.comfyui_url)
    attempt = 0
    last_heartbeat = 0.0
    while True:
        try:
            if not register(cfg):
                raise WorkerAdapterError("registration failed")
            attempt = 0  # connected again — reset backoff
            while True:
                now = time.monotonic()
                if now - last_heartbeat >= cfg.heartbeat_interval:
                    send_heartbeat(cfg)
                    last_heartbeat = time.monotonic()
                try:
                    task = poll_next_task(cfg)
                except WorkerAdapterError as exc:
                    log.warning("Poll failed: %s", exc)
                    break  # drop to reconnect/backoff
                if task is None:
                    time.sleep(cfg.poll_interval)
                    continue
                task_id = str(task.get("id") or task.get("task_id") or "unknown")
                log.info("Got task %s type=%s", task_id, task.get("type"))
                try:
                    result, artifact = execute_task(cfg, task)
                    ok = submit_result(cfg, task_id, status="completed",
                                       result=result, artifact=artifact)
                    log.info("Task %s completed (result posted: %s).", task_id, ok)
                except WorkerAdapterError as exc:
                    log.warning("Task %s failed: %s", task_id, exc)
                    submit_result(cfg, task_id, status="failed", error=str(exc))
                except Exception as exc:  # never let one task kill the worker
                    log.exception("Task %s crashed unexpectedly: %s", task_id, exc)
                    submit_result(cfg, task_id, status="failed", error=str(exc))
        except KeyboardInterrupt:
            log.info("Shutting down (keyboard interrupt).")
            return
        except Exception as exc:
            log.warning("Worker loop error: %s", exc)
        delay = backoff_delay(attempt)
        attempt += 1
        log.info("Reconnecting in %.0fs (attempt %d)...", delay, attempt)
        time.sleep(delay)


def main() -> int:
    # Load .env next to this file if present (never required, never logged).
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.isfile(env_path):
        for line in open(env_path, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    try:
        cfg = load_config()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    try:
        run(cfg)
    except KeyboardInterrupt:
        log.info("Shutting down.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
