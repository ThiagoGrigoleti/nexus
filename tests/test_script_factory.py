from pathlib import Path

import pytest

from nexus.operations.media_factory.script_factory import CreativeBrief, Direction, FactPack, assemble, validate_script


PILOT = Path(__file__).resolve().parents[1] / "data/script-factory-01"


@pytest.fixture
def inputs():
    pack = FactPack.model_validate_json((PILOT / "fact-pack.json").read_bytes())
    brief = CreativeBrief.model_validate_json((PILOT / "creative-brief.json").read_bytes())
    direction = Direction(shot_list=["Show the image", "Open the browser", "Show the preview"],
                          visual_direction="Focus on the preview", sound_direction="Use subtle clicks",
                          cta=pack.allowed_ctas[0], evidence_ids=["web", "local"])
    return pack, brief, direction


def test_exact_evidence_assembly(inputs):
    pack, brief, direction = inputs
    script = assemble(*inputs)
    validate_script(pack, brief, script)
    assert [fact.evidence_id for fact in script.factual_claims] == direction.evidence_ids
    with pytest.raises(ValueError, match="differ"):
        validate_script(pack, brief, script.model_copy(update={"narration": "Images are processed on a server."}))


@pytest.mark.parametrize("changes", [
    {"evidence_ids": ["web", "unknown"]},
    {"evidence_ids": ["web", "web"]},
    {"cta": "Download on the App Store."},
    {"visual_direction": "Overlay 30% smaller"},
    {"visual_direction": "Show the subscription price"},
    {"sound_direction": "Add a testimonial"},
    {"shot_list": ["Show Android availability", "Open the browser", "Show the preview"]},
])
def test_rejects_unapproved_directions(inputs, changes):
    pack, brief, direction = inputs
    with pytest.raises(ValueError):
        assemble(pack, brief, direction.model_copy(update=changes))
