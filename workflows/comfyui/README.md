# ComfyUI workflows — Muse

## `sdxl_txt2img.json` — SDXL text-to-image

A standard SDXL txt2img graph (ComfyUI frontend export format):

```
CheckpointLoaderSimple (sd_xl_base_1.0.safetensors)
  ├─ CLIPTextEncode (+)  → KSampler positive
  ├─ CLIPTextEncode (−)  → KSampler negative
  ├─ EmptyLatentImage    → KSampler latent
  └─ VAE                 → VAEDecode
KSampler (euler / normal) → VAEDecode → SaveImage + PreviewImage
```

Node IDs: 1 checkpoint, 2 positive prompt, 3 negative prompt,
4 latent size, 5 sampler, 6 VAE decode, 7 save, 8 preview.
Links 1–10 wire them together (see the `links` array in the JSON).

## Model files expected

Put these in `~/ComfyUI/models/` (the installer script does this for you):

| File | Location | Source |
| ---- | -------- | ------ |
| `sd_xl_base_1.0.safetensors` (~6.9 GB) | `models/checkpoints/` | https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0 |
| `sdxl_vae.safetensors` (~335 MB, optional — SDXL base has a built-in VAE) | `models/vae/` | https://huggingface.co/stabilityai/sdxl-vae |

The checkpoint name in node 1 must match the filename exactly, or
ComfyUI will fail to load the workflow.

## Load it in ComfyUI (manual)

1. Start ComfyUI (`python main.py --listen 127.0.0.1 --port 8188`).
2. In the ComfyUI web UI: drag `sdxl_txt2img.json` onto the canvas,
   or use the menu → **Load**.
3. Replace the `__PROMPT__` / `__NEGATIVE_PROMPT__` placeholders with
   your text, set width/height/steps/cfg/seed, and click **Queue Prompt**.

## Placeholders (used by the worker)

The Muse worker (`workers/muse-worker/adapters/comfyui.py`) replaces
these strings before queueing — do not rename them:

| Placeholder | Replaced by |
| ----------- | ----------- |
| `__PROMPT__` | task `prompt` |
| `__NEGATIVE_PROMPT__` | task `negative_prompt` |
| `__WIDTH__` / `__HEIGHT__` | task `width` / `height` (integers) |
| `__STEPS__` | task `steps` (integer) |
| `__CFG__` | task `cfg` (float) |
| `__SEED__` | task `seed` (integer) |

Defaults used by the worker when a task omits them:
1024×1024, 30 steps, cfg 7.0, seed 0.
