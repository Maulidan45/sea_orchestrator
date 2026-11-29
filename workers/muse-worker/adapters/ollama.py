"""Ollama adapter: chat, embeddings, model listing.

All calls go to the local Ollama server (OLLAMA_URL). HTTP errors are
converted to WorkerAdapterError with a clear message; the worker never
sees a raw requests exception from this module.
"""
from __future__ import annotations

import requests

from . import WorkerAdapterError

DEFAULT_CHAT_TIMEOUT = 300  # seconds — long generations need a big window
DEFAULT_TIMEOUT = 30


def _request(method: str, url: str, timeout: int, **kwargs):
    try:
        resp = requests.request(method, url, timeout=timeout, **kwargs)
    except requests.RequestException as exc:
        raise WorkerAdapterError(
            f"Ollama request to {url} failed: {exc}"
        ) from exc
    if resp.status_code >= 400:
        raise WorkerAdapterError(
            f"Ollama request to {url} returned HTTP {resp.status_code}: "
            f"{resp.text[:500]}"
        )
    return resp


def chat(ollama_url: str, model: str, messages: list, system: str | None = None,
         timeout: int = DEFAULT_CHAT_TIMEOUT) -> str:
    """Chat completion (non-streaming). Returns the assistant message text."""
    payload_messages = list(messages)
    if system:
        payload_messages = [{"role": "system", "content": system}] + payload_messages
    resp = _request(
        "POST", f"{ollama_url.rstrip('/')}/api/chat", timeout,
        json={"model": model, "messages": payload_messages, "stream": False},
    )
    try:
        data = resp.json()
    except ValueError as exc:
        raise WorkerAdapterError(
            f"Ollama /api/chat returned non-JSON response: {resp.text[:200]}"
        ) from exc
    content = (data.get("message") or {}).get("content")
    if content is None:
        raise WorkerAdapterError(
            f"Ollama /api/chat response has no message.content: {data!r}"[:500]
        )
    return content


def embeddings(ollama_url: str, model: str, text: str,
               timeout: int = DEFAULT_TIMEOUT) -> list[float]:
    """Single-text embedding. Returns the embedding vector."""
    resp = _request(
        "POST", f"{ollama_url.rstrip('/')}/api/embeddings", timeout,
        json={"model": model, "prompt": text},
    )
    try:
        data = resp.json()
    except ValueError as exc:
        raise WorkerAdapterError(
            f"Ollama /api/embeddings returned non-JSON response: {resp.text[:200]}"
        ) from exc
    embedding = data.get("embedding")
    if embedding is None:
        raise WorkerAdapterError(
            f"Ollama /api/embeddings response has no embedding: {data!r}"[:500]
        )
    return embedding


def list_models(ollama_url: str, timeout: int = DEFAULT_TIMEOUT) -> list[str]:
    """Return the names of models installed in Ollama (empty list if none)."""
    resp = _request("GET", f"{ollama_url.rstrip('/')}/api/tags", timeout)
    try:
        data = resp.json()
    except ValueError as exc:
        raise WorkerAdapterError(
            f"Ollama /api/tags returned non-JSON response: {resp.text[:200]}"
        ) from exc
    return [m.get("name") for m in data.get("models", []) if m.get("name")]
