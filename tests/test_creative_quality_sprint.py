"""Unit tests for Creative Quality Sprint: narration engine adapter, cinematic compositor, kinetic captions, and SFX."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.doc_factory import narration_engine as ne
from scripts.doc_factory.schema import EpisodeBlueprint
from scripts import procedural_editorial as pe


def test_narration_engine_metadata_and_fallback(monkeypatch, tmp_path):
    assert ne.ENGINE_METADATA["kokoro"]["license"] == "Apache-2.0"
    assert ne.ENGINE_METADATA["chatterbox_turbo"]["license"] == "MIT"
    assert ne.is_engine_available("piper")

    # Simulate missing Kokoro venv and verify graceful fallback to Piper
    called = {}

    def fake_piper(items):
        called["count"] = len(items)
        out = []
        for it in items:
            Path(it["out"]).write_bytes(b"RIFF")
            out.append({"out": it["out"], "duration": 1.2, "sample_rate": 22050})
        return {"device": "cpu", "load_seconds": 0.0, "generate_seconds": 0.1, "peak_ram_mb": 0.0, "peak_vram_mb": 0.0, "items": out}

    monkeypatch.setattr(ne, "KOKORO_PY", tmp_path / "missing-python.exe")
    monkeypatch.setattr(ne, "_run_piper", fake_piper)

    res = ne.synthesize_batch(["Hello world."], tmp_path / "out", engine="kokoro", voice="am_michael", allow_fallback=True)
    assert res["requested_engine"] == "kokoro"
    assert res["actual_engine"] == "piper"
    assert res["fallback_used"] is True
    assert called["count"] == 1


def test_kinetic_caption_chunking_respects_punctuation():
    authored = ["You", "click", "a", "link.", "A", "page", "appears."]
    words = [{"start": i * 0.3, "end": (i + 1) * 0.3} for i in range(len(authored))]
    chunks = pe._chunk_words_smart(authored, words, line_start=1.0, timing="whisper", kinetic=True)
    assert len(chunks) == 2
    assert chunks[0]["text"] == "You click a link."
    assert chunks[1]["text"] == "A page appears."
    assert len(chunks[0]["words"]) == 4
    assert chunks[0]["words"][0]["start"] == 1.0


def test_all_procedural_sfx_generate_valid_waveforms():
    rng = np.random.default_rng(7)
    for fx in ("tick", "swipe", "stamp", "whoosh", "thump", "shutter", "chime", "riser"):
        sig = pe._synth_sfx(fx, 48000, rng)
        assert len(sig) > 1000
        assert np.isfinite(sig).all()
        assert float(np.max(np.abs(sig))) > 0.01


def test_compositor_renders_cinematic_themes_parallax_transitions_and_kinetic_captions(tmp_path):
    # Create a tiny local PNG sprite
    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    Image.new("RGBA", (300, 200), (200, 255, 0, 255)).save(assets_dir / "card.png")

    manifest_dict = {
        "project_id": "test-cinematic-render",
        "duration": 6,
        "fps": 24,
        "resolution": [1080, 1920],
        "palette": {"paper": "#e9e4d5", "ink": "#1b2324", "muted": "#515b55", "accent": "#c8ff00"},
        "footer": "FIELD NOTES  /  TEST",
        "progress_bar": True,
        "grain_animated": True,
        "narration_config": {"engine": "piper", "caption_style": "kinetic"},
        "assets": {"card": {"kind": "image", "path": "assets/card.png", "rights": "original"}},
        "scenes": [
            {
                "start": 0.0,
                "duration": 3.0,
                "theme": "dark_editorial",
                "chrome": "minimal",
                "chapter": "01 / HOOK",
                "camera": 0.06,
                "camera_pan": [18, -10],
                "camera_focus": [0.5, 0.45],
                "camera_ease": "ease_out",
                "vignette": 0.25,
                "transition": "cut",
                "elements": [
                    {"type": "text", "position": [88, 240], "size": [900, 88], "text": "Behind the click.", "color": "paper", "face": "serif", "animation": "rise", "easing": "ease_out", "depth": 0.8},
                    {"type": "sprite", "asset": "card", "position": [140, 560], "size": [800, 480], "animation": "pop", "shadow": True, "rotation": -1.5, "depth": 1.2},
                    {"type": "text", "position": [88, 1200], "size": [900, 32], "text": "DNS -> TLS -> HTML", "color": "accent", "face": "mono", "animation": "typewriter", "depth": 1.0},
                ],
            },
            {
                "start": 3.0,
                "duration": 3.0,
                "theme": "spotlight",
                "chrome": "minimal",
                "chapter": "02 / ROUTE",
                "camera": 0.05,
                "transition": "push_left",
                "vignette": 0.18,
                "elements": [
                    {"type": "sprite", "asset": "card", "position": [140, 560], "size": [800, 480], "animation": "wipe_x", "easing": "expo_out", "depth": 1.1},
                ],
            },
        ],
        "narration": [{"start": 0.2, "text": "You click a link."}],
        "audio": [{"at": 0.1, "effect": "thump"}, {"at": 3.0, "effect": "whoosh"}],
        "evidence_ids": ["TEST-1"],
    }
    manifest = pe.Manifest.model_validate(manifest_dict)
    captions = [
        {
            "start": 0.2,
            "end": 2.0,
            "text": "You click a link.",
            "words": [
                {"text": "You", "start": 0.2, "end": 0.5},
                {"text": "click", "start": 0.5, "end": 0.9},
                {"text": "a", "start": 0.9, "end": 1.1},
                {"text": "link.", "start": 1.1, "end": 1.7},
            ],
            "timing": "whisper",
        }
    ]
    with tempfile.TemporaryDirectory() as work:
        comp = pe.Compositor(manifest, tmp_path, Path(work))
        f1 = comp.frame(0.7, captions)
        f2 = comp.frame(3.18, captions)  # mid push_left transition
        assert f1.size == (1080, 1920)
        assert f2.size == (1080, 1920)
        assert float(np.asarray(f1.convert("L"), dtype=np.float32).std()) > 10.0
        assert float(np.asarray(f2.convert("L"), dtype=np.float32).std()) > 10.0
