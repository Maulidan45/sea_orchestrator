# DEPLOY_RAILWAY.md — MUSE AI ORCHESTRATOR

Panduan deploy frontend + control plane ke Railway, lengkap dengan database
TiDB Cloud (Postgres), domain kustom, dan menghubungkan GPU worker.

> **Status:** langkah-langkah di bawah ini ditulis berdasarkan konfigurasi
> yang benar-benar ada di repo ini (`Dockerfile` + `railway.toml` per service).
> Deploy Railway **belum pernah dijalankan** dari environment ini (tidak ada
> akun Railway di sini) — ikuti langkahnya dan laporkan error bila ada.

## 0. Prasyarat

- Akun Railway (https://railway.app) + Railway CLI (opsional):
  `npm i -g @railway/cli` lalu `railway login`.
- Repo ini di-push ke GitHub (atau deploy langsung dari folder lokal via CLI).
- Domain pribadi (opsional, untuk langkah 6).

## 1. Buat proyek Railway

1. Railway dashboard → **New Project** → **Deploy from GitHub repo** (pilih
   repo ini) atau **Empty Project**.
2. Proyek ini memakai **dua service** (satu repo, dua root directory):

| Service | Root Directory | Dockerfile | `railway.toml` |
|---|---|---|---|
| `control-plane` | `control-plane` | `control-plane/Dockerfile` | `control-plane/railway.toml` |
| `frontend` | `frontend` | `frontend/Dockerfile` | `frontend/railway.toml` |

3. Tambah service pertama: **New → GitHub Repo** (repo yang sama) → buka
   **Settings → Root Directory** → isi `control-plane` → **Deploy**.
   Ulangi untuk service kedua dengan Root Directory `frontend`.
4. Masing-masing service memakai builder **Dockerfile** (sudah diatur di
   `railway.toml` masing-masing: `[build] builder = "DOCKERFILE"`).

> **Catatan jujur:** repo ini **tidak** memakai satu `railway.json` berisi
> dua service — format itu bukan konfigurasi Railway yang valid (Railway
> hanya membaca satu konfigurasi per service dari root directory service
> tersebut). Yang valid adalah `railway.toml` di masing-masing folder
> service, seperti yang sudah dibuat. Jangan membuat `railway.json` dengan
> key `"services"` — Railway akan mengabaikannya.

## 2. Tambah database: TiDB Cloud (Postgres)

Database produksi project ini adalah **TiDB Cloud Serverless
(PostgreSQL-compatible)** — bukan plugin Postgres Railway.

1. Di [TiDB Cloud console](https://tidbcloud.com) buka cluster Anda →
   **Connect → PostgreSQL**, lalu salin: host
   (`*.gateway01.*.prod.aws.pg.tidbcloud.com`), port `5432`, username,
   password, dan nama database (default: `postgres`).
2. Di Railway, buka service `control-plane` → **Variables** → tambah:
   `DATABASE_URL=postgresql+psycopg2://<user>:<password>@<host>:5432/<db>?sslmode=require`
   (ganti `<user>`, `<password>`, `<host>`, `<db>` dengan nilai dari TiDB
   Cloud; URL-encode password bila mengandung karakter khusus seperti `@`,
   `/`, atau `#`). **Jangan commit nilai ini ke repo.**
3. Control plane membaca `DATABASE_URL` (dialek `postgresql+psycopg2`).
   Untuk host `*.tidbcloud.com`, `sslmode=require` ditambahkan otomatis oleh
   `control-plane/app/db.py` bila belum ada di URL (TiDB Cloud mewajibkan TLS).
   Bila variabel kosong, control plane memakai SQLite lokal (tidak persisten
   di Railway — jangan andalkan untuk produksi).
4. Tabel dibuat otomatis saat startup (`create_all`). Tidak ada migrasi
   Alembic di MVP.
5. Verifikasi: setelah deploy, `GET https://<control-plane>/api/health`
   harus mengembalikan `{"status":"ok","db":"ok"}`.

> **Alternatif:** bila lebih suka plugin PostgreSQL Railway, buat via
> **New → Database → PostgreSQL** di proyek Railway, lalu reference
> `DATABASE_URL`-nya ke service control plane seperti biasa. Tidak perlu
> mengubah kode — cukup isi `DATABASE_URL`.

## 3. Environment variables

### Service `control-plane` (Variables)

| Variable | Nilai |
|---|---|
| `ORCHESTRATOR_ADMIN_USER` | `admin` (atau username pilihan Anda) |
| `ORCHESTRATOR_ADMIN_PASSWORD` | **password kuat, wajib diganti dari `change-me`** |
| `WORKER_TOKEN` | token rahasia acak, mis. hasil `openssl rand -hex 32` — **nilai ini yang dipakai worker** |
| `DATABASE_URL` | reference ke Postgres (langkah 2) |
| `CORS_ORIGINS` | URL publik frontend, mis. `https://panel.domainanda.com` (tambah domain Railway frontend juga bila perlu, pisahkan koma) |
| `S3_BUCKET` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_REGION` / `S3_ENDPOINT` | opsional — isi bila memakai S3-compatible storage untuk gambar hasil; bila kosong, gambar disimpan di filesystem service (ephemeral) |
| `PORT` | **jangan diisi manual** — Railway mengisi otomatis |

### Service `frontend` (Variables)

| Variable | Nilai | Keterangan |
|---|---|---|
| `VITE_API_URL` | URL publik service control-plane, mis. `https://orchestrator-api.up.railway.app` | **WAJIB diisi SEBELUM deploy pertama** — nilai ini dibakar ke bundle JS saat build dan tidak bisa diubah saat runtime. Bila berubah, redeploy frontend. |
| `PORT` | jangan diisi manual | Railway mengisi otomatis; nginx mendengarkan `$PORT` |

## 4. Domain Railway (bawaan)

1. Service `frontend` → **Settings → Domains** → **Generate Domain** →
   mis. `https://muse-frontend.up.railway.app`.
2. Service `control-plane` → **Settings → Domains** → **Generate Domain** →
   mis. `https://orchestrator-api.up.railway.app`.
3. Salin URL control plane ke `VITE_API_URL` frontend (langkah 3), lalu
   **Redeploy** frontend.
4. Uji: buka URL frontend → login → buka `https://<control-plane>/api/health`
   (harus `{"status":"ok",...}`).

## 5. Custom domain + DNS + HTTPS

1. Frontend service → **Settings → Domains** → **Custom Domain** → masukkan
   domain Anda, mis. `panel.domainanda.com` → Railway memberi target CNAME.
2. Di DNS domain Anda, buat record:
   - `CNAME panel → <target dari Railway>` (nama target persis seperti yang
     ditampilkan Railway, mis. `xxx.up.railway.app`).
   - Bila memakai apex (`domainanda.com`), ikuti instruksi Railway (biasanya
     record `CNAME`/`ALIAS` sesuai provider DNS; Railway menampilkan nilainya).
3. Tunggu propagasi DNS (biasanya menit–jam), lalu Railway menerbitkan
   sertifikat HTTPS otomatis (Let's Encrypt). Cek gembok di browser.
4. Ulangi untuk control plane bila ingin domain sendiri, mis.
   `api.domainanda.com` → lalu perbarui `VITE_API_URL` frontend ke domain
   itu dan redeploy frontend.
5. Perbarui `CORS_ORIGINS` di control plane ke domain frontend final
   (mis. `https://panel.domainanda.com`) — bila CORS salah, browser memblokir
   panggilan API (lihat `TROUBLESHOOTING.md`).

## 6. Menghubungkan GPU worker

Worker tidak di-deploy di Railway. Ikuti `WORKER_SETUP.md` (notebook Colab
atau `scripts/install_worker.sh`), dengan env:

```bash
CONTROL_PLANE_URL=https://orchestrator-api.up.railway.app   # URL publik control plane
WORKER_TOKEN=<sama dengan WORKER_TOKEN di Railway>
WORKER_ID=colab-t4-01
```

Worker melakukan koneksi **outbound** ke control plane (polling + heartbeat).
Tidak ada port inbound yang perlu dibuka di Railway untuk worker. Setelah
worker jalan, dashboard menampilkan worker `online` dan modelnya `available`.

## 7. Checklist verifikasi deploy

- [ ] `GET https://<control-plane>/api/health` → `{"status":"ok","db":"ok"}`
- [ ] `GET https://<control-plane>/docs` → Swagger UI terbuka
- [ ] Buka frontend → login admin berhasil → Overview menampilkan
      "No workers registered" (bukan error koneksi)
- [ ] Jalankan satu worker Colab → Overview menampilkan worker online
- [ ] Chat Qwen3 8B: kirim prompt → task completed → jawaban tampil
- [ ] Image generation SDXL: prompt → gambar tampil + bisa di-download
- [ ] `GET /api/stats` menampilkan GPU count ≥ 1 saat worker online

## 8. Operasional

- **Redeploy:** push ke branch yang terhubung → Railway auto-deploy (bila
  diaktifkan); atau **Deployments → Redeploy** di dashboard.
- **Log:** tiap service → tab **Deployments → View Logs**.
- **Restart:** service **Settings → Restart**.
- **Biaya:** control plane + frontend memakai resource Railway sesuai paket
  Anda; database TiDB Cloud Serverless ditagih terpisah sesuai pemakaian;
  GPU **tidak** berjalan di Railway (tetap di Colab).
- **Backup DB:** TiDB Cloud — aktifkan backup/retensi di console TiDB Cloud
  sesuai paket; SQLite lokal tidak dipakai di produksi.
