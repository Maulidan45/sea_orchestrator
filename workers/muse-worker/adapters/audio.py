"""Audio adapter: transcription via faster-whisper (optional dependency).

faster-whisper is NOT a hard requirement. If it is not installed, this
module imports fine and transcribe() raises WorkerAdapterError with a
clear "faster-whisper not installed" message — the task fails, the
worker does NOT crash.
"""
from __future__ import annotations

import os

from . import WorkerAdapterError

try:
    from faster_whisper import WhisperModel
except ImportError:  # pragma: no cover - exercised by tests via patching
    WhisperModel = None  # type: ignore[assignment]

_MODEL_CACHE: dict = {}


def _load_model(model_size: str = "base"):
    if WhisperModel is None:
        raise WorkerAdapterError(
            "faster-whisper not installed — cannot run transcription. "
            "Install it with: pip install faster-whisper "
            "(it brings its own torch/ctranslate2)."
        )
    if model_size in _MODEL_CACHE:
        return _MODEL_CACHE[model_size]
    try:
        import torch
        cuda_available = bool(torch.cuda.is_available())
    except Exception:
        cuda_available = False
    device = "cuda" if cuda_available else "cpu"
    compute_type = "float16" if cuda_available else "int8"
    try:
        model = WhisperModel(model_size, device=device, compute_type=compute_type)
    except Exception as exc:
        raise WorkerAdapterError(
            f"Failed to load faster-whisper model {model_size!r} "
            f"on {device}: {exc}"
        ) from exc
    _MODEL_CACHE[model_size] = model
    return model


def transcribe(audio_path: str, model_size: str = "base") -> dict:
    """Transcribe an audio file.

    Returns {"text": str, "segments": [...], "language": str | None}.
    """
    if not os.path.isfile(audio_path):
        raise WorkerAdapterError(f"Audio file not found: {audio_path}")
    model = _load_model(model_size)
    try:
        segments, info = model.transcribe(audio_path, beam_size=5)
        segment_list = [
            {"start": s.start, "end": s.end, "text": s.text}
            for s in segments
        ]
    except Exception as exc:
        raise WorkerAdapterError(f"Transcription failed for {audio_path}: {exc}") from exc
    text = "".join(seg["text"] for seg in segment_list).strip()
    return {
        "text": text,
        "segments": segment_list,
        "language": getattr(info, "language", None),
    }
