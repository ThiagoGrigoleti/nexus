"""Unit tests for Phase 3 Asset Factory (cache keys, resolution limits, cache hits)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from visual_factory.asset_factory import _cache_key, generate_assets  # noqa: E402


def test_cache_key_deterministic_and_resolution_guard(tmp_path: Path):
    job = {"prompt": "matte router", "seed": 11, "width": 768, "height": 768, "output_path": str(tmp_path / "a.png")}
    assert _cache_key(job, "segmind/SSD-1B") == _cache_key(job, "segmind/SSD-1B")

    bad_job = {**job, "width": 2048}
    with pytest.raises(ValueError, match="Invalid resolution"):
        generate_assets([bad_job], cache_dir=tmp_path / "cache")


def test_asset_factory_uses_disk_cache_without_gpu(tmp_path: Path):
    cache = tmp_path / "cache"
    cache.mkdir()
    out = tmp_path / "out.png"
    job = {"prompt": "test object", "seed": 7, "width": 512, "height": 512, "output_path": str(out)}
    key = _cache_key(job, "segmind/SSD-1B")
    (cache / f"{key}.png").write_bytes(b"PNGDATA")
    (cache / f"{key}.json").write_text(json.dumps({"sha256": "abc", "model_id": "segmind/SSD-1B"}), encoding="utf-8")

    res = generate_assets([job], cache_dir=cache)
    assert res["cached_count"] == 1
    assert res["generated_count"] == 0
    assert out.read_bytes() == b"PNGDATA"
