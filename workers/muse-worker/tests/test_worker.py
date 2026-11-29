"""Tests for the Muse worker connector.

All HTTP is mocked with unittest.mock — no GPU, no Ollama, no ComfyUI,
and no live control plane are needed to run these tests.
"""
import os
import sys
from unittest import mock

import pytest

# Make `worker`, `config` and `adapters` importable from the package dir.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import worker as worker_mod  # noqa: E402
from adapters import WorkerAdapterError  # noqa: E402
from adapters import comfyui as comfyui_adapter  # noqa: E402
from adapters import ollama as ollama_adapter  # noqa: E402
from config import ConfigError, load_config  # noqa: E402

BASE_ENV = {
    "CONTROL_PLANE_URL": "http://cp.example:8000",
    "WORKER_TOKEN": "test-token",
}


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, content=b"", text=""):
        self.status_code = status_code
        self._json_data = json_data
        self.content = content
        self.text = text if text else ("" if json_data is None else str(json_data))

    def json(self):
        if self._json_data is None:
            raise ValueError("No JSON")
        return self._json_data


# ---------------------------------------------------------------- config

def test_config_defaults(monkeypatch):
    for key in list(os.environ):
        if key.startswith(("CONTROL_PLANE", "WORKER", "OLLAMA", "COMFYUI")):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("CONTROL_PLANE_URL", "http://localhost:8000")
    monkeypatch.setenv("WORKER_TOKEN", "tok")
    cfg = load_config()
    assert cfg.control_plane_url == "http://localhost:8000"
    assert cfg.worker_token == "tok"
    assert cfg.worker_type == "gpu-colab"
    assert cfg.ollama_url == "http://127.0.0.1:11434"
    assert cfg.comfyui_url == "http://127.0.0.1:8188"
    assert cfg.poll_interval == 5
    assert cfg.heartbeat_interval == 15
    assert cfg.worker_id  # hostname + short uuid default
    assert cfg.worker_name == cfg.worker_id


def test_config_overrides(monkeypatch):
    monkeypatch.setenv("CONTROL_PLANE_URL", "https://cp.example.com")
    monkeypatch.setenv("WORKER_TOKEN", "secret-token")
    monkeypatch.setenv("WORKER_ID", "w-1")
    monkeypatch.setenv("WORKER_NAME", "Colab GPU 1")
    monkeypatch.setenv("WORKER_TYPE", "gpu-colab")
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:11435")
    monkeypatch.setenv("COMFYUI_URL", "http://127.0.0.1:8189")
    monkeypatch.setenv("WORKER_POLL_INTERVAL", "2")
    monkeypatch.setenv("WORKER_HEARTBEAT_INTERVAL", "30")
    cfg = load_config()
    assert cfg.worker_id == "w-1"
    assert cfg.worker_name == "Colab GPU 1"
    assert cfg.ollama_url == "http://127.0.0.1:11435"
    assert cfg.comfyui_url == "http://127.0.0.1:8189"
    assert cfg.poll_interval == 2
    assert cfg.heartbeat_interval == 30
    assert cfg.register_url == "https://cp.example.com/api/workers/register"
    assert cfg.next_task_url == "https://cp.example.com/api/workers/w-1/next-task"


def test_config_missing_control_plane_url(monkeypatch):
    monkeypatch.delenv("CONTROL_PLANE_URL", raising=False)
    monkeypatch.setenv("WORKER_TOKEN", "tok")
    with pytest.raises(ConfigError, match="CONTROL_PLANE_URL"):
        load_config()


def test_config_missing_token(monkeypatch):
    monkeypatch.setenv("CONTROL_PLANE_URL", "http://localhost:8000")
    monkeypatch.delenv("WORKER_TOKEN", raising=False)
    with pytest.raises(ConfigError, match="WORKER_TOKEN"):
        load_config()


def test_config_bad_poll_interval(monkeypatch):
    monkeypatch.setenv("CONTROL_PLANE_URL", "http://localhost:8000")
    monkeypatch.setenv("WORKER_TOKEN", "tok")
    monkeypatch.setenv("WORKER_POLL_INTERVAL", "not-a-number")
    with pytest.raises(ConfigError, match="WORKER_POLL_INTERVAL"):
        load_config()


# ---------------------------------------------------------------- backoff

