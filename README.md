# MUSE AI ORCHESTRATOR

Pusat kendali AI pribadi: satu dashboard web untuk chat dengan model AI,
menghasilkan gambar, mengelola GPU worker, antrean task, dan monitoring —
dengan inference berjalan di GPU worker terpisah (mis. runtime Google Colab),
bukan di server web.

```
Domain Anda ──> Railway Frontend (React SPA)
                     │  API calls (Bearer token)
                     ▼
              Railway Control Plane (FastAPI + PostgreSQL)
                     │  worker polling (outbound HTTPS, token)
                     ▼
              GPU Workers (Muse / Google Colab)
                     │  Ollama (Qwen3 8B) · ComfyUI (SDXL)
                     └─ hasil kembali ke control plane
```

> **Penting — baca dulu:** 20 runtime Colab yang terhubung adalah **20 mesin
> terpisah** (18× Tesla T4, ~270 GB VRAM agregat). VRAM/RAM/CPU/disk **tidak**
> bisa digabung menjadi satu mesin. Setiap worker menjalankan satu model/task
> sesuai kapasitasnya sendiri. Runtime Colab **tidak permanen** — sesi putus
> saat idle/restart, dan worker yang terputus tampil sebagai *offline* di
> dashboard (bukan pura-pura online). Worker tidak menerima koneksi inbound;
> semua komunikasi dimulai dari worker ke control plane (polling outbound).

## Komponen

| Komponen | Teknologi | Lokasi | Deploy |
|---|---|---|---|
| Frontend | React 18 + TypeScript + Vite + Tailwind, dark mode | `frontend/` | Railway (service `frontend`) |
| Control plane | FastAPI + SQLAlchemy 2.0 + SQLite/Postgres | `control-plane/` | Railway (service `control-plane`) |
| GPU worker | Python connector + Ollama + ComfyUI | `workers/muse-worker/` | Runtime Colab (via `scripts/` / `notebooks/`) |

## Fitur

- **AI Chat** — Qwen3 8B via Ollama; pilih model/worker; history; Markdown + code block.
- **Image Generation** — SDXL via ComfyUI; prompt/negatif, ukuran, steps, CFG, seed; preview, history, download.
- **Vision** — Qwen2.5-VL-3B-Instruct via Ollama (adapter siap; lihat `workers/muse-worker/adapters/vision.py`).
- **Embedding** — nomic-embed-text via Ollama (adapter siap; fondasi RAG).
- **Audio** — faster-whisper (adapter siap; import opsional, gagal dengan error jelas bila belum terinstal).
- **Worker registry + heartbeat** — status online/offline dari heartbeat nyata (offline bila > 60 detik tanpa heartbeat).
- **Task queue** — prioritas, klaim oleh worker yang cocok capability-nya, retry manual via buat ulang, timeout di sisi worker, cancel.
- **Monitoring** — GPU/VRAM/CPU/RAM/disk dari telemetri worker (hanya worker online yang dihitung; bila tidak ada worker, tampilkan kosong).
- **API** — REST + OpenAPI di `/docs`; auth admin (Bearer) dan auth worker (`X-Worker-Token`).

## Quickstart (local dev)

Prasyarat: Python 3.12, Node 20+, dan (untuk Docker) Docker. **Tanpa GPU pun
bisa jalan** — control plane dan frontend tidak butuh GPU; worker cukup
terdaftar sebagai offline sampai ada worker nyata.

```bash
# 1. Salin env dan isi (WAJIB ganti password admin & worker token)
cp .env.example .env

# 2a. Dengan Docker
docker compose up --build
# 2b. Tanpa Docker — control plane
cd control-plane && python -m venv .venv && .venv/bin/pip install -r requirements.txt
ORCHESTRATOR_ADMIN_USER=admin ORCHESTRATOR_ADMIN_PASSWORD=change-me \
  WORKER_TOKEN=isi-token-rahasia .venv/bin/python -m uvicorn app.main:app --port 8000
# 2c. Tanpa Docker — frontend (terminal lain)
cd frontend && npm install && npm run dev   # dev di :5173, proxy /api -> :8000
```

Buka http://localhost:5173, login dengan user/password admin dari `.env`.
API docs: http://localhost:8000/docs. Health: `GET /api/health`.

## Struktur project

```
muse-ai-orchestrator/
├── README.md  DEPLOY_RAILWAY.md  WORKER_SETUP.md  ARCHITECTURE.md
├── API.md  CONFIGURATION.md  TROUBLESHOOTING.md
├── .env.example  .gitignore  docker-compose.yml
├── frontend/            # React + TS + Vite + Tailwind (Dockerfile, railway.toml)
├── control-plane/       # FastAPI (app/, tests/, Dockerfile, railway.toml)
├── workers/muse-worker/ # Python worker connector (adapters/, tests/)
├── workflows/comfyui/   # Workflow SDXL txt2img (sdxl_txt2img.json)
├── scripts/             # install_worker.sh, start_worker.sh, health_check.sh
├── notebooks/           # setup_worker_colab.ipynb
└── storage/             # SQLite dev DB + gambar hasil (local storage; gitignored)
```

## Status verifikasi (29 Nov 2026, VM tanpa GPU/Docker)

| Tes | Hasil |
|---|---|
| `npm run build` (frontend) | ✅ lolos |
| `pytest control-plane/tests/` | ✅ 15 passed |
| `pytest workers/muse-worker/tests/` | ✅ 33 passed |
| Smoke test API live (login → register → heartbeat → chat task → next-task → result → image generate → artifact upload → GET image) | ✅ semua lolos, termasuk 401 tanpa token pada `GET /api/images/{id}` |
| `bash -n` scripts, JSON workflow/notebook | ✅ lolos |
| Build image Docker | ❌ **tidak dapat diuji** — tidak ada Docker di VM ini |
| Deploy Railway | ❌ **tidak dilakukan** — butuh akun/proyek Railway user; ikuti `DEPLOY_RAILWAY.md` |
| Inference nyata (Ollama/ComfyUI/GPU) | ❌ **belum diuji** — VM ini tanpa GPU; jalankan worker di Colab via `WORKER_SETUP.md` |

## Keamanan — baca sebelum deploy

- **Ganti** `ORCHESTRATOR_ADMIN_PASSWORD` dan `WORKER_TOKEN` (nilai default
  `change-me` hanya untuk dev lokal). Tanpa `WORKER_TOKEN`, worker endpoint
  menolak dengan 503.
- Jangan pernah commit file `.env` atau token/password asli.
- Dashboard dan API selalu di belakang auth; `GET /api/images/{id}` juga
  butuh Bearer admin (frontend mengambilnya via fetch + blob URL).
- Jangan expose Ollama (`:11434`) atau ComfyUI (`:8188`) ke internet —
  keduanya hanya di-bind ke `127.0.0.1` di worker.
- Token admin bersifat in-memory dan kedaluwarsa 24 jam; restart control
  plane membatalkan semua token (login ulang).

## Dokumentasi

- `ARCHITECTURE.md` — arsitektur, alur task, lifecycle worker.
- `API.md` — referensi endpoint lengkap.
- `CONFIGURATION.md` — semua environment variable.
- `DEPLOY_RAILWAY.md` — deploy 2 service + database TiDB Cloud (Postgres) + domain + HTTPS.
- `WORKER_SETUP.md` — pasang GPU worker di Colab.
- `TROUBLESHOOTING.md` — masalah umum dan cara memperbaikinya.
- `control-plane/README.md`, `workers/muse-worker/README.md`,
  `workflows/comfyui/README.md` — detail per komponen.
