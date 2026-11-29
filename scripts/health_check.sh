#!/usr/bin/env bash
# health_check.sh — check control plane, Ollama, ComfyUI, and GPU.
# Prints OK/FAIL per check. Exit code != 0 if any check FAILs.
# Exception: a missing GPU is only a WARNING (CPU-limited mode is valid).
#
# Usage:
#   bash scripts/health_check.sh
#   # or with explicit URLs:
#   CONTROL_PLANE_URL=http://localhost:8000 OLLAMA_URL=http://127.0.0.1:11434 \
#     COMFYUI_URL=http://127.0.0.1:8188 bash scripts/health_check.sh
#
# Loads workers/muse-worker/.env (if present) for the URLs.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORKER_DIR="${PROJECT_ROOT}/workers/muse-worker"

if [ -f "${WORKER_DIR}/.env" ]; then
    set -a
    # shellcheck disable=SC1091
    . "${WORKER_DIR}/.env"
    set +a
fi
CONTROL_PLANE_URL="${CONTROL_PLANE_URL:-http://localhost:8000}"
OLLAMA_URL="${OLLAMA_URL:-http://127.0.0.1:11434}"
COMFYUI_URL="${COMFYUI_URL:-http://127.0.0.1:8188}"

FAILURES=0

check_http() { # $1=label $2=url
    local label="$1" url="$2"
    if curl -fsS --max-time 10 "${url}" >/dev/null 2>&1; then
        echo "OK   ${label} (${url})"
    else
        echo "FAIL ${label} (${url})"
        FAILURES=$((FAILURES + 1))
    fi
}

echo "--- Muse worker health check ---"
check_http "control-plane /api/health" "${CONTROL_PLANE_URL}/api/health"
check_http "ollama /api/tags"         "${OLLAMA_URL}/api/tags"
check_http "comfyui /system_stats"    "${COMFYUI_URL}/system_stats"

if command -v nvidia-smi >/dev/null 2>&1; then
    if nvidia-smi --query-gpu=name --format=csv,noheader >/dev/null 2>&1; then
        GPU_NAME="$(nvidia-smi --query-gpu=name --format=csv,noheader | head -n 1)"
        echo "OK   gpu (nvidia-smi: ${GPU_NAME})"
    else
        echo "FAIL gpu (nvidia-smi present but query failed)"
        FAILURES=$((FAILURES + 1))
    fi
else
    echo "WARN gpu (nvidia-smi not found — CPU-limited mode, not a failure)"
fi

echo "--------------------------------"
if [ "${FAILURES}" -gt 0 ]; then
    echo "RESULT: ${FAILURES} check(s) FAILED"
    exit 1
fi
echo "RESULT: all checks OK"
exit 0