@pytest.mark.parametrize(
    "attempt,expected",
    [(0, 1), (1, 2), (2, 4), (3, 8), (4, 16), (5, 32), (6, 60), (7, 60), (20, 60)],
)
def test_backoff_sequence(attempt, expected):
    assert worker_mod.backoff_delay(attempt) == expected


# ---------------------------------------------------------------- ollama adapter

def test_ollama_chat_success():
    with mock.patch("adapters.ollama.requests.request") as req:
        req.return_value = FakeResponse(
            200, {"message": {"role": "assistant", "content": "Hello!"}}
        )
        text = ollama_adapter.chat(
            "http://127.0.0.1:11434", "qwen3:8b",
            [{"role": "user", "content": "Hi"}], system="Be brief.",
        )
    assert text == "Hello!"
    _, kwargs = req.call_args
    assert kwargs["json"]["model"] == "qwen3:8b"
    assert kwargs["json"]["stream"] is False
    assert kwargs["json"]["messages"][0] == {"role": "system", "content": "Be brief."}


def test_ollama_chat_http_error():
    with mock.patch("adapters.ollama.requests.request") as req:
        req.return_value = FakeResponse(404, text="model not found")
        with pytest.raises(WorkerAdapterError, match="404"):
            ollama_adapter.chat(
                "http://127.0.0.1:11434", "nope:1b",
                [{"role": "user", "content": "Hi"}],
            )


def test_ollama_embeddings_success():
    with mock.patch("adapters.ollama.requests.request") as req:
        req.return_value = FakeResponse(200, {"embedding": [0.1, 0.2, 0.3]})
        vec = ollama_adapter.embeddings(
            "http://127.0.0.1:11434", "nomic-embed-text", "hello world"
        )
    assert vec == [0.1, 0.2, 0.3]
    _, kwargs = req.call_args
    assert kwargs["json"] == {"model": "nomic-embed-text", "prompt": "hello world"}


def test_ollama_list_models():
    with mock.patch("adapters.ollama.requests.request") as req:
        req.return_value = FakeResponse(
            200, {"models": [{"name": "qwen3:8b"}, {"name": "nomic-embed-text"}]}
        )
        models = ollama_adapter.list_models("http://127.0.0.1:11434")
    assert models == ["qwen3:8b", "nomic-embed-text"]


def test_ollama_list_models_empty():
    with mock.patch("adapters.ollama.requests.request") as req:
        req.return_value = FakeResponse(200, {"models": []})
        assert ollama_adapter.list_models("http://127.0.0.1:11434") == []


# ---------------------------------------------------------------- comfyui adapter

def _comfy_workflow():
    return {
        "nodes": [
            {"id": 2, "type": "CLIPTextEncode",
             "widgets_values": ["__PROMPT__"]},
            {"id": 3, "type": "CLIPTextEncode",
             "widgets_values": ["__NEGATIVE_PROMPT__"]},
            {"id": 4, "type": "EmptyLatentImage",
             "widgets_values": ["__WIDTH__", "__HEIGHT__", 1]},
            {"id": 5, "type": "KSampler",
             "widgets_values": ["__SEED__", "__STEPS__", "__CFG__"]},
        ],
        "links": [],
    }


def test_comfyui_apply_inputs_replaces_placeholders():
    out = comfyui_adapter.apply_inputs(
        _comfy_workflow(), prompt="a cat", negative_prompt="blurry",
        width=512, height=768, steps=20, cfg=8.5, seed=42,
    )
    values = [n["widgets_values"] for n in out["nodes"]]
    assert values[0] == ["a cat"]
    assert values[1] == ["blurry"]
    assert values[2] == [512, 768, 1]
    assert values[3] == [42, 20, 8.5]
    # Original workflow untouched (deep copy).
    assert _comfy_workflow()["nodes"][0]["widgets_values"] == ["__PROMPT__"]


