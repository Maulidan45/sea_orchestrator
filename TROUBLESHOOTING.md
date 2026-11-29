# TROUBLESHOOTING.md — MUSE AI ORCHESTRATOR

## Dashboard / frontend

### "Not connected" di Overview / semua request gagal
- Cek `VITE_API_URL` di build frontend: nilai itu dibakar saat build. Bila
  URL control plane berubah, **redeploy frontend** dengan nilai baru.
- Buka langsung `https://<control-plane>/api/health` di browser — harus
  `{"status":"ok","db":"ok"}`. Bila tidak bisa dibuka, masalahnya di service
  control plane (lihat log Railway), bukan di frontend.
- Bila health OK tapi frontend gagal: cek `CORS_ORIGINS` di control plane —
  harus berisi origin frontend persis (mis. `https://panel.domainanda.com`,
  tanpa trailing slash). Lihat error CORS di DevTools → Console.

### Login gagal (401) padahal password benar
- Pastikan `ORCHESTRATOR_ADMIN_USER` / `ORCHESTRATOR_ADMIN_PASSWORD` di
  Railway sama dengan yang Anda ketik. Nilai default repo adalah
  `admin` / `change-me` — bila Anda mengubahnya di Railway, pakai nilai baru.
- Token kedaluwarsa 24 jam / batal bila server restart → login ulang.

### Gambar tidak tampil / error saat preview
- Endpoint `GET /api/images/{id}` butuh Bearer admin; frontend mengambilnya
  via fetch + blob URL. Bila Anda membuka URL gambar langsung di tab baru
  tanpa token, responsnya 401 — itu benar, bukan bug.
- Bila gambar 404: task belum selesai atau artifact gagal di-upload worker
  (cek log task + log worker).

## Control plane

### Service crash-loop / `db: "error"` di /api/health
- Cek `DATABASE_URL`: bila memakai Postgres Railway, pastikan variabel
  ter-reference dengan benar (lihat `DEPLOY_RAILWAY.md` langkah 2). Bila
  `DATABASE_URL` salah format, aplikasi gagal start.
- Bila memakai SQLite di Railway: file DB ada di filesystem ephemeral dan
  hilang saat redeploy — ini perilaku yang diketahui; pakai Postgres.

### Semua endpoint worker 503
- `WORKER_TOKEN` belum di-set di env control plane. Isi lalu restart service.

### Rate limit 429
- Batas 120 req/menit per IP (middleware in-memory). Polling dashboard yang
  agresif + banyak tab bisa memicunya. Tutup tab ganda / kurangi interval
  refresh. Batas ini didokumentasikan di `ARCHITECTURE.md`.

### Log tidak muncul di halaman Logs
- Hanya event penting yang ditulis ke tabel logs (registrasi, task
  dibuat/selesai/gagal, login gagal). Log HTTP mentah ada di log stdout
  service (Railway → Deployments → View Logs).

## Worker (Colab)

### Worker tampil offline di dashboard
- Worker hanya online bila heartbeat ≤ 60 detik lalu. Cek di runtime:
  `bash scripts/health_check.sh` dan log worker.
- Penyebab umum: runtime Colab terputus (idle/restart) → jalankan ulang
  `bash scripts/start_worker.sh`; `CONTROL_PLANE_URL` salah → perbaiki
  `.env`; `WORKER_TOKEN` tidak cocok → samakan dengan control plane.

### `register` gagal / 401 dari worker
- `WORKER_TOKEN` di `.env` worker tidak sama dengan env control plane.
- `CONTROL_PLANE_URL` salah (cek trailing slash — hapus `/` di akhir) atau
  control plane sedang down (cek `/api/health`).

### Ollama tidak merespons (`/api/tags` gagal)
- Pastikan `ollama serve` jalan: `curl http://127.0.0.1:11434/api/tags`.
  `start_worker.sh` menjalankannya di background; bila mati, jalankan ulang.
- Model belum ter-pull: `ollama list` lalu `ollama pull qwen3:8b`.

### ComfyUI error / SDXL gagal generate
- Pastikan file `~/ComfyUI/models/checkpoints/sd_xl_base_1.0.safetensors`
  ada dan lengkap (±6,9 GB). Unduhan terputus → jalankan ulang
  `install_worker.sh` (download memakai resume).
- VRAM T4 15 GB: SDXL base 1.0 muat, tapi jangan menjalankan Ollama model
  besar bersamaan di runtime yang sama saat generate gambar — satu task
  berat per worker adalah perilaku yang diharapkan.
- Cek log ComfyUI: `logs/comfyui.log` (dibuat `start_worker.sh`).

### Task chat/image macet di `running`
- Worker mungkin mati di tengah eksekusi (runtime putus). Task tidak otomatis
  di-retry oleh control plane di MVP — cancel dari Task Manager lalu buat
  task baru. Worker yang restart akan mengambil task `queued` berikutnya.
- Cek `result`/`error` task di detail task (bila worker sempat mengirim
  result gagal, error-nya tampil di sana).

### faster-whisper task gagal: "faster-whisper not installed"
- Instal di runtime worker: `pip install faster-whisper` (sudah ada di
  `workers/muse-worker/requirements.txt`; pastikan `install_worker.sh`
  selesai tanpa error). Model `base`/`small` diunduh otomatis saat pertama
  dipakai (butuh internet).

### GPU tidak terdeteksi (`nvidia-smi` tidak ada)
- Di Colab: **Runtime → Change runtime type → GPU (T4)** lalu restart
  runtime. Tanpa GPU, worker tetap bisa register (field GPU `null`) tapi
  model GPU tidak akan jalan dengan baik.

## Railway

### Build frontend gagal
- Pastikan Root Directory service = `frontend` dan `VITE_API_URL` diisi di
  Variables **sebelum** deploy (build arg).
- `npm ci` butuh `package-lock.json` — file itu ada di repo; jangan hapus.

### Build control-plane gagal
- Pastikan Root Directory service = `control-plane`. `pip install`
  membutuhkan `requirements.txt` (ada di repo).

### Domain kustom tidak aktif / HTTPS belum terbit
- Cek record DNS (CNAME ke target Railway persis seperti di dashboard).
  Propagasi bisa makan waktu; sertifikat terbit setelah DNS terverifikasi.
  Buka domain dengan `https://` — HTTP biasa di-redirect Railway.

### Service tidak bisa diakses padahal deploy sukses
- Railway memakai `PORT` dari env secara otomatis — jangan hardcode port di
  Variables. Frontend nginx mendengarkan `$PORT`; control plane uvicorn
  memakai `$PORT`.
