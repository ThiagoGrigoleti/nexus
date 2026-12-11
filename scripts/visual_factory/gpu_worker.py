"""Local CUDA GPU worker executed inside D:\\nexus-visual-env\\venv. Never touches NEXUS core venv."""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import time
from pathlib import Path

# Enforce all caches strictly on D: before importing torch/diffusers
ENV_ROOT = Path(r"D:\nexus-visual-env")
os.environ.setdefault("HF_HOME", str(ENV_ROOT / "hf-cache"))
os.environ.setdefault("TORCH_HOME", str(ENV_ROOT / "torch-cache"))
os.environ.setdefault("TMP", str(ENV_ROOT / "tmp"))
os.environ.setdefault("TEMP", str(ENV_ROOT / "tmp"))
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

import psutil  # noqa: E402
import torch  # noqa: E402
from diffusers import StableDiffusionXLImg2ImgPipeline, StableDiffusionXLPipeline  # noqa: E402
from PIL import Image  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_batch(jobs_path: Path) -> None:
    payload = json.loads(jobs_path.read_text(encoding="utf-8"))
    model_id = payload.get("model_id", "segmind/SSD-1B")
    jobs = payload["jobs"]

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU not available in D:\\nexus-visual-env")

    t_load0 = time.perf_counter()
    local_ckpt = ENV_ROOT / "models/SSD-1B.safetensors"
    local_cfg = ENV_ROOT / "models/SSD-1B-config"
    if local_ckpt.is_file() and local_cfg.is_dir():
        txt2img = StableDiffusionXLPipeline.from_single_file(
            str(local_ckpt),
            config=str(local_cfg),
            torch_dtype=torch.float16,
            use_safetensors=True,
            local_files_only=True,
        )
        # Materialize text_encoder_2.text_projection.weight from single-file checkpoint if left on meta
        if txt2img.text_encoder_2.text_projection.weight.device.type == "meta":
            from safetensors import safe_open
            with safe_open(str(local_ckpt), framework="pt") as sf:
                proj = sf.get_tensor("conditioner.embedders.1.model.text_projection.weight")
            txt2img.text_encoder_2.text_projection.weight = torch.nn.Parameter(
                proj.contiguous().to(torch.float16), requires_grad=False
            )
    else:
        txt2img = StableDiffusionXLPipeline.from_pretrained(
            model_id,
            dtype=torch.float16,
            use_safetensors=True,
        )
    txt2img.enable_attention_slicing()
    txt2img.vae.enable_tiling()
    txt2img.to("cuda")
    img2img = None
    load_seconds = round(time.perf_counter() - t_load0, 2)

    results = []
    for job in jobs:
        out_path = Path(job["output_path"])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        seed = int(job.get("seed", 42))
        width = int(job.get("width", 768))
        height = int(job.get("height", 768))
        steps = int(job.get("steps", 22))
        guidance = float(job.get("guidance_scale", 7.5))
        prompt = str(job["prompt"])
        neg = str(job.get("negative_prompt", "blurry, deformed, watermark, text, logo, extra limbs, low quality"))
        ref_path = job.get("reference_image")
        strength = float(job.get("strength", 0.55))

        torch.cuda.reset_peak_memory_stats()
        t0 = time.perf_counter()
        oom_fallback = False

        def _generate(use_offload: bool = False):
            nonlocal img2img
            gen = torch.Generator(device="cuda").manual_seed(seed)
            if ref_path:
                if img2img is None:
                    img2img = StableDiffusionXLImg2ImgPipeline(**txt2img.components)
                    img2img.enable_attention_slicing()
                    img2img.vae.enable_tiling()
                if use_offload:
                    img2img.enable_model_cpu_offload()
                init_im = Image.open(ref_path).convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
                return img2img(
                    prompt=prompt,
                    negative_prompt=neg,
                    image=init_im,
                    strength=strength,
                    num_inference_steps=steps,
                    guidance_scale=guidance,
                    generator=gen,
                ).images[0]
            if use_offload:
                txt2img.enable_model_cpu_offload()
            return txt2img(
                prompt=prompt,
                negative_prompt=neg,
                width=width,
                height=height,
                num_inference_steps=steps,
                guidance_scale=guidance,
                generator=gen,
            ).images[0]

        try:
            image = _generate(use_offload=False)
        except torch.cuda.OutOfMemoryError:
            oom_fallback = True
            gc.collect()
            torch.cuda.empty_cache()
            image = _generate(use_offload=True)

        image.save(out_path)
        elapsed = round(time.perf_counter() - t0, 2)
        peak_vram_mb = round(torch.cuda.max_memory_allocated() / (1024 * 1024), 1)
        ram_mb = round(psutil.Process().memory_info().rss / (1024 * 1024), 1)
        torch.cuda.empty_cache()

        results.append({
            "id": job.get("id", out_path.stem),
            "output_path": str(out_path),
            "sha256": sha256_file(out_path),
            "model_id": model_id,
            "weights_license": "Apache-2.0",
            "seed": seed,
            "width": width,
            "height": height,
            "steps": steps,
            "guidance_scale": guidance,
            "reference_image": ref_path,
            "strength": strength if ref_path else None,
            "elapsed_seconds": elapsed,
            "peak_vram_mb": peak_vram_mb,
            "process_ram_mb": ram_mb,
            "oom_cpu_offload_used": oom_fallback,
        })

    out_report = {
        "gpu": torch.cuda.get_device_name(0),
        "cuda_version": torch.version.cuda,
        "torch_version": torch.__version__,
        "model_id": model_id,
        "weights_license": "Apache-2.0",
        "model_load_seconds": load_seconds,
        "results": results,
    }
    Path(payload["report_path"]).write_text(json.dumps(out_report, indent=2), encoding="utf-8")
    print(json.dumps(out_report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("jobs_json", type=Path)
    args = parser.parse_args()
    run_batch(args.jobs_json)
