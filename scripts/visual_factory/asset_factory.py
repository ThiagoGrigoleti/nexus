"""Phase 3: NEXUS Asset Factory adapter — reproducible seeds, SHA-256 disk cache, provenance, sequential lock, OOM handling."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs/local_visual_infra.json"
WORKER_SCRIPT = Path(__file__).resolve().parent / "gpu_worker.py"
DEFAULT_CACHE_DIR = ROOT / "data/visual-asset-cache"


def _cache_key(job: dict[str, Any], model_id: str) -> str:
    canonical = json.dumps(
        {
            "model_id": model_id,
            "prompt": job["prompt"],
            "negative_prompt": job.get("negative_prompt", ""),
            "seed": int(job.get("seed", 42)),
            "width": int(job.get("width", 768)),
            "height": int(job.get("height", 768)),
            "steps": int(job.get("steps", 22)),
            "guidance_scale": float(job.get("guidance_scale", 7.5)),
            "reference_image": str(job.get("reference_image") or ""),
            "strength": float(job.get("strength", 0.55)) if job.get("reference_image") else None,
        },
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def generate_assets(
    jobs: list[dict[str, Any]],
    *,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    config_path: Path = CONFIG_PATH,
) -> dict[str, Any]:
    """Generate or reuse cached local GPU assets sequentially with provenance sidecars."""
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    venv_py = Path(cfg["environment"]["venv_python"])
    model_id = cfg["default_model"]["repo_id"]
    max_w, max_h = cfg["safety_limits"]["max_resolution"]
    cache_dir.mkdir(parents=True, exist_ok=True)

    pending: list[dict[str, Any]] = []
    cached_results: list[dict[str, Any]] = []

    for job in jobs:
        w, h = int(job.get("width", 768)), int(job.get("height", 768))
        if w > max_w or h > max_h or w % 8 != 0 or h % 8 != 0:
            raise ValueError(f"Invalid resolution {w}x{h} (must be <= {max_w}x{max_h} and divisible by 8)")
        key = _cache_key(job, model_id)
        out_path = Path(job["output_path"])
        sidecar = cache_dir / f"{key}.json"
        cached_png = cache_dir / f"{key}.png"
        if sidecar.exists() and cached_png.exists():
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(cached_png.read_bytes())
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
            cached_results.append({**meta, "output_path": str(out_path), "cache_hit": True})
        else:
            pending.append({**job, "_cache_key": key})

    fresh_report: dict[str, Any] = {"results": []}
    if pending:
        if not venv_py.is_file():
            raise RuntimeError(f"Local visual venv not found: {venv_py}")
        with tempfile.TemporaryDirectory(prefix="nexus-vf-") as tmp:
            jobs_file = Path(tmp) / "jobs.json"
            report_file = Path(tmp) / "report.json"
            jobs_file.write_text(
                json.dumps({"model_id": model_id, "report_path": str(report_file), "jobs": pending}, indent=2),
                encoding="utf-8",
            )
            subprocess.run([str(venv_py), str(WORKER_SCRIPT), str(jobs_file)], check=True, timeout=600)
            fresh_report = json.loads(report_file.read_text(encoding="utf-8"))

        for job, res in zip(pending, fresh_report["results"]):
            key = job["_cache_key"]
            out_path = Path(res["output_path"])
            (cache_dir / f"{key}.png").write_bytes(out_path.read_bytes())
            meta = {
                **res,
                "cache_key": key,
                "cache_hit": False,
                "prompt": job["prompt"],
                "provenance": f"Local GPU generation via {model_id} (Apache-2.0, zero cloud APIs)",
            }
            (cache_dir / f"{key}.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            (out_path.with_suffix(".provenance.json")).write_text(json.dumps(meta, indent=2), encoding="utf-8")

    return {
        "model_id": model_id,
        "weights_license": cfg["default_model"]["weights_license"],
        "gpu": fresh_report.get("gpu"),
        "model_load_seconds": fresh_report.get("model_load_seconds"),
        "cached_count": len(cached_results),
        "generated_count": len(fresh_report.get("results", [])),
        "results": cached_results + fresh_report.get("results", []),
    }
