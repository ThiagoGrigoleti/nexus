"""Phase 4: Generate 5-context photorealistic Maya Linwood identity set using local Apache-2.0 SSD-1B (zero InsightFace)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from visual_factory.asset_factory import generate_assets  # noqa: E402

BASE_DESC = "29yo woman, dark espresso bob hair, thin round dark glasses, sage blazer over cream shirt, realistic skin, editorial photo, 50mm"
NEG = "cartoon, 3d render, plastic skin, blurry, deformed face, extra fingers, watermark, text, logo"


def run_maya_identity_set(out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    frontal = out_dir / "01-frontal.png"

    # Step 1: Base frontal portrait (<55 CLIP tokens — zero truncation)
    r1 = generate_assets([
        {
            "id": "maya_frontal",
            "output_path": str(frontal),
            "prompt": f"frontal head-and-shoulders studio portrait of {BASE_DESC}, warm neutral studio backdrop, soft lighting",
            "negative_prompt": NEG,
            "seed": 4101,
            "width": 768,
            "height": 768,
            "steps": 24,
        }
    ])

    # Step 2: 4 distinct angles & environments (context placed FIRST, <60 CLIP tokens, higher strength for real pose/scene change)
    r2 = generate_assets([
        {
            "id": "maya_three_quarter",
            "output_path": str(out_dir / "02-three-quarter.png"),
            "prompt": f"three-quarter side-angle portrait looking slightly right of {BASE_DESC}, warm sunlit indoor wall, soft shadows",
            "negative_prompt": NEG,
            "seed": 4101,
            "width": 768,
            "height": 768,
            "steps": 24,
        },
        {
            "id": "maya_office",
            "output_path": str(out_dir / "03-office.png"),
            "prompt": f"modern tech office desk scene with computer monitor behind {BASE_DESC}, seated at oak desk, daylight",
            "negative_prompt": NEG,
            "seed": 4101,
            "width": 768,
            "height": 768,
            "steps": 24,
        },
        {
            "id": "maya_everyday",
            "output_path": str(out_dir / "04-everyday.png"),
            "prompt": f"sunlit coffee shop table with ceramic mug and plants behind {BASE_DESC}, candid everyday lifestyle shot",
            "negative_prompt": NEG,
            "seed": 4101,
            "width": 768,
            "height": 768,
            "steps": 24,
        },
        {
            "id": "maya_product_demo",
            "output_path": str(out_dir / "05-product-demo.png"),
            "prompt": f"medium shot pointing at an open silver laptop on a studio table, {BASE_DESC}, tech review presenter",
            "negative_prompt": NEG,
            "seed": 4101,
            "width": 768,
            "height": 768,
            "steps": 24,
        },
    ])

    summary = {
        "persona_id": "persona-maya-001",
        "model_id": "segmind/SSD-1B",
        "weights_license": "Apache-2.0",
        "insightface_used": False,
        "base_generation": r1,
        "contextual_generations": r2,
    }
    (out_dir / "generation-report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(run_maya_identity_set(ROOT / "data/persona-factory/maya-photoreal"), indent=2))
