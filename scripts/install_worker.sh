#!/usr/bin/env bash
# install_worker.sh — install the Muse GPU worker stack on Ubuntu / Colab.
# Installs Ollama (+ models), ComfyUI (+ SDXL base + VAE), and the Python
# worker connector. Safe to re-run: existing installs are skipped.
#
# Usage (from the project root):
#   bash scripts/install_worker.sh
#
# NOTE: this script NEVER writes a real token/URL. It copies
# workers/muse-worker/.env.example to workers/muse-worker/.env ONLY if
# .env does not exist yet, and leaves placeholders for you to fill in.
set -euo pipefail

# --- resolve project root (this script lives in <root>/scripts/) ----------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORKER_DIR="${PROJECT_ROOT}/workers/muse-worker"
COMFYUI_DIR="${HOME}/ComfyUI"
HF_SDXL_URL="https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors"
HF_VAE_URL="https://huggingface.co/stabilityai/sdxl-vae/resolve/main/sdxl_vae.safetensors"

log()  { echo "[install] $*"; }
warn() { echo "[install] WARNING: $*" >&2; }
ok()   { echo "[install] OK: $*"; }

# --- 0. zstd (dibutuhkan installer Ollama untuk ekstraksi) -----------------
# Tanpa zstd, installer Ollama gagal seketika ("requires zstd for extraction").
# Terverifikasi 29 Nov 2026 di Colab: install pertama gagal 0,6 detik karena
# ini; setelah apt-get install zstd, install kedua berhasil.
if ! command -v zstd >/dev/null 2>&1; then
    if command -v apt-get >/dev/null 2>&1; then
        log "Installing zstd (required by the Ollama installer)..."
        apt-get update -qq && apt-get install -y -qq zstd \
            || warn "Could not install zstd; Ollama install may fail."
    else
        warn "zstd not found and no apt-get available; Ollama install may fail."
    fi
fi

# --- 1. GPU check (warning only — CPU-limited mode still installs) --------
if command -v nvidia-smi >/dev/null 2>&1; then
    log "GPU detected:"
    nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
else
    warn "No GPU detected (nvidia-smi not found). Continuing in CPU-limited mode:"
    warn "  - Ollama will run on CPU (slow) and ComfyUI SDXL will be very slow."
    warn "  - On Google Colab, enable a GPU runtime first: Runtime > Change runtime type > T4 GPU."
fi

# --- 2. Ollama -------------------------------------------------------------
if command -v ollama >/dev/null 2>&1; then
    ok "Ollama already installed ($(ollama --version 2>/dev/null || echo unknown))."
else
    log "Installing Ollama..."
    curl -fsSL https://ollama.com/install.sh | sh
    ok "Ollama installed."
fi

# Make sure the Ollama server is running before pulling models.
if ! curl -fsS --max-time 5 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    log "Starting Ollama server in the background..."
    mkdir -p "${PROJECT_ROOT}/logs"
    nohup ollama serve >"${PROJECT_ROOT}/logs/ollama.log" 2>&1 &
    for _ in $(seq 1 30); do
        sleep 2
        if curl -fsS --max-time 5 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
            break
        fi
    done
fi

log "Pulling Ollama models (this downloads several GB on first run)..."
ollama pull qwen3:8b
ollama pull nomic-embed-text
# Vision model is optional — a failure here must not abort the install.
ollama pull qwen2.5vl:3b || echo "[install] SKIP: qwen2.5vl:3b pull failed (vision tasks will be unavailable)."

# --- 3. ComfyUI ------------------------------------------------------------
if [ -d "${COMFYUI_DIR}" ]; then
    ok "ComfyUI already present at ${COMFYUI_DIR}."
else
    log "Cloning ComfyUI to ${COMFYUI_DIR}..."
    git clone https://github.com/comfyanonymous/ComfyUI.git "${COMFYUI_DIR}"
fi
log "Installing ComfyUI Python requirements..."
pip install -r "${COMFYUI_DIR}/requirements.txt"

# --- 4. SDXL models (resume-able downloads) -------------------------------
mkdir -p "${COMFYUI_DIR}/models/checkpoints" "${COMFYUI_DIR}/models/vae"
SDXL_CKPT="${COMFYUI_DIR}/models/checkpoints/sd_xl_base_1.0.safetensors"
if [ -s "${SDXL_CKPT}" ]; then
    ok "SDXL base checkpoint already present."
else
    log "Downloading SDXL base 1.0 (~6.9 GB, resumable)..."
    wget -c -O "${SDXL_CKPT}" "${HF_SDXL_URL}" \
        || curl -L -C - -o "${SDXL_CKPT}" "${HF_SDXL_URL}"
    ok "SDXL base downloaded."
fi
SDXL_VAE="${COMFYUI_DIR}/models/vae/sdxl_vae.safetensors"
if [ -s "${SDXL_VAE}" ]; then
    ok "SDXL VAE already present."
else
    log "Downloading SDXL VAE (~335 MB, resumable)..."
    wget -c -O "${SDXL_VAE}" "${HF_VAE_URL}" \
        || curl -L -C - -o "${SDXL_VAE}" "${HF_VAE_URL}" \
        || echo "[install] SKIP: VAE download failed (SDXL base has a built-in VAE)."
fi

# --- 5. Worker connector ---------------------------------------------------
log "Installing worker Python requirements..."
pip install -r "${WORKER_DIR}/requirements.txt"

# --- 6. .env (only if missing — never overwrite, never hardcode secrets) --
WORKER_ENV="${WORKER_DIR}/.env"
if [ -f "${WORKER_ENV}" ]; then
    ok ".env already exists at ${WORKER_ENV}; leaving it untouched."
else
    cp "${WORKER_DIR}/.env.example" "${WORKER_ENV}"
    log "Created ${WORKER_ENV} from .env.example."
    log ">>> EDIT IT NOW and fill in CONTROL_PLANE_URL and WORKER_TOKEN. <<<"
fi

# --- 7. Verification -------------------------------------------------------
log "Verifying Ollama..."
if curl -fsS --max-time 10 http://127.0.0.1:11434/api/tags | head -c 500; echo; then
    ok "Ollama /api/tags responds."
else
    warn "Ollama /api/tags did not respond. Start it with: ollama serve"
fi

log "Verifying ComfyUI..."
if curl -fsS --max-time 10 http://127.0.0.1:8188/system_stats >/dev/null 2>&1; then
    ok "ComfyUI /system_stats responds."
else
    log "ComfyUI is not running yet (expected on first install). Start it with:"
    log "  cd ~/ComfyUI && python main.py --listen 127.0.0.1 --port 8188"
    log "Or simply run: bash scripts/start_worker.sh"
fi

echo "[install] Done. Next: edit ${WORKER_ENV}, then run bash scripts/start_worker.sh"
