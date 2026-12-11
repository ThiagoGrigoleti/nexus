"""Reusable Narration Engine adapter: Kokoro-82M, Chatterbox Turbo 350M, and Piper fallback.

All neural TTS dependencies and model caches live strictly in isolated D:\\nexus-tts-env\\
environments so the NEXUS .venv and C: drive remain untouched.
No unauthorized cloning of real human voices is performed.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import Any, Literal

ROOT = Path(__file__).resolve().parents[2]
PIPER_PY = ROOT / ".venv/Scripts/python.exe"
PIPER_VOICE = ROOT / "data/phase4-models/piper/en_US-kathleen-medium/en_US-kathleen-medium.onnx"

TTS_ENV_ROOT = Path(r"D:\nexus-tts-env")
KOKORO_PY = TTS_ENV_ROOT / "venv-kokoro/Scripts/python.exe"
CHATTERBOX_PY = TTS_ENV_ROOT / "venv-chatterbox/Scripts/python.exe"
TTS_HF_HOME = TTS_ENV_ROOT / "hf-cache"

EngineName = Literal["piper", "kokoro", "chatterbox_turbo"]

ENGINE_METADATA: dict[str, dict[str, str]] = {
    "piper": {
        "model_id": "en_US-kathleen-medium",
        "license": "CC0 weights (Hi-Fi TTS reader 92 CC BY 4.0 training lineage)",
        "origin": "Local Piper en_US-kathleen-medium, synthetic voice. Credit provided for base recording chain.",
        "source": "https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md",
        "attribution": "Synthetic narration via Piper Kathleen; includes training lineage from Cori Samuel (Hi-Fi TTS reader 92, CC BY 4.0).",
        "caption_credit": (
            "Synthetic narration via Piper Kathleen. Voice training lineage includes Cori Samuel "
            "(Hi-Fi TTS reader 92, CC BY 4.0: https://creativecommons.org/licenses/by/4.0/)."
        ),
        "default_voice": "en_US-kathleen-medium",
    },
    "kokoro": {
        "model_id": "hexgrad/Kokoro-82M",
        "license": "Apache-2.0",
        "origin": "Local Kokoro-82M (Apache-2.0) synthetic built-in voice; no real-person voice cloning.",
        "source": "https://huggingface.co/hexgrad/Kokoro-82M",
        "attribution": "Synthetic narration generated locally with Kokoro-82M (Apache-2.0).",
        "caption_credit": "Synthetic narration generated locally with Kokoro-82M (Apache-2.0).",
        "default_voice": "am_michael",
    },
    "chatterbox_turbo": {
        "model_id": "ResembleAI/chatterbox-turbo",
        "license": "MIT",
        "origin": "Local Chatterbox Turbo 350M (MIT) default synthetic voice; no real-person voice cloning.",
        "source": "https://github.com/resemble-ai/chatterbox",
        "attribution": "Synthetic narration generated locally with Chatterbox Turbo 350M (MIT).",
        "caption_credit": "Synthetic narration generated locally with Chatterbox Turbo 350M (MIT).",
        "default_voice": "default",
    },
}

_KOKORO_WORKER = r'''
import json, os, sys, time
from pathlib import Path
import numpy as np
import psutil
import soundfile as sf
import torch
from kokoro import KPipeline

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
device = "cuda" if torch.cuda.is_available() else "cpu"
proc = psutil.Process(os.getpid())
if device == "cuda":
    torch.cuda.reset_peak_memory_stats()

t_load0 = time.perf_counter()
pipeline = KPipeline(lang_code=cfg.get("lang_code", "a"), repo_id="hexgrad/Kokoro-82M", device=device)
load_s = time.perf_counter() - t_load0

voice = cfg.get("voice") or "am_michael"
speed = float(cfg.get("speed", 1.0))
results = []
t_gen0 = time.perf_counter()
for item in cfg["items"]:
    chunks = []
    for _, _, audio in pipeline(item["text"], voice=voice, speed=speed, split_pattern=r"\n+"):
        arr = audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio, dtype=np.float32)
        chunks.append(arr.astype(np.float32))
    full = np.concatenate(chunks) if chunks else np.zeros(2400, dtype=np.float32)
    # Trim leading/trailing near-silence while leaving natural 25ms breath pad
    peak = float(np.max(np.abs(full))) if len(full) else 0.0
    if peak > 1e-4:
        nz = np.where(np.abs(full) > peak * 0.008)[0]
        if len(nz):
            pad = int(24000 * 0.025)
            lo = max(0, int(nz[0]) - pad)
            hi = min(len(full), int(nz[-1]) + pad)
            full = full[lo:hi]
    out_path = Path(item["out"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out_path), full, 24000, subtype="PCM_16")
    results.append({"out": str(out_path), "duration": round(len(full) / 24000.0, 4), "sample_rate": 24000})

gen_s = time.perf_counter() - t_gen0
peak_ram_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
peak_vram_mb = round(torch.cuda.max_memory_allocated() / (1024 * 1024), 2) if device == "cuda" else 0.0
print(json.dumps({
    "device": device,
    "load_seconds": round(load_s, 3),
    "generate_seconds": round(gen_s, 3),
    "peak_ram_mb": peak_ram_mb,
    "peak_vram_mb": peak_vram_mb,
    "items": results,
}))
'''

_CHATTERBOX_WORKER = r'''
import json, os, sys, time
from pathlib import Path
import numpy as np
import psutil
import soundfile as sf
import torch
from chatterbox.tts_turbo import ChatterboxTurboTTS

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
device = "cuda" if torch.cuda.is_available() else "cpu"
proc = psutil.Process(os.getpid())
if device == "cuda":
    torch.cuda.reset_peak_memory_stats()

t_load0 = time.perf_counter()
model = ChatterboxTurboTTS.from_pretrained(device=device)
load_s = time.perf_counter() - t_load0

results = []
t_gen0 = time.perf_counter()
audio_prompt = cfg.get("audio_prompt_path")
for item in cfg["items"]:
    kwargs = {}
    if audio_prompt:
        kwargs["audio_prompt_path"] = audio_prompt
    wav = model.generate(item["text"], **kwargs)
    arr = wav.squeeze().detach().cpu().numpy().astype(np.float32)
    sr = int(getattr(model, "sr", getattr(model, "sample_rate", 24000)))
    out_path = Path(item["out"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out_path), arr, sr, subtype="PCM_16")
    results.append({"out": str(out_path), "duration": round(len(arr) / sr, 4), "sample_rate": sr})

gen_s = time.perf_counter() - t_gen0
peak_ram_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
peak_vram_mb = round(torch.cuda.max_memory_allocated() / (1024 * 1024), 2) if device == "cuda" else 0.0
print(json.dumps({
    "device": device,
    "load_seconds": round(load_s, 3),
    "generate_seconds": round(gen_s, 3),
    "peak_ram_mb": peak_ram_mb,
    "peak_vram_mb": peak_vram_mb,
    "items": results,
}))
'''


def _isolated_env() -> dict[str, str]:
    env = os.environ.copy()
    TTS_HF_HOME.mkdir(parents=True, exist_ok=True)
    tmp = TTS_ENV_ROOT / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    env["HF_HOME"] = str(TTS_HF_HOME)
    env["HUGGINGFACE_HUB_CACHE"] = str(TTS_HF_HOME / "hub")
    env["TORCH_HOME"] = str(TTS_ENV_ROOT / "torch-cache")
    env["TMP"] = str(tmp)
    env["TEMP"] = str(tmp)
    env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    return env


def is_engine_available(engine: str) -> bool:
    if engine == "piper":
        return PIPER_PY.exists() and PIPER_VOICE.exists()
    if engine == "kokoro":
        return KOKORO_PY.exists()
    if engine == "chatterbox_turbo":
        return CHATTERBOX_PY.exists()
    return False


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return round(wf.getnframes() / max(1, wf.getframerate()), 4)


def _run_piper(items: list[dict[str, str]]) -> dict[str, Any]:
    t0 = time.perf_counter()
    results = []
    for item in items:
        out_path = Path(item["out"])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [str(PIPER_PY), "-m", "piper", "-m", str(PIPER_VOICE), "-f", str(out_path)],
            input=item["text"] + "\n",
            text=True,
            check=True,
            timeout=45,
        )
        results.append({"out": str(out_path), "duration": _wav_duration(out_path), "sample_rate": 22050})
    elapsed = round(time.perf_counter() - t0, 3)
    return {
        "device": "cpu",
        "load_seconds": 0.0,
        "generate_seconds": elapsed,
        "peak_ram_mb": 0.0,
        "peak_vram_mb": 0.0,
        "items": results,
    }


def _run_isolated_worker(python_exe: Path, script_src: str, cfg: dict[str, Any], timeout: int = 300) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="nexus-tts-worker-") as tmp:
        tmp_dir = Path(tmp)
        worker_py = tmp_dir / "worker.py"
        cfg_json = tmp_dir / "cfg.json"
        worker_py.write_text(script_src, encoding="utf-8")
        cfg_json.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        proc = subprocess.run(
            [str(python_exe), str(worker_py), str(cfg_json)],
            env=_isolated_env(),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"TTS worker failed (rc={proc.returncode}): {proc.stderr[-800:]}")
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        for ln in reversed(lines):
            if ln.startswith("{") and ln.endswith("}"):
                return json.loads(ln)
        raise RuntimeError(f"TTS worker returned no JSON payload. stdout={proc.stdout[-400:]}")


def synthesize_batch(
    texts: list[str],
    out_dir: Path,
    engine: EngineName = "piper",
    voice: str | None = None,
    speed: float = 1.0,
    lang_code: str = "a",
    allow_fallback: bool = True,
    audio_prompt_path: str | None = None,
) -> dict[str, Any]:
    """Synthesize a list of narration lines into out_dir/line-{i}.wav with automatic Piper fallback."""
    out_dir.mkdir(parents=True, exist_ok=True)
    items = [{"text": txt, "out": str(out_dir / f"line-{i}.wav")} for i, txt in enumerate(texts)]
    requested = engine
    actual = engine
    fallback_used = False
    fallback_reason: str | None = None
    default_v = "pf_dora" if (engine == "kokoro" and lang_code == "p") else ENGINE_METADATA[engine]["default_voice"]
    resolved_voice = voice or default_v

    t0 = time.perf_counter()
    try:
        if engine == "piper":
            stats = _run_piper(items)
        elif engine == "kokoro":
            if not KOKORO_PY.exists():
                raise FileNotFoundError(f"Isolated Kokoro venv not found at {KOKORO_PY}")
            stats = _run_isolated_worker(
                KOKORO_PY,
                _KOKORO_WORKER,
                {"items": items, "voice": resolved_voice, "speed": speed, "lang_code": lang_code},
            )
        elif engine == "chatterbox_turbo":
            if not CHATTERBOX_PY.exists():
                raise FileNotFoundError(f"Isolated Chatterbox venv not found at {CHATTERBOX_PY}")
            cfg: dict[str, Any] = {"items": items}
            if audio_prompt_path:
                cfg["audio_prompt_path"] = audio_prompt_path
            stats = _run_isolated_worker(CHATTERBOX_PY, _CHATTERBOX_WORKER, cfg)
        else:
            raise ValueError(f"Unsupported narration engine: {engine}")
    except Exception as exc:
        if not allow_fallback or engine == "piper":
            raise
        actual = "piper"
        fallback_used = True
        fallback_reason = str(exc)
        resolved_voice = ENGINE_METADATA["piper"]["default_voice"]
        stats = _run_piper(items)

    meta = ENGINE_METADATA[actual]
    return {
        "requested_engine": requested,
        "actual_engine": actual,
        "voice": resolved_voice,
        "speed": speed if actual == "kokoro" else 1.0,
        "fallback_used": fallback_used,
        "fallback_reason": fallback_reason,
        "model_id": meta["model_id"],
        "license": meta["license"],
        "origin": meta["origin"],
        "source": meta["source"],
        "attribution": meta["attribution"],
        "caption_credit": meta["caption_credit"],
        "device": stats["device"],
        "load_seconds": stats["load_seconds"],
        "generate_seconds": stats["generate_seconds"],
        "elapsed_seconds": round(time.perf_counter() - t0, 3),
        "peak_ram_mb": stats["peak_ram_mb"],
        "peak_vram_mb": stats["peak_vram_mb"],
        "files": [it["out"] for it in stats["items"]],
        "durations": [it["duration"] for it in stats["items"]],
    }
