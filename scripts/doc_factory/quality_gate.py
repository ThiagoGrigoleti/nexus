"""Phase 4: Quality Intelligence Gate — deterministic technical/layout/audio/rights checks, separated from multimodal & human approval."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Literal

import numpy as np
from PIL import Image

from .creative_intelligence import analyze_blueprint_editorial
from .schema import EpisodeBlueprint

GateState = Literal["READY_FOR_REVIEW", "REJECTED", "APPROVED"]

SAFE_X_MIN = 55
SAFE_X_MAX = 1025
SAFE_Y_MIN = 184
SAFE_Y_MAX = 1525


def check_safe_area_and_clipping(bp: EpisodeBlueprint) -> list[str]:
    issues: list[str] = []
    for s_idx, sc in enumerate(bp.scenes, start=1):
        for e_idx, el in enumerate(sc.elements, start=1):
            x, y = el.position
            w, h = el.size
            if el.type == "text":
                if x < SAFE_X_MIN or x + w > SAFE_X_MAX:
                    issues.append(f"Scene {s_idx} text #{e_idx} horizontal bounds [{x},{x + w}] outside safe area [{SAFE_X_MIN},{SAFE_X_MAX}].")
                if y < SAFE_Y_MIN or y + h > SAFE_Y_MAX:
                    issues.append(f"Scene {s_idx} text #{e_idx} vertical bounds [{y},{y + h}] outside safe area [{SAFE_Y_MIN},{SAFE_Y_MAX}].")
            if x < 0 or y < 0 or x + w > bp.resolution[0] + 40 or y + h > bp.resolution[1]:
                issues.append(f"Scene {s_idx} element #{e_idx} ({el.type}) clips outside frame.")
    return issues


def check_blank_frames(mp4_path: Path, sample_times: list[float]) -> dict[str, Any]:
    """Decode sampled frames from rendered MP4 and verify none are blank/flat."""
    blank_times: list[float] = []
    stds: list[float] = []
    with tempfile.TemporaryDirectory(prefix="nexus-qframe-") as tmp:
        for i, t in enumerate(sample_times):
            out = Path(tmp) / f"f{i}.png"
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(mp4_path), "-frames:v", "1", str(out)],
                check=True,
                timeout=30,
            )
            if not out.exists():
                blank_times.append(t)
                continue
            with Image.open(out) as im:
                std = float(np.asarray(im.convert("L"), dtype=np.float32).std())
                stds.append(round(std, 2))
                if std < 4.5:
                    blank_times.append(t)
    return {"sampled": len(sample_times), "min_luma_std": min(stds) if stds else 0.0, "blank_times": blank_times}


def check_awkward_pauses(mp4_path: Path, max_silence_seconds: float = 3.2) -> dict[str, Any]:
    """Detect long mid-video silence gaps via FFmpeg silencedetect."""
    proc = subprocess.run(
        ["ffmpeg", "-i", str(mp4_path), "-af", "silencedetect=noise=-42dB:d=1.5", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
        timeout=45,
    )
    durations = [float(m) for m in re.findall(r"silence_duration:\s+(\d+(?:\.\d+)?)", proc.stderr)]
    long_gaps = [round(d, 2) for d in durations if d > max_silence_seconds]
    return {"max_gap_seconds": round(max(durations), 2) if durations else 0.0, "awkward_gaps": long_gaps}


def evaluate_quality_gate(
    bp: EpisodeBlueprint,
    ep_dir: Path,
    qa_metrics: dict[str, Any],
    episodes_root: Path | None = None,
) -> dict[str, Any]:
    """Run full Quality Intelligence Gate; returns READY_FOR_REVIEW or REJECTED (never auto-APPROVED)."""
    blocking: list[str] = []
    warnings: list[str] = []

    mp4_path = ep_dir / "final.mp4"
    # 1. Technical stream & duration checks
    if qa_metrics.get("resolution") != [1080, 1920]:
        blocking.append(f"Invalid resolution: {qa_metrics.get('resolution')}")
    if qa_metrics.get("fps") not in (24, 30):
        blocking.append(f"Invalid fps: {qa_metrics.get('fps')}")
    if qa_metrics.get("full_decode") != "passed":
        blocking.append("Full FFmpeg decode failed.")
    dur = qa_metrics.get("duration_seconds", 0)
    if not (10 <= dur <= 45):
        blocking.append(f"Duration {dur}s outside 10-45s target.")

    # 2. Audio loudness, clipping & pause checks
    audio = qa_metrics.get("audio", {})
    peak = audio.get("true_peak_dbfs")
    lufs = audio.get("integrated_lufs")
    asr = audio.get("final_mix_whisper_token_similarity", 0.0)
    if peak is not None and peak > -0.8:
        blocking.append(f"Audio true peak {peak} dBFS risks clipping (> -0.8 dBFS).")
    if lufs is not None and not (-22.0 <= lufs <= -13.5):
        warnings.append(f"Integrated loudness {lufs} LUFS outside mobile/editorial band [-22, -13.5].")
    if asr is not None and asr < 0.78:
        blocking.append(f"Final-mix Whisper ASR token similarity too low ({asr} < 0.78).")

    pause_check = check_awkward_pauses(mp4_path) if mp4_path.exists() else {"max_gap_seconds": 0.0, "awkward_gaps": []}
    if pause_check["awkward_gaps"]:
        warnings.append(f"Detected long silence gaps (>3.2s): {pause_check['awkward_gaps']}")

    # 3. Blank frames check
    sample_times = [round(sc.start + sc.duration * 0.5, 2) for sc in bp.scenes]
    blank_check = check_blank_frames(mp4_path, sample_times) if mp4_path.exists() else {"sampled": 0, "min_luma_std": 0.0, "blank_times": []}
    if blank_check["blank_times"]:
        blocking.append(f"Blank/flat frames detected at {blank_check['blank_times']}s.")

    # 4. Safe area & layout clipping
    safe_issues = check_safe_area_and_clipping(bp)
    blocking.extend(safe_issues)

    # 5. Editorial repetition, pacing & evidence check
    editorial = analyze_blueprint_editorial(bp, episodes_root=episodes_root)
    if editorial["status"] != "PASS":
        blocking.extend(editorial["issues"])
    warnings.extend(editorial["warnings"])

    # 6. Rights confirmation check
    rights_file = ep_dir / "rights.json"
    if not rights_file.exists():
        blocking.append("Missing rights.json.")
    else:
        rights = json.loads(rights_file.read_text(encoding="utf-8"))
        if rights.get("publication_authorized") is not False:
            blocking.append("rights.json must keep publication_authorized=false before operator approval.")
        if not rights.get("items"):
            blocking.append("rights.json contains no asset provenance items.")

    gate_state: GateState = "READY_FOR_REVIEW" if not blocking else "REJECTED"
    return {
        "gate_state": gate_state,
        "human_approval_state": "PENDING_OPERATOR_REVIEW",
        "publication_authorized": False,
        "deterministic_checks": {
            "blocking_issues": blocking,
            "warnings": warnings,
            "blank_frames": blank_check,
            "pauses": pause_check,
            "safe_area_issues": safe_issues,
            "visual_diversity_ratio": editorial["visual_diversity_ratio"],
        },
        "multimodal_review": {
            "status": "not_run_no_homologated_free_vlm",
            "note": "Deterministic technical metrics pass/fail technical health only and do not prove artistic quality.",
        },
    }