def test_comfyui_generate_success(tmp_path):
    wf_path = tmp_path / "wf.json"
    wf_path.write_text(
        '{"nodes": [], "links": []}', encoding="utf-8"
    )
    history = {
        "abc123": {
            "status": {"completed": True, "status_str": "success", "messages": []},
            "outputs": {"6": {"images": [
                {"filename": "out_00001_.png", "subfolder": "", "type": "output"}
            ]}},
        }
    }
    with mock.patch("adapters.comfyui.requests.post") as mock_post, \
            mock.patch("adapters.comfyui.requests.get") as mock_get:
        mock_post.return_value = FakeResponse(200, {"prompt_id": "abc123"})
        mock_get.side_effect = [
            FakeResponse(200, history),
            FakeResponse(200, content=b"\x89PNG fake image bytes"),
        ]
        blob, filename = comfyui_adapter.generate(
            "http://127.0.0.1:8188", prompt="a cat",
            workflow_path=str(wf_path), timeout=60,
        )
    assert blob == b"\x89PNG fake image bytes"
    assert filename == "out_00001_.png"
    # Queue call carried the workflow JSON.
    _, kwargs = mock_post.call_args
    assert "prompt" in kwargs["json"]
    # Image download hit /view with the right filename.
    view_url, view_kwargs = mock_get.call_args_list[1][0][0], mock_get.call_args_list[1][1]
    assert view_url.endswith("/view")
    assert view_kwargs["params"]["filename"] == "out_00001_.png"


def test_comfyui_generate_missing_workflow_file():
    with pytest.raises(WorkerAdapterError, match="not found"):
        comfyui_adapter.generate(
            "http://127.0.0.1:8188", prompt="x",
            workflow_path="/nonexistent/wf.json",
        )


def test_comfyui_generate_queue_error():
    # Real queue-error path: valid workflow file, failing /prompt.
    import json as _json
    import tempfile

    with tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8") as fh:
        _json.dump({"nodes": [], "links": []}, fh)
        path = fh.name
    with mock.patch("adapters.comfyui.requests.post") as mock_post:
        mock_post.return_value = FakeResponse(500, text="queue full")
        with pytest.raises(WorkerAdapterError, match="500"):
            comfyui_adapter.generate(
                "http://127.0.0.1:8188", prompt="x",
                workflow_path=path, timeout=60,
            )


# ---------------------------------------------------------------- register payload

def _cfg():
    return load_config(dict(BASE_ENV, WORKER_ID="w-1", WORKER_NAME="W1"))


def test_register_payload(monkeypatch):
    cfg = _cfg()
    with mock.patch("worker.ollama_adapter.list_models",
                    return_value=["qwen3:8b", "nomic-embed-text"]), \
            mock.patch("worker.requests.get") as mock_get, \
            mock.patch("worker.audio_adapter.WhisperModel", None), \
            mock.patch("worker.get_gpu_info", return_value=None):
        mock_get.return_value = FakeResponse(200, {"system": {}})
        payload = worker_mod.build_register_payload(cfg)
    assert payload["worker_id"] == "w-1"
    assert payload["name"] == "W1"
    assert payload["type"] == "gpu-colab"
    assert "chat" in payload["capabilities"]
    assert "embedding" in payload["capabilities"]
    assert "vision" in payload["capabilities"]
    assert "image" in payload["capabilities"]
    assert "transcribe" not in payload["capabilities"]  # faster-whisper absent
    assert payload["models"] == ["qwen3:8b", "nomic-embed-text"]
    assert payload["gpu"] is None


def test_register_success_posts_token_auth():
    cfg = _cfg()
    with mock.patch("worker.build_register_payload",
                    return_value={"worker_id": "w-1"}), \
            mock.patch("worker.requests.post") as mock_post:
        mock_post.return_value = FakeResponse(200, {"ok": True})
        assert worker_mod.register(cfg) is True
    _, kwargs = mock_post.call_args
    assert kwargs["headers"]["Authorization"] == "Bearer test-token"
    # Regresi 29 Nov 2026: server hanya membaca X-Worker-Token; tanpa header
    # ini semua endpoint worker menolak 401 meski token benar.
    assert kwargs["headers"]["X-Worker-Token"] == "test-token"
    assert kwargs["json"] == {"worker_id": "w-1"}
    assert mock_post.call_args[0][0].endswith("/api/workers/register")


def test_register_payload_gpu_is_string(monkeypatch):
    cfg = _cfg()
    gpu = {"name": "Tesla T4", "memory_total_mb": 15360,
           "memory_used_mb": 100, "utilization_percent": 5}
    with mock.patch("worker.ollama_adapter.list_models", return_value=[]), \
            mock.patch("worker.requests.get") as mock_get, \
            mock.patch("worker.audio_adapter.WhisperModel", None), \
            mock.patch("worker.get_gpu_info", return_value=gpu):
        mock_get.return_value = FakeResponse(200, {"system": {}})
        payload = worker_mod.build_register_payload(cfg)
    # Regresi 29 Nov 2026: mengirim dict gpu mentah ditolak server 422
    # (WorkerRegisterRequest mengharapkan gpu: str, vram_mb: int).
    assert payload["gpu"] == "Tesla T4"
    assert payload["vram_mb"] == 15360


