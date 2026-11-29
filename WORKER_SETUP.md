# WORKER_SETUP.md — GPU Worker (Muse / Google Colab)

Panduan memasang GPU worker di runtime Colab agar terhubung ke control plane
di Railway. Worker menjalankan Ollama (Qwen3 8B, dst.) dan ComfyUI (SDXL)
**di runtime Colab**, lalu polling ke control plane lewat koneksi outbound.

> **Yang TIDAK dilakukan di sini:** instalasi tidak dijalankan di VM Muse
> (VM ini tanpa GPU). Semua langkah di bawah dijalankan **user di Colab**
> (atau runtime sejenis) — via notebook atau script.

## 0. Yang Anda butuhkan

- Control plane sudah deploy dan bisa diakses publik, mis.
  `https://orchestrator-api.up.railway.app` (lihat `DEPLOY_RAILWAY.md`).
- Nilai `WORKER_TOKEN` yang sama dengan env control plane.
- Akun Google + runtime Colab dengan GPU (T4) — pilih **Runtime → Change
  runtime type → T4 GPU** di Colab sebelum mulai.
- Repo/ZIP project ini (untuk `scripts/` dan `workers/muse-worker/`).

## 1. Cara cepat — notebook Colab

1. Buka `notebooks/setup_worker_colab.ipynb` di Colab (upload file `.ipynb`).
2. Jalankan cell satu per satu:
   - Cell 1: penjelasan + peringatan.
   - Cell 2: clone repo **atau** extract ZIP project.
   - Cell 3: isi `CONTROL_PLANE_URL` dan `WORKER_TOKEN` lewat `input()` /
     `getpass` — **jangan pernah menulis token langsung di cell notebook**
     (notebook yang tersimpan bisa berisi nilainya).
   - Cell 4: `!nvidia-smi` — pastikan GPU Tesla T4 terdeteksi.
   - Cell 5: jalankan `scripts/install_worker.sh`.
   - Cell 6: verifikasi (`scripts/health_check.sh`).
   - Cell 7: test inference singkat Qwen3 8B via Ollama.
   - Cell 8: start worker di background.
3. Buka dashboard → Workers: worker Anda harus tampil **online**.

## 2. Cara manual — script

Di terminal runtime (Colab cell `!bash` atau SSH):

```bash
# a. Dapatkan project (pilih salah satu)
git clone <url-repo-anda> muse-ai-orchestrator
# atau: upload + extract muse-ai-orchestrator.zip
cd muse-ai-orchestrator

# b. Konfigurasi worker (JANGAN hardcode token di script)
cp workers/muse-worker/.env.example workers/muse-worker/.env
nano workers/muse-worker/.env   # isi CONTROL_PLANE_URL, WORKER_TOKEN, WORKER_ID, WORKER_NAME
# c. Instalasi (GPU, Ollama, model, ComfyUI, SDXL)
bash scripts/install_worker.sh
# d. Verifikasi
bash scripts/health_check.sh
# e. Jalankan worker (foreground; Ollama + ComfyUI ikut distart)
bash scripts/start_worker.sh
```

`install_worker.sh` melakukan: cek `nvidia-smi` → install Ollama → pull
`qwen3:8b`, `nomic-embed-text`, `qwen2.5vl:3b` (opsional, gagal = SKIP) →
clone ComfyUI → download SDXL base 1.0 (+ VAE) → install dependensi worker →
tulis `.env` dari template **hanya bila belum ada** → verifikasi endpoint
Ollama/ComfyUI.

## 3. Yang diinstal di runtime

| Komponen | Detail |
|---|---|
| Ollama | `https://ollama.com/install.sh`; serve di `127.0.0.1:11434` |
| Model Ollama | `qwen3:8b` (~5,2 GB), `nomic-embed-text` (~274 MB), `qwen2.5vl:3b` (~2 GB, opsional) |
| ComfyUI | clone `github.com/Comfy-Org/ComfyUI` ke `~/ComfyUI`; listen `127.0.0.1:8188` |
| Model SDXL | `sd_xl_base_1.0.safetensors` (~6,9 GB) → `~/ComfyUI/models/checkpoints/`; `sdxl_vae.safetensors` → `models/vae/` |
| Worker | `workers/muse-worker/` (`python -m worker`), config 100% dari env |
| faster-whisper | di `requirements.txt` worker (model `base`/`small` diunduh saat pertama dipakai) |

Total unduhan awal ±15 GB — pastikan disk runtime cukup (~113 GB di T4 Colab)
dan koneksi stabil.

## 4. Cara kerja worker (ringkas)

```
register (POST /api/workers/register, capabilities + models + info GPU)
  → heartbeat tiap 15 dtk (POST /api/workers/{id}/heartbeat)
  → poll GET /api/workers/{id}/next-task tiap 5 dtk
  → eksekusi: chat → Ollama /api/chat; image → ComfyUI /prompt;
    vision → Ollama qwen2.5vl:3b; embedding → Ollama /api/embeddings;
    transcribe → faster-whisper
  → POST result (+ upload artifact bila image)
  → putus? reconnect dengan exponential backoff (1,2,4,…,60 dtk)
```

Detail penuh: `ARCHITECTURE.md` dan `workers/muse-worker/README.md`.

## 5. Verifikasi

```bash
bash scripts/health_check.sh
# Harus OK: control plane /api/health, Ollama /api/tags, ComfyUI /system_stats, nvidia-smi
curl -s http://127.0.0.1:11434/api/tags | head -c 300
curl -s http://127.0.0.1:8188/system_stats | head -c 300
```

Di dashboard: Workers → worker `online`, GPU `Tesla T4`, model `available`.
Kirim satu chat dan satu generate gambar dari dashboard sebagai uji akhir.

## 6. Bila runtime restart / terputus

- Runtime Colab **tidak permanen**: sesi putus saat idle/restart. Dashboard
  akan menampilkan worker **offline** (benar — bukan bug).
- Untuk kembali online: jalankan lagi runtime Colab, lalu
  `bash scripts/start_worker.sh` (atau jalankan ulang cell start di notebook).
  Worker memakai `WORKER_ID` yang sama sehingga registrasi di control plane
  di-*upsert*, bukan duplikat.
- Ollama/ComfyUI perlu jalan sebelum worker (start_worker.sh mengurusnya).
  Bila model sudah terunduh, tidak perlu pull ulang.

## 7. Keamanan worker

- Ollama dan ComfyUI hanya listen di `127.0.0.1` — **jangan** mengubahnya ke
  `0.0.0.0` tanpa proteksi.
- `WORKER_TOKEN` hanya ada di `.env` worker dan env control plane — jangan
  commit, jangan kirim lewat chat, jangan tulis di notebook yang dibagikan.
- Worker tidak membuka port inbound apa pun; semua koneksi outbound ke
  control plane via HTTPS.
