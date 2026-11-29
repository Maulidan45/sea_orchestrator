# ARCHITECTURE.md — MUSE AI ORCHESTRATOR

## Gambaran

Sistem terdiri dari 3 komponen dengan boundary jelas. Tidak ada komponen yang
mengakses komponen lain secara langsung kecuali melalui jalur yang ditulis di
sini.

```
┌──────────────┐   HTTPS + Bearer    ┌────────────────────┐
│   Frontend   │ ──────────────────► │   Control Plane    │
│ React SPA    │  VITE_API_URL       │   FastAPI          │
│ (Railway)    │                     │   (Railway)        │
└──────────────┘                     │  SQLite / Postgres │
                                     │  Local/S3 storage  │
                                     └───────▲────────────┘
                                             │ polling outbound
                                             │ (X-Worker-Token)
                                     ┌───────┴────────────┐
                                     │   GPU Worker       │
                                     │   (Colab runtime)  │
                                     │   Ollama · ComfyUI │
                                     └────────────────────┘
```

## Prinsip desain

1. **Control plane tidak punya GPU dan tidak menjalankan inference.**
   Ia hanya menyimpan state (worker, task, history, log) dan mengoordinasi.
2. **Worker selalu yang memulai koneksi** (outbound HTTPS polling). Runtime
   Colab tidak punya inbound port publik, jadi tidak ada endpoint worker yang
   diekspos ke internet.
3. **Satu model/task per worker** sesuai kapasitas. Tidak ada distributed
   inference antar runtime — setiap runtime adalah mesin terpisah (Tesla T4
   15 GB VRAM, 2 CPU, ~12,67 GB RAM, ~113 GB disk per runtime).
4. **Tidak ada data palsu.** Status worker/GPU/task/model selalu berasal dari
   heartbeat dan hasil nyata. Bila tidak ada worker, dashboard menampilkan
   empty state.
5. **Storage modular.** Gambar disimpan via adapter (`LocalStorage` /
   `S3Storage`), bukan blob di database.

## Komponen

### 1. Frontend (`frontend/`)

- React 18 + TypeScript (strict) + Vite + Tailwind CSS, dark mode default.
- Routing: React Router — Login, Overview, AI Chat, Image Generation,
  Workers, Task Manager, Model Manager, Logs, Settings.
- Auth: token admin di `localStorage`, dikirim sebagai `Authorization: Bearer`.
- API base dari `VITE_API_URL` (dibangun ke dalam bundle saat build; kosong =
  same-origin, dipakai saat dev dengan proxy Vite `/api` → `localhost:8000`).
- Gambar diambil lewat `fetch` ber-auth lalu dijadikan blob URL (endpoint
  gambar butuh auth; tidak memakai `<img src>` langsung ke API).
- Chat menyimpan history percakapan di `localStorage` (per browser).
- Build: `npm run build` → `dist/` statis, disajikan nginx (SPA fallback).

### 2. Control plane (`control-plane/`)

FastAPI + SQLAlchemy 2.0. Struktur `app/`:

| Modul | Tanggung jawab |
|---|---|
| `main.py` | App FastAPI, CORS dari env, rate-limit middleware (120 req/menit/IP, 429), startup `create_all` |
| `auth.py` | Login admin (token opaque in-memory, expiry 24 jam), cek `X-Worker-Token` vs env `WORKER_TOKEN` (env kosong → 503) |
| `db.py` | Engine/session; `DATABASE_URL` env, default SQLite `storage/orchestrator.db` |
| `models.py` | Tabel `workers`, `tasks`, `chat_messages`, `images`, `logs` |
| `schemas.py` | Skema Pydantic v2 + validasi ketat |
| `storage.py` | Adapter `LocalStorage` (`storage/images/`) / `S3Storage` (boto3 lazy import) |
| `logging_config.py` | Logging + `log_event()` ke tabel logs (tanpa secret) |
| `routers/` | Endpoint per domain: auth, workers, tasks, chat, images, models, stats, logs |
| `services/queue.py` | Pemilihan task untuk worker |
| `services/registry.py` | Status online/offline + agregasi stats |

**Database.** Default SQLite (file, dev). Production memakai TiDB Cloud
(PostgreSQL-compatible) via `DATABASE_URL` (dialek `postgresql+psycopg2`,
`sslmode=require` otomatis untuk host `*.tidbcloud.com` — lihat
`control-plane/app/db.py`). Migrasi MVP: `create_all` di startup; struktur
model siap untuk Alembic bila diperlukan nanti (belum ada Alembic di MVP —
lihat `control-plane/README.md`).

**Rate limiting.** Middleware in-memory: 120 request/menit per IP, respons
429 bila lewat. Ini proteksi dasar, bukan pengganti WAF/rate-limit di edge.

### 3. GPU worker (`workers/muse-worker/`)

Python connector yang berjalan di runtime Colab, di samping Ollama dan
ComfyUI (keduanya hanya listen di `127.0.0.1`).

Loop kerja (`worker.py`):

```
register → heartbeat tiap 15 dtk → poll next-task tiap 5 dtk
  → eksekusi adapter sesuai task.type → POST result
  → bila image: upload artifact (multipart) → kembali poll
  → bila koneksi putus: reconnect dengan exponential backoff (1,2,4,…,60 dtk)
```

Adapter:

