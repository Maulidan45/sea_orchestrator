"""Embedding adapter: text embeddings via Ollama (nomic-embed-text)."""
from __future__ import annotations

from . import ollama as ollama_adapter

DEFAULT_MODEL = "nomic-embed-text"


def embed_text(ollama_url: str, text: str,
               model: str = DEFAULT_MODEL) -> list[float]:
    """Return the embedding vector for one text."""
    return ollama_adapter.embeddings(ollama_url, model, text)
