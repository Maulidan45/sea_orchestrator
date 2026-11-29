#!/usr/bin/env bash
# start_worker.sh — start Ollama + ComfyUI + the Muse worker connector.
# Ollama and ComfyUI run in the background (logs in logs/); the worker
# connector runs in the foreground so you can watch it / stop it with Ctrl-C.
#
# Usage (from the project root):
#   bash scripts/start_worker.sh
#
# Requires: scripts/install_worker.sh has been run once, and
# workers/muse-worker/.env has CONTROL_PLANE_URL and WORKER_TOKEN set.
set -euo pipefail

# --- resolve project root (this script lives in <root>/scripts/) ----------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORKER_DIR="${PROJECT_ROOT}/workers/muse-worker"
COMFYUI_DIR="${HOME}/ComfyUI"
LOG_DIR="${PROJECT_ROOT}/logs"
mkdir -p "${LOG_DIR}"

log() { echo "[start] $*"; }
die() { echo "[start] ERROR: $*" >&2; exit 1; }

# Load worker .env (if present) so OLLAMA_URL / COMFYUI_URL are honoured.
if [ -f "${WORKER_DIR}/.env" ]; then
    set -a
    # shellcheck disable=SC1091
    . "${WORKER_DIR}/.env"
    set +a
fi
OLLAMA_URL="${OLLAMA_URL:-http://127.0.0.1:11434}"
COMFYUI_URL="${COMFYUI_URL:-http://127.0.0.1:8188}"
OLLAMA_HOST="${OLLAMA_URL#http://}"
OLLAMA_HOST="${OLLAMA_HOST#https://}"
COMFYUI_HOST="${COMFYUI_URL#http://}"
COMFYUI_HOST="${COMFYUI_HOST#https://}"

wait_for_url() { # $1=url $2=label $3=max_tries
    local url="$1" label="$2" max_tries="${3:-30}" i=0
    until curl -fsS --max-time 5 "${url}" >/dev/null 2>&1; do
        i=$((i + 1))
        if [ "${i}" -ge "${max_tries}" ]; then
            die "${label} did not respond at ${url} after ~$((max_tries * 2))s. Check its log in ${LOG_DIR}/."
        fi
        sleep 2
    done
    log "${label} is up (${url})."
}

# --- 1. Ollama -------------------------------------------------------------
if curl -fsS --max-time 5 "${OLLAMA_URL}/api/tags" >/dev/null 2>&1; then
    log "Ollama already running at ${OLLAMA_URL}."
else
    command -v ollama >/dev/null 2>&1 || die "ollama not found. Run bash scripts/install_worker.sh first."
    log "Starting Ollama (log: ${LOG_DIR}/ollama.log)..."
    nohup ollama serve >"${LOG_DIR}/ollama.log" 2>&1 &
    wait_for_url "${OLLAMA_URL}/api/tags" "Ollama" 30
fi

# --- 2. ComfyUI ------------------------------------------------------------
if curl -fsS --max-time 5 "${COMFYUI_URL}/system_stats" >/dev/null 2>&1; then
    log "ComfyUI already running at ${COMFYUI_URL}."
else
    [ -d "${COMFYUI_DIR}" ] || die "ComfyUI not found at ${COMFYUI_DIR}. Run bash scripts/install_worker.sh first."
    COMFYUI_PORT="${COMFYUI_HOST##*:}"
    log "Starting ComfyUI (log: ${LOG_DIR}/comfyui.log)..."
    nohup python "${COMFYUI_DIR}/main.py" --listen 127.0.0.1 --port "${COMFYUI_PORT}" \
        >"${LOG_DIR}/comfyui.log" 2>&1 &
    wait_for_url "${COMFYUI_URL}/system_stats" "ComfyUI" 60
fi

# --- 3. Worker connector (foreground) --------------------------------------
[ -f "${WORKER_DIR}/.env" ] || die "Missing ${WORKER_DIR}/.env. Copy .env.example to .env and fill in CONTROL_PLANE_URL and WORKER_TOKEN."
if [ -z "${CONTROL_PLANE_URL:-}" ] || [ -z "${WORKER_TOKEN:-}" ]; then
    die "CONTROL_PLANE_URL and WORKER_TOKEN must be set in ${WORKER_DIR}/.env (placeholders are not enough)."
fi

log "Starting worker connector (foreground — Ctrl-C to stop)..."
cd "${WORKER_DIR}"
exec python -m worker
