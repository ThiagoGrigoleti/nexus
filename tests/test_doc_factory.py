"""Selective unit tests for the NEXUS Autonomous Documentary Factory."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from doc_factory.pipeline import build_assets, compile_metadata, load_blueprint  # noqa: E402
from doc_factory.primitives import render_sprite  # noqa: E402
from doc_factory.schema import EpisodeBlueprint, SpriteSpec  # noqa: E402

EXAMPLE_BP = ROOT / "scripts/doc_factory/example_blueprint.json"


def test_example_blueprint_validates_and_compiles(tmp_path: Path):
    bp = load_blueprint(EXAMPLE_BP)
    assert bp.publication_authorized is False
    compile_metadata(bp, tmp_path)
    for name in ("manifest.json", "script.txt", "caption.txt", "sources.json", "rights.json"):
        assert (tmp_path / name).is_file()
    rights = json.loads((tmp_path / "rights.json").read_text(encoding="utf-8"))
    assert rights["publication_authorized"] is False
    build_assets(bp, tmp_path)
    assert (tmp_path / "thumbnail.png").is_file()
    with Image.open(tmp_path / "thumbnail.png") as im:
        assert im.size == (1080, 1920)


def test_schema_rejects_publication_authorized_true():
    data = json.loads(EXAMPLE_BP.read_text(encoding="utf-8"))
    data["publication_authorized"] = True
    with pytest.raises(ValidationError):
        EpisodeBlueprint.model_validate(data)


def test_schema_rejects_extra_fields_and_unknown_assets():
    data = json.loads(EXAMPLE_BP.read_text(encoding="utf-8"))
    data["eval_code"] = "import os"
    with pytest.raises(ValidationError):
        EpisodeBlueprint.model_validate(data)

    data2 = json.loads(EXAMPLE_BP.read_text(encoding="utf-8"))
    data2["scenes"][0]["elements"][2]["asset"] = "missing_sprite"
    with pytest.raises(ValidationError):
        EpisodeBlueprint.model_validate(data2)


def test_media_frame_blocks_path_traversal(tmp_path: Path):
    spec = SpriteSpec(kind="media_frame", size=(400, 300), params={"path": "../secret.png"})
    pal = {"paper": "#e9e4d5", "ink": "#1b2324", "muted": "#515b55", "accent": "#c8ff00"}
    with pytest.raises(ValueError):
        render_sprite(spec, pal, tmp_path / "out.png", tmp_path)


def test_all_procedural_component_kinds_render(tmp_path: Path):
    pal = {"paper": "#e9e4d5", "ink": "#1b2324", "muted": "#515b55", "accent": "#c8ff00"}
    cases = [
        ("split_compare", {"orientation": "vertical", "panels": [{"title": "A", "chips": ["1", {"text": "2", "accent": True}]}, {"title": "B", "lines": ["Line 1"]}]}),
        ("grid_matrix", {"header": "QR", "rows": 5, "cols": 5, "pattern": ["#####", "#...#", "#.A.#", "#...#", "#####"], "legend": [{"color": "accent", "title": "DATA"}]}),
        ("concentric_diagram", {"header": "RINGS", "rings": [{"r": 120, "color": "ink"}, {"r": 60, "color": "accent"}], "callouts": [{"title": "CORE", "sub": "DETAIL"}]}),
        ("timeline_strip", {"header": "HISTORY", "items": [{"year": "1981", "label": "3.5 IN"}, {"year": "2026", "label": "ICON", "accent": True}]}),
        ("bar_chart", {"header": "SIZE", "bars": [{"label": "RAW", "value": "36 MB", "ratio": 1.0}, {"label": "JPEG", "value": "1.2 MB", "ratio": 0.08, "accent": True}]}),
        ("torn_cutout", {"text": "SAVED", "sub": "T-01", "fill": "accent"}),
        ("tech_device", {"device": "floppy", "label": "1.44 MB"}),
        ("map_panel", {"header": "VPN", "nodes": [{"x": 180, "y": 240, "label": "YOU"}, {"x": 700, "y": 240, "label": "VPN", "color": "accent"}], "edges": [{"from": 0, "to": 1, "label": "ENCRYPTED"}]}),
        ("evidence_board", {"header": "CASE", "cards": [{"tag": "01", "title": "CLUE A", "sub": "FACT"}, {"tag": "02", "title": "CLUE B", "accent": True}]}),
    ]
    for kind, params in cases:
        out = tmp_path / f"{kind}.png"
        render_sprite(SpriteSpec(kind=kind, size=(904, 480), params=params), pal, out, tmp_path)
        assert out.is_file()
