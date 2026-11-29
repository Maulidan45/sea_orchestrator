# CONFIGURATION.md — MUSE AI ORCHESTRATOR

Semua konfigurasi lewat environment variable. **Jangan pernah commit file
`.env` berisi nilai asli.** Salin `.env.example` → `.env` lalu isi.

## Control plane

| Variable | Default | Keterangan |
|---|---|---|
| `ORCHESTRATOR_ADMIN_USER` | `admin` | Username login dashboard |
| `ORCHESTRATOR_ADMIN_PASSWORD` | `change-me` | **WAJIB diganti di production** |
| `WORKER_TOKEN` | *(kosong)* | Token rahasia worker (`X-Worker-Token`). Bila kosong, semua endpoint worker menolak **503**. Buat dengan mis. `openssl rand -hex 32` |
| `DATABASE_URL` | *(kosong → SQLite)* | Production: **TiDB Cloud (Postgres)** — `postgresql+psycopg2://<user>:<password>@<host>:5432/<db>?sslmode=require` (lihat "Database: TiDB Cloud" di bawah). `db.py` otomatis menambah `sslmode=require` untuk host `*.tidbcloud.com` bila belum ada di URL |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:3000` | Daftar origin frontend, dipisah koma. Production: isi domain frontend Anda (mis. `https://panel.domainanda.com`) |
| `PORT` | `8000` | Port listen (Railway mengisi otomatis) |
| `S3_BUCKET` | *(kosong → local storage)* | Nama bucket S3-compatible untuk menyimpan gambar hasil |
| `S3_ACCESS_KEY` | *(kosong)* | Access key S3 |
| `S3_SECRET_KEY` | *(kosong)* | Secret key S3 (jangan commit) |
| `S3_REGION` | *(kosong)* | Region S3 (mis. `auto` untuk R2, `us-east-1` untuk AWS) |
| `S3_ENDPOINT` | *(kosong)* | Endpoint kustom S3-compatible (mis. `https://<id>.r2.cloudflarestorage.com`); kosong = AWS S3 default |

Catatan storage: bila `S3_BUCKET` kosong, gambar disimpan lokal di
`storage/images/` (di Railway, filesystem bersifat ephemeral — gambar bisa
hilang saat redeploy/restart; untuk produksi gunakan S3-compatible storage).

## Database: TiDB Cloud (Postgres)

Database produksi yang dipakai project ini adalah **TiDB Cloud Serverless
(PostgreSQL-compatible)**, bukan plugin Postgres Railway.

- Ambil detail koneksi dari TiDB Cloud console → cluster Anda → **Connect →
  PostgreSQL**: host (`*.gateway01.*.prod.aws.pg.tidbcloud.com`), port `5432`,
  username, password, dan nama database (default: `postgres`).
- Set `DATABASE_URL` di Railway (service `control-plane` → Variables):
  `postgresql+psycopg2://<user>:<password>@<host>:5432/<db>?sslmode=require`
  (URL-encode password bila mengandung karakter khusus seperti `@`, `/`, `#`).
- TiDB Cloud mewajibkan TLS: `db.py` otomatis menambahkan `sslmode=require`
  untuk host `*.tidbcloud.com`.
- Tabel dibuat otomatis saat startup (`create_all`). Tidak ada migrasi
  Alembic di MVP.
- Verifikasi: `GET /api/health` harus mengembalikan `"db":"ok"`. Bila
  `"db":"error"`, cek `DATABASE_URL` dan log control plane.
- Alternatif: plugin PostgreSQL Railway (lihat `DEPLOY_RAILWAY.md` bagian 2)
  tetap bisa dipakai — cukup isi `DATABASE_URL` dengan URL Postgres Railway.

## Frontend

| Variable | Default | Keterangan |
|---|---|---|
| `VITE_API_URL` | *(kosong → same-origin)* | URL control plane. Dev: kosong (proxy Vite `/api` → `localhost:8000`). Production Railway: URL publik service control-plane (mis. `https://orchestrator-api.up.railway.app`). **Dibangun ke dalam bundle saat build** — mengubahnya butuh rebuild/redeploy |

## GPU worker (`workers/muse-worker/`)

| Variable | Default | Keterangan |
|---|---|---|
| `CONTROL_PLANE_URL` | *(wajib)* | URL control plane, mis. `https://orchestrator-api.up.railway.app` (tanpa trailing slash) |
| `WORKER_TOKEN` | *(wajib)* | Harus sama dengan `WORKER_TOKEN` di control plane |
| `WORKER_ID` | hostname + uuid pendek | ID unik worker (dipakai untuk upsert registrasi; isi tetap agar restart tidak membuat duplikat) |
| `WORKER_NAME` | = `WORKER_ID` | Nama tampil di dashboard |
| `WORKER_TYPE` | `gpu-colab` | Tipe worker tampil di dashboard |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | URL Ollama lokal di runtime worker |
| `COMFYUI_URL` | `http://127.0.0.1:8188` | URL ComfyUI lokal di runtime worker |
| `WORKER_POLL_INTERVAL` | `5` | Detik antar poll `next-task` |
| `WORKER_HEARTBEAT_INTERVAL` | `15` | Detik antar heartbeat |

Worker menolak start (exit 2 + pesan jelas) bila `CONTROL_PLANE_URL` atau
`WORKER_TOKEN` kosong.

## Model & runtime worker

- Ollama: `qwen3:8b`, `nomic-embed-text`, `qwen2.5vl:3b` (opsional) — di-pull
  oleh `scripts/install_worker.sh`.
- ComfyUI: model `sd_xl_base_1.0.safetensors` di `models/checkpoints/`,
  VAE `sdxl_vae.safetensors` di `models/vae/` (opsional tapi disarankan).
- faster-whisper: model `base`/`small` diunduh otomatis saat pertama dipakai.

## Contoh `.env` (dev lokal)

```bash
ORCHESTRATOR_ADMIN_USER=admin
ORCHESTRATOR_ADMIN_PASSWORD=ganti-dengan-password-kuat
WORKER_TOKEN=isi-token-rahasia-acak
DATABASE_URL=
CORS_ORIGINS=http://localhost:5173
PORT=8000
VITE_API_URL=http://localhost:8000
```

## Contoh env worker (Colab)

```bash
CONTROL_PLANE_URL=https://orchestrator-api.up.railway.app
WORKER_TOKEN=isi-token-rahasia-acak-yang-sama
WORKER_ID=colab-t4-01
WORKER_NAME=Colab T4 01
WORKER_TYPE=gpu-colab
OLLAMA_URL=http://127.0.0.1:11434
COMFYUI_URL=http://127.0.0.1:8188
WORKER_POLL_INTERVAL=5
WORKER_HEARTBEAT_INTERVAL=15
```
