"""Worker adapters package."""
from __future__ import annotations


class WorkerAdapterError(Exception):
    """Raised by an adapter when a backend call fails.

    The worker catches this, reports the task as failed with the message,
    and keeps running — an adapter failure must never crash the worker.
    """
