# MUSE AI Orchestrator — Control Plane

Backend FastAPI (Python 3.12), pusat koordinasi tanpa GPU. Worker (mesin GPU)
mendaftar, mengambil task dari antrean, dan melaporkan hasil lewat API ini.

## Menjalankan (lokal)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export ORCHESTRATOR_ADMIN_USER=admin
export ORCHESTRATOR_ADMIN_PASSWORD=change-me   # WAJIB ganti di produksi
export WORKER_TOKEN=<token-rahasia-worker>
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

OpenAPI: http://localhost:8000/docs — Health: GET /api/health (tanpa auth).

## Environment variables

| Variabel | Default | Keterangan |
|---|---|---|
| `DATABASE_URL` | `sqlite:///<control-plane>/storage/orchestrator.db` | Production: TiDB Cloud (Postgres) — `postgresql+psycopg2://<user>:<password>@<host>:5432/<db>?sslmode=require` (`sslmode=require` otomatis untuk host `*.tidbcloud.com`) |
| `ORCHESTRATOR_ADMIN_USER` | `admin` | Username admin |
| `ORCHESTRATOR_ADMIN_PASSWORD` | `change-me` | Password admin |
| `WORKER_TOKEN` | *(kosong)* | **Wajib di-set**; bila kosong semua endpoint worker menolak 503 |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:3000` | Daftar origin dipisah koma |
| `PORT` | `8000` | Port server (Railway meng-inject) |
| `S3_BUCKET` | *(kosong)* | Bila di-set bersama kredensial AWS, artifact disimpan ke S3 |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `S3_REGION` | — | Kredensial S3 (jangan commit) |

## Auth

- **Admin**: `POST /api/auth/login` → token opaque (`secrets.token_urlsafe(32)`),
  disimpan server-side in-memory dengan expiry 24 jam. **Restart server
  membatalkan semua token admin** — login ulang setelah restart/deploy.
  Kirim sebagai header `Authorization: Bearer <token>`.
- **Worker**: header `X-Worker-Token: <WORKER_TOKEN>` di semua endpoint
  `/api/workers/*` yang ditandai worker.

## Database / migrasi

MVP memakai `Base.metadata.create_all()` saat startup (lihat `app/main.py`).
Tidak ada Alembic di MVP; struktur model di `app/models.py` sudah siap
dimigrasikan ke Alembic bila skema berubah (tambah revisi, jangan edit
`create_all` secara ad-hoc di produksi).

## Catatan perilaku penting

- **Task yang di-cancel saat running**: worker yang mengirim result untuk
  task berstatus `cancelled` akan menerima `409 Conflict` — hasil tidak
  diterapkan. Worker harus berhenti mengerjakan task tersebut.
- **Rate limiting**: middleware in-memory, max 120 request/menit per IP
  (429 bila lewat). Batas ini per-proses; restart server mereset hitungan.
  Untuk multi-replica gunakan rate limiter terpusat (mis. Redis).
- **Token admin tidak pernah di-log**; log aplikasi tidak pernah mencatat
  secret/token/password (lihat `app/logging_config.py`).
- **Tidak ada endpoint yang mengeksekusi command arbitrary.**
