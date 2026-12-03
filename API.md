# API.md — MUSE AI ORCHESTRATOR

Base URL: control plane (mis. `http://localhost:8000` dev, atau URL server production).
OpenAPI interaktif: `GET /docs` (Swagger UI), `GET /openapi.json`.

Semua respons error berbentuk JSON: `{ "detail": "<pesan>" }`.

## Auth

### Admin (dashboard)

```
POST /api/auth/login
Body: { "username": "admin", "password": "…" }
→ 200 { "access_token": "<opaque>", "token_type": "bearer" }
→ 401 { "detail": "Invalid credentials" }
```

Kredensial dari env `ORCHESTRATOR_ADMIN_USER` /
`ORCHESTRATOR_ADMIN_PASSWORD` (default `admin` / `change-me` — wajib diganti
di production). Token berlaku 24 jam, disimpan server-side (in-memory);
restart server membatalkan semua token. Semua endpoint admin membutuhkan
header:

```
Authorization: Bearer <access_token>
```

Tanpa/menggunakan token yang salah → `401`.

### Worker

```
X-Worker-Token: <WORKER_TOKEN>
```

Nilai dari env `WORKER_TOKEN` di control plane. Bila env tidak di-set, semua
endpoint worker menjawab `503` (`Worker token not configured`). Token salah
→ `401`.

## Health & stats

```
GET  /api/health          (tanpa auth)
→ 200 { "status": "ok", "version": "0.1.0", "time": "2026-…+00:00", "db": "ok"|"error" }

GET  /api/stats           (admin)
→ 200 {
      "workers": { "total": 1, "online": 1, "idle": 1, "busy": 0, "offline": 0 },
      "gpu": { "count": 1, "vram_total_mb": 15360, "vram_used_mb": 0, "util_percent_avg": 0.0 },
      "cpu_percent_avg": 5.0, "ram_percent_avg": 10.0, "disk_percent_avg": 1.0,
      "tasks": { "queued": 0, "running": 0, "completed": 2, "failed": 0, "cancelled": 0, "total": 2 }
    }
```

Agregat GPU/CPU/RAM/disk hanya dari worker **online**. Bila tidak ada worker
online, field agregat bernilai `null`/`0` (bukan angka palsu).

## Workers

```
GET    /api/workers                    (admin) → daftar worker + status online/offline
GET    /api/workers/{id}               (admin)
DELETE /api/workers/{id}               (admin) → hapus registrasi
PATCH  /api/workers/{id}               (admin) Body: { "dispatch_enabled": true|false }

POST   /api/workers/register           (worker token)
Body: {
  "worker_id": "opsional, bila kosong dibuatkan uuid",
  "name": "colab-worker-1",
  "type": "gpu-colab",
  "capabilities": ["chat", "image", "vision", "embedding", "transcribe"],
  "models": ["qwen3:8b", "sdxl-base-1.0"],
  "gpu": "Tesla T4" | null,
  "vram_mb": 15360 | null,
  "cpu_cores": 2 | null,
  "ram_mb": 12968 | null,
  "disk_gb": 113.0 | null
}
→ 200 { "worker_id": "…" }   (upsert berdasarkan worker_id)

POST   /api/workers/{id}/heartbeat     (worker token)
Body: {
  "status": "idle" | "busy" | "starting" | "error",
  "gpu_util_percent": 0.0 | null,
  "vram_used_mb": 0 | null,
  "cpu_percent": 5.0 | null,
  "ram_percent": 10.0 | null,
  "disk_percent": 1.0 | null,
  "current_task_id": "…" | null
}
→ 200 { "ok": true }

GET    /api/workers/{id}/next-task     (worker token)
→ 200 { task lengkap }  — task queued tertua yang cocok capability worker
→ 204 No Content       — tidak ada task yang cocok
```

Worker dianggap **offline** bila heartbeat terakhir > 60 detik.

## Tasks

