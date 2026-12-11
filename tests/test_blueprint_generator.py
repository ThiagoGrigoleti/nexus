"""Unit tests for Phase 1 Staged Creative Autonomy (deterministic composition & validation)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from doc_factory.blueprint_generator import (  # noqa: E402
    FactItem,
    FactPackInput,
    SceneDraft,
    StoryboardDraft,
    compose_blueprint,
)
from doc_factory.schema import SourceItem  # noqa: E402


def _sample_pack() -> FactPackInput:
    return FactPackInput(
        episode_num="098",
        topic="Why airplane mode exists.",
        scope="RF interference, cellular tower handoffs at altitude, and aviation rules.",
        footer_category="WIRELESS",
        facts=[
            FactItem(fact_id="F1", statement="Airplane mode disables cellular, Wi-Fi, and Bluetooth radios.", source_id="SRC-1"),
            FactItem(fact_id="F2", statement="Phones at altitude hit many cell towers simultaneously.", source_id="SRC-1"),
            FactItem(fact_id="F3", statement="Radio noise can interfere with cockpit audio or navigation.", source_id="SRC-2"),
            FactItem(fact_id="F4", statement="Wi-Fi and Bluetooth can often be re-enabled selectively.", source_id="SRC-2"),
        ],
        sources=[
            SourceItem(id="SRC-1", url="https://www.faa.gov/", supports="Aviation portable electronic device rules."),
            SourceItem(id="SRC-2", url="https://www.fcc.gov/", supports="Cellular network interference at altitude."),
        ],
    )


def _sample_draft(bad_evidence: bool = False) -> StoryboardDraft:
    kinds = ["dossier_card", "map_panel", "flow_diagram", "evidence_board", "split_compare", "checklist_card"]
    scenes = [
        SceneDraft(
            section_label=f"STEP {i + 1}",
            headline=f"Headline {i + 1}.",
            narration="Short clear factual narration sentence that fits easily in seven seconds.",
            bottom_note="FACTUAL SUBTITLE NOTE",
            component_kind=kinds[i],
            card_title=f"Card title {i + 1}",
            bullet_1="First verified point",
            bullet_2="Second verified point",
            bullet_3="Third verified point",
            fact_numbers=[1],
            evidence_ids=["UNKNOWN-ID"] if (bad_evidence and i == 0) else [],
        )
        for i in range(6)
    ]
    return StoryboardDraft(
        title="Why airplane mode exists.",
        caption_body="How airplane mode protects cellular towers and cockpit audio systems.",
        hashtags=["#BeyondDefault", "#Aviation", "#Wireless"],
        soundtrack_preset="investigative",
        thumbnail_top="Why airplane",
        thumbnail_bottom="mode exists.",
        thumbnail_pill="THE REAL RADIO REASON",
        scenes=scenes,
    )


def test_compose_blueprint_validates_and_rejects_ungrounded_evidence():
    pack = _sample_pack()
    bp = compose_blueprint(pack, _sample_draft(bad_evidence=False))
    assert bp.duration == 45
    assert bp.publication_authorized is False
    assert len(bp.sprites) == 6

    with pytest.raises(ValueError, match="unknown evidence_ids"):
        compose_blueprint(pack, _sample_draft(bad_evidence=True))


def test_negative_validators_reject_snake_case_leaked_ids_and_meta_echo():
    pack = _sample_pack()

    # 1. Reject snake_case in thumbnail
    d_snake = _sample_draft()
    d_snake.thumbnail_top = "wifi_signal"
    with pytest.raises(ValueError, match="snake_case"):
        compose_blueprint(pack, d_snake)

    # 2. Reject source ID leaked into narration
    d_leak = _sample_draft()
    d_leak.scenes[0].narration = "Airplane mode disables radios according to SRC-1 rules."
    with pytest.raises(ValueError, match="Provenance ID"):
        compose_blueprint(pack, d_leak)

    # 3. Reject prompt/meta echo
    d_meta = _sample_draft()
    d_meta.scenes[0].section_label = "Scene 1 Intro"
    with pytest.raises(ValueError, match="Prompt/schema metadata"):
        compose_blueprint(pack, d_meta)

    # 4. Reject non-ASCII symbol
    d_ascii = _sample_draft()
    d_ascii.scenes[0].headline = "Signal ✓ check"
    with pytest.raises(ValueError, match="non-ASCII"):
        compose_blueprint(pack, d_ascii)

