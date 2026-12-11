"""Tests for Phase 4 Quality Intelligence Gate."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from doc_factory.pipeline import compile_metadata, load_blueprint  # noqa: E402
from doc_factory.quality_gate import check_safe_area_and_clipping, evaluate_quality_gate  # noqa: E402

EXAMPLE_BP = ROOT / "scripts/doc_factory/example_blueprint.json"


def test_safe_area_passes_example_and_catches_clipping():
    bp = load_blueprint(EXAMPLE_BP)
    assert check_safe_area_and_clipping(bp) == []
    bp.scenes[0].elements[0].position = (10, 10)
    issues = check_safe_area_and_clipping(bp)
    assert any("outside safe area" in msg for msg in issues)


def test_quality_gate_ready_vs_rejected(tmp_path: Path):
    bp = load_blueprint(EXAMPLE_BP)
    compile_metadata(bp, tmp_path)
    good_metrics = {
        "resolution": [1080, 1920],
        "fps": 30,
        "duration_seconds": 30,
        "full_decode": "passed",
        "audio": {"integrated_lufs": -16.0, "true_peak_dbfs": -1.5, "final_mix_whisper_token_similarity": 0.94},
    }
    res = evaluate_quality_gate(bp, tmp_path, good_metrics)
    assert res["gate_state"] == "READY_FOR_REVIEW"
    assert res["publication_authorized"] is False

    bad_metrics = {**good_metrics, "audio": {"integrated_lufs": -16.0, "true_peak_dbfs": -0.1, "final_mix_whisper_token_similarity": 0.5}}
    res_bad = evaluate_quality_gate(bp, tmp_path, bad_metrics)
    assert res_bad["gate_state"] == "REJECTED"
    assert len(res_bad["deterministic_checks"]["blocking_issues"]) >= 2
