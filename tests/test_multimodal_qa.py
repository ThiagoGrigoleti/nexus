"""Unit tests for Phase 6 Multimodal QA schema guardrails."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from visual_factory.multimodal_qa import MultimodalQAReport  # noqa: E402


def test_multimodal_qa_never_allows_auto_approve():
    valid = MultimodalQAReport(
        composition="Balanced vertical layout",
        legibility="Crisp readable headlines",
        visual_coherence="Consistent warm paper palette",
        generation_artifacts="None observed",
        character_continuity="N/A - graphic documentary",
        script_scene_alignment="Scenes match narration",
        artificial_appearance="Clean editorial look",
        suspected_defects=[],
        advisory_status="ESCALATE_TO_HUMAN_REVIEW",
    )
    assert valid.auto_approve is False

    with pytest.raises(ValidationError):
        MultimodalQAReport(**{**valid.model_dump(), "auto_approve": True})
