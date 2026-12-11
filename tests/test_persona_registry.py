"""Unit tests for Phase 4 Persona Registry."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from persona_factory.registry import PersonaProfile, load_persona, register_persona  # noqa: E402

MAYA_PATH = ROOT / "configs/personas/maya-linwood.json"


def test_maya_persona_validates_and_registers(tmp_path: Path):
    p = load_persona(MAYA_PATH)
    assert p.is_adult is True
    assert p.is_explicitly_fictional is True
    assert p.real_person_likeness is False
    assert p.synthetic_disclosure_required is True
    assert p.publication_authorized is False
    res = register_persona(p, db_path=tmp_path / "personas.sqlite3")
    assert res["status"] == "REGISTERED"


def test_registry_blocks_real_likeness_and_missing_disclosure():
    raw = json.loads(MAYA_PATH.read_text(encoding="utf-8"))
    bad1 = {**raw, "real_person_likeness": True}
    with pytest.raises(ValidationError):
        PersonaProfile.model_validate(bad1)
    bad2 = {**raw, "synthetic_disclosure_required": False}
    with pytest.raises(ValidationError):
        PersonaProfile.model_validate(bad2)
