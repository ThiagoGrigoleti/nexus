"""Phase 6: Local Multimodal QA (qwen2.5vl:3b Apache-2.0 on D:) — strictly advisory, separated from deterministic QA and human approval."""
from __future__ import annotations

import base64
import io
import json
import time
import urllib.request
from pathlib import Path
from typing import Annotated, Literal

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field


class StrictVLM(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MultimodalQAReport(StrictVLM):
    composition: Annotated[str, Field(min_length=5, max_length=200)]
    legibility: Annotated[str, Field(min_length=5, max_length=200)]
    visual_coherence: Annotated[str, Field(min_length=5, max_length=200)]
    generation_artifacts: Annotated[str, Field(min_length=5, max_length=200)]
    character_continuity: Annotated[str, Field(min_length=5, max_length=200)]
    script_scene_alignment: Annotated[str, Field(min_length=5, max_length=200)]
    artificial_appearance: Annotated[str, Field(min_length=5, max_length=200)]
    suspected_defects: list[str] = Field(default_factory=list, max_length=8)
    advisory_status: Literal["ESCALATE_TO_HUMAN_REVIEW", "FLAG_FOR_REWORK"]
    auto_approve: Literal[False] = False


def evaluate_visual_artifact(
    image_path: Path,
    script_text: str,
    *,
    model: str = "qwen2.5vl:3b",
    endpoint: str = "http://127.0.0.1:11441/api/chat",
    timeout: int = 120,
) -> dict:
    """Run local VLM advisory visual inspection on a contact sheet or frame (never auto-approves)."""
    with Image.open(image_path) as raw_im:
        im = raw_im.convert("RGB")
        im.thumbnail((768, 768), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=88)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    schema = MultimodalQAReport.model_json_schema()
    prompt = (
        "Inspect this documentary contact sheet or thumbnail carefully as a strict QA reviewer.\n"
        "Answer in plain English using EXACTLY these 9 lines (one per line, concise 1 sentence each):\n"
        "COMPOSITION: ...\n"
        "LEGIBILITY: ...\n"
        "COHERENCE: ...\n"
        "ARTIFACTS: ...\n"
        "CONTINUITY: ...\n"
        "ALIGNMENT: ...\n"
        "ARTIFICIAL: ...\n"
        "DEFECTS: none OR comma-separated defects (flag snake_case text like airplane_mode_icon, clipping, overlap, or visual artifacts)\n"
        "STATUS: FLAG_FOR_REWORK or ESCALATE_TO_HUMAN_REVIEW\n"
        f"Script excerpt:\n{script_text[:500]}"
    )
    body = {
        "model": model,
        "stream": False,
        "options": {"temperature": 0.1, "num_ctx": 4096, "num_predict": 420},
        "messages": [{"role": "user", "content": prompt, "images": [b64]}],
    }
    t0 = time.perf_counter()
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    elapsed = round(time.perf_counter() - t0, 2)
    content = raw.get("message", {}).get("content", "")

    kv: dict[str, str] = {}
    for line in content.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            kv[k.strip().upper()] = v.strip()

    def _get(key: str, default: str = "Not reported by VLM") -> str:
        val = kv.get(key, default).strip()
        return val[:200] if len(val) >= 5 else f"{val} (brief)"

    raw_defects = kv.get("DEFECTS", "none")
    defects = [] if raw_defects.lower().startswith("none") else [d.strip() for d in raw_defects.split(",") if d.strip()][:8]
    status_raw = kv.get("STATUS", "").upper()
    advisory: Literal["ESCALATE_TO_HUMAN_REVIEW", "FLAG_FOR_REWORK"] = (
        "FLAG_FOR_REWORK" if ("FLAG_FOR_REWORK" in status_raw or defects) else "ESCALATE_TO_HUMAN_REVIEW"
    )
    parsed = MultimodalQAReport(
        composition=_get("COMPOSITION"),
        legibility=_get("LEGIBILITY"),
        visual_coherence=_get("COHERENCE"),
        generation_artifacts=_get("ARTIFACTS"),
        character_continuity=_get("CONTINUITY"),
        script_scene_alignment=_get("ALIGNMENT"),
        artificial_appearance=_get("ARTIFICIAL"),
        suspected_defects=defects,
        advisory_status=advisory,
        auto_approve=False,
    )
    return {
        "image": str(image_path),
        "model": model,
        "weights_license": "Apache-2.0",
        "elapsed_seconds": elapsed,
        "separated_from_deterministic_qa": True,
        "human_approval_required": True,
        "report": parsed.model_dump(),
    }
