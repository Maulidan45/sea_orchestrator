"""Pytest + TestClient untuk control-plane.

Env di-set SEBELUM import app, dan DATABASE_URL diarahkan ke file SQLite
temp supaya test tidak menyentuh storage/orchestrator.db.
"""

import os
import tempfile

os.environ["WORKER_TOKEN"] = "test-token"
os.environ["ORCHESTRATOR_ADMIN_USER"] = "admin"
os.environ["ORCHESTRATOR_ADMIN_PASSWORD"] = "test-pass"

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"

import pytest
from fastapi.testclient import TestClient

from app.main import app

WORKER_HEADERS = {"X-Worker-Token": "test-token"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def admin_headers(client):
    r = client.post("/api/auth/login",
                    json={"username": "admin", "password": "test-pass"})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    assert r.json()["token_type"] == "bearer"
    return {"Authorization": f"Bearer {token}"}


def test_health_no_auth(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["version"] == "0.1.0"
    assert body["db"] == "ok"
    assert "time" in body


def test_login_wrong_password(client):
    r = client.post("/api/auth/login",
                    json={"username": "admin", "password": "salah"})
    assert r.status_code == 401
    assert "detail" in r.json()


def test_login_ok(client, admin_headers):
    assert admin_headers["Authorization"].startswith("Bearer ")


def test_admin_endpoint_without_token_rejected(client):
    r = client.get("/api/stats")
    assert r.status_code == 401
    r = client.get("/api/workers")
    assert r.status_code == 401


def test_worker_endpoint_without_token_rejected(client):
    r = client.post("/api/workers/register", json={
        "name": "w", "type": "gpu", "capabilities": ["chat"], "models": [],
    })
    assert r.status_code == 401


def test_register_and_heartbeat(client):
    r = client.post("/api/workers/register", json={
        "worker_id": "worker-1", "name": "Worker Satu", "type": "gpu",
        "capabilities": ["chat", "image"], "models": ["qwen3:8b", "sdxl-base-1.0"],
        "gpu": "RTX 4090", "vram_mb": 24576, "cpu_cores": 16,
        "ram_mb": 65536, "disk_gb": 1000.0,
    }, headers=WORKER_HEADERS)
    assert r.status_code == 200, r.text
    assert r.json()["worker_id"] == "worker-1"

    r = client.post("/api/workers/worker-1/heartbeat", json={
        "status": "idle", "gpu_util_percent": 10.0, "vram_used_mb": 1024,
        "cpu_percent": 20.0, "ram_percent": 30.0, "disk_percent": 40.0,
        "current_task_id": None,
    }, headers=WORKER_HEADERS)
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_create_task_and_next_task_and_result(client, admin_headers):
    r = client.post("/api/tasks", json={
        "type": "chat", "model": "qwen3:8b", "prompt": "halo",
        "params": {}, "priority": 5,
    }, headers=admin_headers)
    assert r.status_code == 200, r.text
    task_id = r.json()["task_id"]

    r = client.get("/api/workers/worker-1/next-task", headers=WORKER_HEADERS)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["task_id"] == task_id
    assert body["status"] == "running"

    r = client.post(f"/api/workers/worker-1/tasks/{task_id}/result", json={
        "status": "completed", "result": {"text": "halo juga"}, "error": None,
    }, headers=WORKER_HEADERS)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed"

    r = client.get(f"/api/results/{task_id}", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["result"] == {"text": "halo juga"}


def test_next_task_empty_returns_204(client):
    r = client.get("/api/workers/worker-1/next-task", headers=WORKER_HEADERS)
    assert r.status_code == 204


def test_cancel_task(client, admin_headers):
    r = client.post("/api/tasks", json={
        "type": "chat", "model": "qwen3:8b", "prompt": "batalkan saya",
    }, headers=admin_headers)
    task_id = r.json()["task_id"]
    r = client.post(f"/api/tasks/{task_id}/cancel", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled"
    # Cancel kedua kali harus ditolak.
    r = client.post(f"/api/tasks/{task_id}/cancel", headers=admin_headers)
    assert r.status_code == 409


def test_image_generate_and_history(client, admin_headers):
    r = client.post("/api/images/generate", json={
        "prompt": "kucing astronot", "width": 512, "height": 512,
    }, headers=admin_headers)
    assert r.status_code == 200, r.text
    task_id = r.json()["task_id"]

    r = client.get("/api/images", headers=admin_headers)
    assert r.status_code == 200
    assert any(item["task_id"] == task_id for item in r.json())

    # Tanpa token -> 401; dengan token tapi belum ada artifact -> 404.
    r = client.get(f"/api/images/{task_id}")
    assert r.status_code == 401
    r = client.get(f"/api/images/{task_id}", headers=admin_headers)
    assert r.status_code == 404


def test_chat_creates_task(client, admin_headers):
    r = client.post("/api/chat", json={
        "model": "qwen3:8b",
        "messages": [{"role": "user", "content": "apa kabar?"}],
    }, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert "task_id" in r.json()


def test_models_catalog(client, admin_headers):
    r = client.get("/api/models", headers=admin_headers)
    assert r.status_code == 200
    by_name = {m["name"]: m for m in r.json()}
    assert by_name["qwen3:8b"]["available"] is True
    assert by_name["qwen3:8b"]["worker_id"] == "worker-1"
    assert by_name["nomic-embed-text"]["available"] is False
    assert by_name["nomic-embed-text"]["worker_id"] is None


def test_stats(client, admin_headers):
    r = client.get("/api/stats", headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["workers"]["total"] >= 1
    assert body["workers"]["online"] >= 1
    assert body["tasks"]["total"] >= 3
    assert body["tasks"]["completed"] >= 1
    assert body["tasks"]["cancelled"] >= 1


def test_logs(client, admin_headers):
    r = client.get("/api/logs", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert len(r.json()) >= 1
    assert any("registered" in item["message"] for item in r.json())
    r = client.get("/api/logs?level=WARNING", headers=admin_headers)
    assert r.status_code == 200
    assert all(item["level"] == "WARNING" for item in r.json())


def test_artifact_upload(client, admin_headers):
    r = client.post("/api/images/generate", json={"prompt": "tes artifact"},
                    headers=admin_headers)
    task_id = r.json()["task_id"]
    # Klaim task oleh worker (kuras antrean: selesaikan task lama dulu bila
    # ada) sampai task image baru ini yang terambil.
    for _ in range(10):
        r = client.get("/api/workers/worker-1/next-task", headers=WORKER_HEADERS)
        assert r.status_code == 200, r.text
        claimed = r.json()["task_id"]
        if claimed == task_id:
            break
        done = client.post(
            f"/api/workers/worker-1/tasks/{claimed}/result",
            json={"status": "completed", "result": {}, "error": None},
            headers=WORKER_HEADERS)
        assert done.status_code == 200, done.text
    else:
        raise AssertionError("task image tidak pernah terambil worker")
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    r = client.post(f"/api/workers/worker-1/tasks/{task_id}/artifact",
                    files={"image": ("out.png", png, "image/png")},
                    headers=WORKER_HEADERS)
    assert r.status_code == 200, r.text
    assert r.json()["artifact_url"] == f"/api/images/{task_id}"
    r = client.get(f"/api/images/{task_id}", headers=admin_headers)
    assert r.status_code == 200
    assert r.content == png
