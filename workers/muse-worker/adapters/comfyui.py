"""ComfyUI adapter: SDXL txt2img generation.

Loads a workflow JSON file, replaces the placeholders
(__PROMPT__, __NEGATIVE_PROMPT__, __WIDTH__, __HEIGHT__, __STEPS__,
__CFG__, __SEED__) on the matching nodes, queues it via POST /prompt,
polls GET /history/{prompt_id} until it finishes (timeout 1200 s),
then downloads the output image via GET /view.
"""
from __future__ import annotations

import copy
import json
import os
import time

import requests

from . import WorkerAdapterError

DEFAULT_TIMEOUT = 1200  # seconds — SDXL on a T4 can be slow
POLL_INTERVAL = 2  # seconds


def _load_workflow(workflow_path: str) -> dict:
    try:
        with open(workflow_path, encoding="utf-8") as fh:
            workflow = json.load(fh)
    except FileNotFoundError as exc:
        raise WorkerAdapterError(
            f"ComfyUI workflow file not found: {workflow_path}"
        ) from exc
    except (OSError, ValueError) as exc:
        raise WorkerAdapterError(
            f"ComfyUI workflow file {workflow_path} is unreadable/invalid JSON: {exc}"
        ) from exc
    if not isinstance(workflow, dict) or "nodes" not in workflow:
        raise WorkerAdapterError(
            f"ComfyUI workflow file {workflow_path} has no 'nodes' key — "
            "not a valid ComfyUI workflow export."
        )
    return workflow


def apply_inputs(workflow: dict, *, prompt: str, negative_prompt: str = "",
                 width: int = 1024, height: int = 1024, steps: int = 30,
                 cfg: float = 7.0, seed: int = 0) -> dict:
    """Return a copy of the workflow with placeholders replaced.

    Works on the ComfyUI frontend export format (nodes list with
    ``widgets_values``) and on the API format (dict keyed by node id with
    ``inputs``). String placeholders are replaced; numeric placeholders
    ("__WIDTH__" etc.) are replaced by real numbers.
    """
    wf = copy.deepcopy(workflow)
    replacements_str = {
        "__PROMPT__": prompt,
        "__NEGATIVE_PROMPT__": negative_prompt,
    }
    replacements_num = {
        "__WIDTH__": int(width),
        "__HEIGHT__": int(height),
        "__STEPS__": int(steps),
        "__CFG__": float(cfg),
        "__SEED__": int(seed),
    }

    def replace(value):
        if isinstance(value, str):
            if value in replacements_num:
                return replacements_num[value]
            for old, new in replacements_str.items():
                value = value.replace(old, new)
            return value
        if isinstance(value, list):
            return [replace(v) for v in value]
        if isinstance(value, dict):
            return {k: replace(v) for k, v in value.items()}
        return value

    nodes = wf.get("nodes")
    if isinstance(nodes, list):
        for node in nodes:
            if "widgets_values" in node:
                node["widgets_values"] = replace(node["widgets_values"])
            if "inputs" in node:
                node["inputs"] = replace(node["inputs"])
    elif isinstance(nodes, dict):
        for node in nodes.values():
            if isinstance(node, dict) and "inputs" in node:
                node["inputs"] = replace(node["inputs"])
    return wf


def _post_json(url: str, payload: dict, timeout: int) -> dict:
    try:
        resp = requests.post(url, json=payload, timeout=timeout)
    except requests.RequestException as exc:
        raise WorkerAdapterError(f"ComfyUI request to {url} failed: {exc}") from exc
    if resp.status_code >= 400:
        raise WorkerAdapterError(
            f"ComfyUI request to {url} returned HTTP {resp.status_code}: "
            f"{resp.text[:500]}"
        )
    try:
        return resp.json()
    except ValueError as exc:
        raise WorkerAdapterError(
            f"ComfyUI {url} returned non-JSON response: {resp.text[:200]}"
        ) from exc


def _get_json(url: str, timeout: int) -> dict:
    try:
        resp = requests.get(url, timeout=timeout)
    except requests.RequestException as exc:
        raise WorkerAdapterError(f"ComfyUI request to {url} failed: {exc}") from exc
    if resp.status_code >= 400:
        raise WorkerAdapterError(
            f"ComfyUI request to {url} returned HTTP {resp.status_code}: "
            f"{resp.text[:500]}"
        )
    try:
        return resp.json()
    except ValueError as exc:
        raise WorkerAdapterError(
            f"ComfyUI {url} returned non-JSON response: {resp.text[:200]}"
        ) from exc


def generate(comfyui_url: str, *, prompt: str, negative_prompt: str = "",
             width: int = 1024, height: int = 1024, steps: int = 30,
             cfg: float = 7.0, seed: int = 0,
             workflow_path: str | None = None,
             timeout: int = DEFAULT_TIMEOUT) -> tuple[bytes, str]:
    """Generate one image. Returns (image_bytes, filename)."""
    base = comfyui_url.rstrip("/")
    if workflow_path is None:
        here = os.path.dirname(os.path.abspath(__file__))
        workflow_path = os.path.join(
            here, "..", "..", "..", "workflows", "comfyui", "sdxl_txt2img.json"
        )
        workflow_path = os.path.normpath(workflow_path)

    workflow = apply_inputs(
        _load_workflow(workflow_path),
        prompt=prompt, negative_prompt=negative_prompt,
        width=width, height=height, steps=steps, cfg=cfg, seed=seed,
    )

    queued = _post_json(f"{base}/prompt", {"prompt": workflow}, timeout=30)
    prompt_id = queued.get("prompt_id")
    if not prompt_id:
        raise WorkerAdapterError(
            f"ComfyUI /prompt response has no prompt_id: {queued!r}"[:500]
        )

    deadline = time.monotonic() + timeout
    while True:
        if time.monotonic() > deadline:
            raise WorkerAdapterError(
                f"ComfyUI generation timed out after {timeout}s "
                f"(prompt_id={prompt_id})."
            )
        history = _get_json(f"{base}/history/{prompt_id}", timeout=30)
        entry = history.get(prompt_id)
        if entry and entry.get("status", {}).get("completed"):
            status = entry["status"]
            if not status.get("status_str") == "success" and status.get("messages"):
                raise WorkerAdapterError(
                    f"ComfyUI generation failed (prompt_id={prompt_id}): "
                    f"{status['messages']!r}"[:500]
                )
            outputs = entry.get("outputs", {})
            for node_outputs in outputs.values():
                for image in node_outputs.get("images", []):
                    filename = image.get("filename")
                    if not filename:
                        continue
                    try:
                        resp = requests.get(
                            f"{base}/view",
                            params={"filename": filename,
                                    "subfolder": image.get("subfolder", ""),
                                    "type": image.get("type", "output")},
                            timeout=120,
                        )
                    except requests.RequestException as exc:
                        raise WorkerAdapterError(
                            f"ComfyUI /view download failed for {filename}: {exc}"
                        ) from exc
                    if resp.status_code >= 400:
                        raise WorkerAdapterError(
                            f"ComfyUI /view for {filename} returned "
                            f"HTTP {resp.status_code}."
                        )
                    return resp.content, filename
            raise WorkerAdapterError(
                f"ComfyUI history for prompt_id={prompt_id} completed "
                "but contains no output image."
            )
        time.sleep(POLL_INTERVAL)
