# Muse worker connector

Python worker that connects a GPU machine (typically a Google Colab
runtime) to the Muse control plane. It registers itself, sends
heartbeats, polls for tasks, and executes them through local backends:

| Task type   | Backend                    |
| ----------- | -------------------------- |
| `chat`      | Ollama (`qwen3:8b` default)|
| `embedding` | Ollama (`nomic-embed-text`)|
| `vision`    | Ollama (`qwen2.5vl:3b`)    |
| `image`     | ComfyUI (SDXL txt2img)     |
| `transcribe`| faster-whisper (optional)  |

## Run

```bash
cp .env.example .env   # then fill in CONTROL_PLANE_URL and WORKER_TOKEN
pip install -r requirements.txt
python -m worker
```

Or from the project root: `bash scripts/start_worker.sh`.

## Configuration

All configuration comes from environment variables (see `.env.example`).
`CONTROL_PLANE_URL` and `WORKER_TOKEN` are mandatory — the worker exits
with a clear error if either is missing. No secret is ever logged.

## Tests

```bash
python -m pytest tests/ -v
```

Tests use mocked HTTP only — no GPU, no Ollama, no ComfyUI, no live
control plane is needed.

## Layout

- `worker.py` — main loop (register / heartbeat / poll / execute / report)
- `config.py` — env-based configuration + validation
- `adapters/ollama.py` — chat / embeddings / model listing
- `adapters/comfyui.py` — SDXL txt2img via ComfyUI API
- `adapters/vision.py` — image analysis via Ollama vision model
- `adapters/embedding.py` — embeddings via Ollama
- `adapters/audio.py` — transcription via faster-whisper (optional dep)
