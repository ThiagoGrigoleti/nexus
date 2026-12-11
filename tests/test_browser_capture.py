"""Unit tests for Phase 3 Browser Capture Engine (offline deterministic checks)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from doc_factory.browser_capture import (  # noqa: E402
    add_callout_overlay,
    frames_to_footage,
    generate_original_test_photo,
)


def test_generate_test_photo_and_footage_export(tmp_path: Path):
    f1 = tmp_path / "f1.png"
    f2 = tmp_path / "f2.png"
    info = generate_original_test_photo(f1, width=320, height=240)
    assert info["bytes"] > 1000
    generate_original_test_photo(f2, width=320, height=240)
    add_callout_overlay(f2, "TEST OVERLAY", box=(10, 10, 120, 80))
    mp4 = frames_to_footage([f1, f2], tmp_path / "clip.mp4", fps=30, seconds_per_frame=0.5)
    assert mp4.is_file() and mp4.stat().st_size > 1000