def test_register_failure_returns_false():
    cfg = _cfg()
    with mock.patch("worker.build_register_payload",
                    return_value={"worker_id": "w-1"}), \
            mock.patch("worker.requests.post") as mock_post:
        mock_post.return_value = FakeResponse(401, text="bad token")
        assert worker_mod.register(cfg) is False


def test_heartbeat_success():
    cfg = _cfg()
    with mock.patch("worker.requests.post") as mock_post, \
            mock.patch("worker.get_system_metrics", return_value={}):
        mock_post.return_value = FakeResponse(200, {"ok": True})
        assert worker_mod.send_heartbeat(cfg) is True
    assert mock_post.call_args[0][0].endswith("/api/workers/w-1/heartbeat")


def test_heartbeat_posts_flat_fields():
    # Regresi 29 Nov 2026: payload lama {"worker_id", "metrics": {...}}
    # diabaikan pydantic sebagai extra fields — metrik tidak pernah tersimpan.
    cfg = _cfg()
    metrics = {"cpu_percent": 10.0, "memory_percent": 20.0,
               "gpu": {"memory_used_mb": 100, "utilization_percent": 5}}
    with mock.patch("worker.requests.post") as mock_post, \
            mock.patch("worker.get_system_metrics", return_value=metrics):
        mock_post.return_value = FakeResponse(200, {"ok": True})
        assert worker_mod.send_heartbeat(cfg) is True
    _, kwargs = mock_post.call_args
    body = kwargs["json"]
    assert "metrics" not in body and "worker_id" not in body
    assert body["cpu_percent"] == 10.0
    assert body["ram_percent"] == 20.0
    assert body["vram_used_mb"] == 100
    assert body["gpu_util_percent"] == 5


def test_poll_next_task_none_on_empty():
    cfg = _cfg()
    with mock.patch("worker.requests.get") as mock_get:
        mock_get.return_value = FakeResponse(200, {})
        assert worker_mod.poll_next_task(cfg) is None


def test_poll_next_task_returns_task():
    cfg = _cfg()
    task = {"id": "t-1", "type": "chat", "params": {"messages": []}}
    with mock.patch("worker.requests.get") as mock_get:
        mock_get.return_value = FakeResponse(200, {"task": task})
        assert worker_mod.poll_next_task(cfg) == task


# ---------------------------------------------------------------- execute_task

def test_execute_chat(monkeypatch):
    cfg = _cfg()
    with mock.patch("worker.fetch_task_status", return_value="running"), \
            mock.patch("worker.ollama_adapter.chat", return_value="Hi there"):
        result, artifact = worker_mod.execute_task(
            cfg, {"id": "t-1", "type": "chat",
                  "params": {"messages": [{"role": "user", "content": "Hi"}]}})
    assert result["text"] == "Hi there"
    assert artifact is None


def test_execute_unknown_type():
    cfg = _cfg()
    with mock.patch("worker.fetch_task_status", return_value="running"):
        with pytest.raises(WorkerAdapterError, match="Unknown task type"):
            worker_mod.execute_task(cfg, {"id": "t-9", "type": "teleport"})


def test_execute_cancelled_task_not_started():
    cfg = _cfg()
    with mock.patch("worker.fetch_task_status", return_value="cancelled"), \
            mock.patch("worker.ollama_adapter.chat") as mock_chat:
        with pytest.raises(WorkerAdapterError, match="cancelled"):
            worker_mod.execute_task(
                cfg, {"id": "t-2", "type": "chat", "params": {}})
    mock_chat.assert_not_called()


def test_execute_transcribe_without_faster_whisper(tmp_path):
    cfg = _cfg()
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"fake")
    with mock.patch("worker.fetch_task_status", return_value="running"), \
            mock.patch("worker.audio_adapter.WhisperModel", None):
        with pytest.raises(WorkerAdapterError, match="faster-whisper not installed"):
            worker_mod.execute_task(
                cfg, {"id": "t-3", "type": "transcribe",
                      "params": {"audio_path": str(audio)}})
