"""Tests for Phase 2 Creative Intelligence (topic selection, deduplication, pacing, diversity, gateway probe)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from doc_factory.creative_intelligence import (  # noqa: E402
    analyze_blueprint_editorial,
    probe_local_gateway,
    select_topic,
)
from doc_factory.pipeline import load_blueprint  # noqa: E402

EXAMPLE_BP = ROOT / "scripts/doc_factory/example_blueprint.json"


def test_select_topic_deduplicates_existing(tmp_path: Path):
    opp = tmp_path / "opportunities.json"
    opp.write_text(json.dumps({
        "opportunities": [
            {"id": "packet-first", "title": "Packet route", "original_hook": "Click a link", "references": [{"views": 200000}]},
            {"id": "one-tab-tool", "title": "Shrink huge attachment", "original_hook": "Attachment won't fit", "references": [{"views": 150000}]},
        ]
    }), encoding="utf-8")
    eps = tmp_path / "episodes"
    ep1 = eps / "episode-001"
    ep1.mkdir(parents=True)
    (ep1 / "sources.json").write_text(json.dumps({"title": "What happens when you click a link?", "trend_reference": "opportunities.json#packet-first"}), encoding="utf-8")

    res = select_topic(opp, eps)
    assert res["selected"]["id"] == "one-tab-tool"
    assert len(res["skipped_duplicates"]) == 1
    assert res["skipped_duplicates"][0]["id"] == "packet-first"


def test_editorial_analysis_passes_example_blueprint():
    bp = load_blueprint(EXAMPLE_BP)
    report = analyze_blueprint_editorial(bp)
    assert report["status"] == "PASS"
    assert report["visual_diversity_ratio"] == 1.0


def test_local_gateway_probe_handles_unreachable_port():
    res = probe_local_gateway("http://127.0.0.1:19999/api/tags", timeout=0.4)
    assert res["available"] is False
    assert res["mode"] == "manual_declarative_fallback"
