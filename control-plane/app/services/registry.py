"""Logika online/offline worker dan agregasi stats.

Worker dianggap offline bila last_heartbeat lebih dari 60 detik lalu.
Semua agregasi metrik (GPU/CPU/RAM/disk) hanya memakai worker online.
"""

from datetime import timedelta

from app.db import utcnow
from app.models import Task, Worker

OFFLINE_AFTER_SECONDS = 60


def is_online(worker: Worker, now=None) -> bool:
    if worker.last_heartbeat is None:
        return False
    now = now or utcnow()
    return (now - worker.last_heartbeat) <= timedelta(seconds=OFFLINE_AFTER_SECONDS)


def worker_status(worker: Worker, now=None) -> str:
    """'offline' bila heartbeat basi; selain itu status terakhir yang
    dilaporkan worker ('idle'/'busy'/...)."""
    if not is_online(worker, now):
        return "offline"
    return worker.status or "idle"


def _avg(values):
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None


def aggregate_stats(db) -> dict:
    now = utcnow()
    workers = db.query(Worker).all()
    online = [w for w in workers if is_online(w, now)]
    busy = [w for w in online if (w.status or "idle") == "busy"]
    idle = [w for w in online if (w.status or "idle") != "busy"]

    vram_total = sum(w.vram_mb or 0 for w in online)
    vram_used = sum(w.vram_used_mb or 0 for w in online)
    gpu_utils = [w.gpu_util_percent for w in online if w.gpu_util_percent is not None]

    tasks = db.query(Task).all()
    counts = {"queued": 0, "running": 0, "completed": 0, "failed": 0, "cancelled": 0}
    for t in tasks:
        if t.status in counts:
            counts[t.status] += 1

    return {
        "workers": {
            "total": len(workers),
            "online": len(online),
            "idle": len(idle),
            "busy": len(busy),
            "offline": len(workers) - len(online),
        },
        "gpu": {
            "count": sum(1 for w in online if w.gpu),
            "vram_total_mb": vram_total,
            "vram_used_mb": vram_used,
            "util_percent_avg": _avg(gpu_utils),
        },
        "cpu_percent_avg": _avg([w.cpu_percent for w in online]),
        "ram_percent_avg": _avg([w.ram_percent for w in online]),
        "disk_percent_avg": _avg([w.disk_percent for w in online]),
        "tasks": {**counts, "total": len(tasks)},
    }
