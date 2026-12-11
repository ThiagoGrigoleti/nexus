# NEXUS — Persona Factory: Local Research & Licensing Audit

Hardware audited on `2026-12-10`:
- **GPU:** NVIDIA GeForce RTX 4060 Ti (8,188 MiB VRAM; ~6,603 MiB free at idle)
- **CPU / RAM:** Ryzen 5 5600 / 16 GB RAM
- **Disk:** `C:\` 9.1 GB free (**do not store models on C:**), `D:\` 239 GB free (**mandatory model root**)
- **Current Python state:** System Python has `torch 2.9.0+cpu` (`CUDA: False`); `.venv` has no `torch`; `ComfyUI` is not installed yet.

## 1. Component & Licensing Audit (Code vs Weights)

| Component | Role | Code License | Weights / Sub-Dependency License | Commercial Use? | 8 GB VRAM (Windows) | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| **ComfyUI** | Local node orchestrator | GPL-3.0 | N/A (outputs not GPL) | **YES** | **YES** (`--lowvram`/`--medvram`) | Recommended orchestrator on `D:\`. |
| **SDXL 1.0 Base** | Photoreal / stylized image gen | MIT (diffusers) | CreativeML Open RAIL++-M | **YES** (respect RAIL terms) | **YES** (~6–7 GB FP16, ~4–7s/img) | Strongest 8 GB VRAM commercial baseline. |
| **FLUX.1-schnell** | Fast 4-step image gen | Apache 2.0 | Apache 2.0 | **YES** | **YES** (NF4/GGUF quantized, ~10–18s) | Cleanest commercial license. |
| **FLUX.1-dev** | High-quality image gen | Apache 2.0 | FLUX.1-dev Non-Commercial | **NO** | Marginal | **Rejected** for commercial personas. |
| **IP-Adapter (CLIP-ViT-H)** | Style / reference consistency | Apache 2.0 | Apache 2.0 (CLIP-based) | **YES** | **YES** (+1–1.5 GB) | Safe commercial reference conditioning. |
| **IP-Adapter-FaceID / InstantID / PuLID** | Strict face identity lock | Apache 2.0 / MIT | Uses **InsightFace** (`buffalo_l` / `antelopev2`, **Non-Commercial**) | **NO** | YES | **Rejected** due to InsightFace non-commercial weights. |
| **Synthetic LoRA (SDXL / FLUX-schnell)** | Persistent character identity | Apache 2.0 (Kohya/diffusers) | Owned derivative weights | **YES** | Train via FP16/QLoRA (~7–8 GB) | Best long-term commercial identity lock. |
| **MuseTalk** | Audio-driven lip sync | MIT | MIT weights (check Whisper MIT, SD-VAE RAIL, DWPose/FaceParsing) | **YES** (audit sub-weights) | **YES** (`--use_float16`, ~4–5 GB) | Best local commercial lip-sync option for 8 GB. |
| **LivePortrait** | Video-driven facial animation | MIT | MIT weights, **but default detector is InsightFace (Non-Commercial)** | **CONDITIONAL** | **YES** (4–6 GB FP16) | Commercial **only** if InsightFace is replaced by MediaPipe. |
| **Wav2Lip / SadTalker** | Legacy lip sync | MIT / Apache | Non-commercial weights / Basel Face Model restriction | **NO** | YES | **Rejected** for commercial use. |

## 2. Recommended Commercial-Safe Local Stack (Install on `D:\`)
1. **Image Generation:** `ComfyUI` + `SDXL 1.0 Base` (or `FLUX.1-schnell` NF4/GGUF) + `IP-Adapter (CLIP)` / owned synthetic LoRA.
2. **Lip Sync:** `MuseTalk` (`--use_float16`) with full sub-dependency license verification.
3. **Voice:** Existing local `Piper` (`en_US-kathleen-medium`, CC BY 4.0 training lineage attribution) or commercially licensed local voice.
4. **Installation Target:** Dedicated venv + model cache strictly on `D:\nexus-persona-factory\` (~15 GB needed for PyTorch CUDA 12.x + SDXL + MuseTalk).

## 3. Current Photoreal Diffusion Blocker
- Photorealistic SDXL/FLUX + MuseTalk inference is **not yet installed** (`torch` is CPU-only, `C:\` has only 9.1 GB free, and heavy 15 GB downloads were intentionally deferred per sprint guardrails).
- Phase 5 therefore demonstrates the **complete Persona Factory pipeline** using a **100% original, commercially clean stylized 2D synthetic persona** with audio-reactive lip-sync + real Squoosh capture, while keeping the photoreal diffusion slot ready for `D:\` installation.