```
POST   /api/tasks                      (admin)
Body: {
  "type": "chat" | "image" | "vision" | "embedding" | "transcribe",
  "model": "qwen3:8b",
  "worker_id": "opsional",
  "prompt": "…",
  "params": { … } (default {}),
  "priority": 5            (1–10, default 5)
}
→ 200 { "task_id": "…" }

GET    /api/tasks?status=&worker_id=&limit=100   (admin, limit default 50, maks 100)
GET    /api/tasks/{id}                 (admin)
POST   /api/tasks/{id}/cancel          (admin)
→ 200 task dengan status "cancelled"
→ 409 bila task sudah terminal (completed/failed/cancelled)

GET    /api/results/{task_id}          (admin)
→ 200 { "task_id": "…", "status": "completed", "result": {…}, "error": null }

POST   /api/workers/{id}/tasks/{task_id}/result   (worker token)
Body: { "status": "completed" | "failed", "result": {…} | null, "error": "…" | null }
→ 200 task yang diperbarui
→ 409 bila task sudah di-cancel (result tidak diterapkan)

POST   /api/workers/{id}/tasks/{task_id}/artifact (worker token)
multipart form: field "image" = file gambar
→ 200 { "artifact_url": "/api/images/{task_id}" }
```

## Chat

```
POST   /api/chat                       (admin)
Body: {
  "model": "qwen3:8b",
  "worker_id": "opsional",
  "messages": [ { "role": "user", "content": "halo" } ],
  "system": "opsional"
}
→ 200 { "task_id": "…" }   (task type "chat"; frontend polling GET /api/tasks/{id})
```

## Images

```
POST   /api/images/generate            (admin)
Body: {
  "prompt": "…",
  "negative_prompt": "…" (opsional),
  "model": "sdxl-base-1.0" (default),
  "width": 1024 (default), "height": 1024 (default),
  "steps": 30 (default), "cfg": 7.0 (default),
  "seed": 123 (opsional), "worker_id": "opsional"
}
→ 200 { "task_id": "…" }

GET    /api/images                     (admin)
→ daftar history: [ { "task_id", "prompt", "model", "status",
                      "artifact_url", "created_at" } ]

GET    /api/images/{task_id}           (admin — butuh Bearer!)
→ 200 file gambar (PNG) — frontend mengambil via fetch ber-auth + blob URL
→ 404 bila task belum punya artifact
→ 401 tanpa token
```

## Models

```
GET    /api/models                     (admin)
→ 200 [
      { "name": "qwen3:8b", "type": "llm", "worker_id": "…",
        "available": true, "capabilities": ["chat", "reasoning", "coding"] },
      { "name": "qwen2.5vl:3b", "type": "vision", … },
      { "name": "nomic-embed-text", "type": "embedding", … },
      { "name": "faster-whisper-base", "type": "audio", … },
      { "name": "faster-whisper-small", "type": "audio", … },
      { "name": "sdxl-base-1.0", "type": "image", … }
    ]
```

`available = true` hanya bila ada worker **online** yang melaporkan model itu.
`worker_id` berisi id worker online yang memilikinya, atau `null`.

## Logs

```
GET    /api/logs?level=&source=&limit=200   (admin; limit default 100, maks 200)
→ 200 [ { "id", "level", "source", "message", "task_id", "created_at" } ]
```

Log penting (registrasi worker, task dibuat/selesai/gagal, login gagal)
disimpan ke tabel `logs`. Secret/token tidak pernah ditulis ke log.

## Rate limiting

Semua endpoint dibatasi 120 request/menit per IP (middleware in-memory).
Bila lewat: `429 { "detail": "Rate limit exceeded" }`.

## Contoh alur (curl)

```bash
BASE=http://localhost:8000
TOKEN=$(curl -s -X POST $BASE/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"change-me"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

curl -s $BASE/api/stats -H "Authorization: Bearer $TOKEN"
curl -s -X POST $BASE/api/chat -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen3:8b","messages":[{"role":"user","content":"halo"}]}'
```
