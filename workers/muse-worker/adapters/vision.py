"""Vision adapter: image analysis via Ollama (qwen2.5vl:3b).

Sends the image as base64 in Ollama's chat format:
{"role": "user", "content": prompt, "images": [base64]}.
"""
from __future__ import annotations

from . import WorkerAdapterError
from . import ollama as ollama_adapter

DEFAULT_MODEL = "qwen2.5vl:3b"


def analyze_image(ollama_url: str, *, prompt: str, image_base64: str,
                   model: str = DEFAULT_MODEL,
                   timeout: int = ollama_adapter.DEFAULT_CHAT_TIMEOUT) -> str:
    """Describe/analyse one base64-encoded image. Returns the model text."""
    if not image_base64:
        raise WorkerAdapterError("analyze_image called with an empty image.")
    messages = [{
        "role": "user",
        "content": prompt,
        "images": [image_base64],
    }]
    return ollama_adapter.chat(
        ollama_url, model, messages, timeout=timeout,
    )