| Adapter | Backend | Model default |
|---|---|---|
| `ollama.py` | Ollama `/api/chat`, `/api/embeddings`, `/api/tags` | `qwen3:8b` (chat), `nomic-embed-text` (embedding) |
| `comfyui.py` | ComfyUI `/prompt`, `/history/{id}`, `/view` | `sdxl-base-1.0` (workflow `workflows/comfyui/sdxl_txt2img.json`) |
| `vision.py` | Ollama chat dengan `images` base64 | `qwen2.5vl:3b` |
| `embedding.py` | via `ollama.py` | `nomic-embed-text` |
| `audio.py` | faster-whisper (import opsional) | `base` / `small` |

Semua konfigurasi worker dari environment (lihat `CONFIGURATION.md`).
Worker mendeteksi GPU lewat `nvidia-smi` bila ada; bila tidak ada, field GPU
bernilai `null` (bukan angka palsu).

## Alur task

```
1. User (frontend) ──POST /api/tasks──► task status=queued
2. Worker poll GET /api/workers/{id}/next-task
   - Control plane memilih task queued TERTUA yang:
     * type-nya ada di capabilities worker, DAN
     * task.worker_id kosong ATAU sama dengan id worker, DAN
     * worker.dispatch_enabled = true
   - Prioritas: priority DESC, lalu created_at ASC.
   - Bila tidak ada: 204 No Content.
   - Saat diambil: task → running, started_at diisi, worker → busy.
3. Worker menjalankan adapter (Ollama/ComfyUI/Whisper).
4. Worker POST /api/workers/{id}/tasks/{task_id}/result
   {status: completed|failed, result, error}
   - Bila task sudah di-cancel admin, result ditolak 409 (tidak diterapkan).
5. Bila task image: worker POST artifact (multipart) SEBELUM result,
   lalu result berisi artifact_url.
6. Frontend polling GET /api/tasks/{id} sampai status terminal.
```

Status task: `queued → running → completed | failed | cancelled`.
Status worker dihitung dari heartbeat: `online` bila heartbeat ≤ 60 detik
lalu; selain itu `offline`. `idle`/`busy` berasal dari `current_task_id`
terakhir yang dilaporkan.

## Alur gambar (end-to-end)

```
Dashboard ──POST /api/images/generate──► task type=image (queued)
Worker (capability "image") mengambil task
  → adapters/comfyui.py: isi placeholder workflow SDXL
    (__PROMPT__, __NEGATIVE_PROMPT__, __WIDTH__, __HEIGHT__,
     __STEPS__, __CFG__, __SEED__)
  → POST {COMFYUI_URL}/prompt → prompt_id
  → poll /history/{prompt_id} sampai selesai (timeout 1200 dtk)
  → GET /view?filename=…&type=output → bytes PNG
  → POST artifact (multipart) ke control plane
  → POST result completed {artifact_url: /api/images/{task_id}}
Dashboard: GET /api/images/{task_id} (Bearer admin) → file PNG
```

Penyimpanan gambar: `LocalStorage` → `storage/images/<uuid>.png` (dev);
`S3Storage` bila `S3_BUCKET` + kredensial AWS di env (Railway volume
bersifat ephemeral, jadi untuk produksi disarankan S3-compatible storage).

## Model

Katalog statis di `GET /api/models` (control plane tidak menginstal model):

| Model | Tipe | Keterangan |
|---|---|---|
| `qwen3:8b` | llm | Chat/reasoning/coding via Ollama |
| `qwen2.5vl:3b` | vision | Image understanding via Ollama |
| `nomic-embed-text` | embedding | Embeddings via Ollama |
| `faster-whisper-base` | audio | Transkripsi |
| `faster-whisper-small` | audio | Transkripsi (lebih akurat, lebih berat) |
| `sdxl-base-1.0` | image | SDXL via ComfyUI |

Field `available` bernilai `true` **hanya** bila ada worker **online** yang
melaporkan model itu di `models` saat register. Model tidak pernah ditampilkan
sebagai terinstal berdasarkan asumsi.

## Keamanan

- Admin: username/password dari env; token opaque server-side (in-memory,
  expiry 24 jam, batal bila server restart). Semua endpoint admin butuh
  `Authorization: Bearer <token>` (termasuk serving file gambar).
- Worker: `X-Worker-Token` vs env `WORKER_TOKEN`; tanpa env tersebut, worker
  endpoint menolak 503. Token tidak pernah dikirim ke frontend dan tidak
  pernah ditulis ke log (worker meredaksi token di log).
- Validasi input ketat (Pydantic). Tidak ada endpoint yang mengeksekusi
  command arbitrary. Tidak ada secret di response/log.
- CORS: daftar origin dari env `CORS_ORIGINS` (comma-separated).
- Ollama dan ComfyUI di worker hanya listen di `127.0.0.1` — tidak diekspos.

## Keterbatasan yang disengaja (MVP)

- Token admin in-memory (bukan JWT / bukan tabel DB): restart server = semua
  sesi logout. Untuk multi-replica, pindahkan token ke DB/Redis.
- Tanpa Alembic; migrasi via `create_all`.
- Tanpa Redis/Celery: antrean adalah tabel `tasks` + polling worker.
- Tanpa streaming chat SSE: frontend polling `GET /api/tasks/{id}`.
- Satu control plane (single instance); worker polling interval default 5 dtk.
- Metrik GPU adalah telemetri terakhir dari heartbeat worker (bukan stream
  real-time per detik).
