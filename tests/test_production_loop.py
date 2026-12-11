"""Tests for Phase 5 Autonomous Production Loop (idempotency, locking, resume, retries, zero budget)."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from doc_factory.production_loop import acquire_lock, init_ops_db, release_lock, run_production_loop  # noqa: E402

EXAMPLE_BP = ROOT / "scripts/doc_factory/example_blueprint.json"


def test_production_loop_idempotent_resume_and_lock(tmp_path: Path):
    ep_dir = tmp_path / "episode-099"
    ep_dir.mkdir()
    bp_path = ep_dir / "blueprint.json"
    shutil.copy2(EXAMPLE_BP, bp_path)
    db_path = tmp_path / "ops.sqlite3"
    drive_base = tmp_path / "drive"

    calls: list[str] = []

    def stub_stage(name: str, target: Path, content: str = "ok"):
        def _fn():
            calls.append(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return _fn

    overrides = {
        "audio": stub_stage("audio", ep_dir / "mix.wav"),
        "sheet": stub_stage("sheet", ep_dir / "contact-sheet.png"),
        "render": stub_stage("render", ep_dir / "final.mp4"),
        "qa": stub_stage("qa", ep_dir / "qa.json", json.dumps({"gate_state": "READY_FOR_REVIEW", "audio": {"integrated_lufs": -16.0, "final_mix_whisper_token_similarity": 0.95}, "sha256": {"final.mp4": "abc"}})),
        "sync": stub_stage("sync", drive_base / "episode-099" / "final.mp4"),
    }

    res1 = run_production_loop(bp_path, db_path=db_path, drive_base=drive_base, stage_overrides=overrides)
    assert res1["state"] == "READY_FOR_REVIEW"
    assert res1["cost_usd"] == 0.0
    assert res1["publication_authorized"] is False
    assert len(res1["executed_stages"]) == 7

    # Second run with identical blueprint must skip all 7 valid artifacts!
    res2 = run_production_loop(bp_path, db_path=db_path, drive_base=drive_base, stage_overrides=overrides)
    assert res2["executed_stages"] == []
    assert len(res2["skipped_stages"]) == 7

    # Concurrent lock check
    conn = init_ops_db(db_path)
    assert acquire_lock(conn, "other-run") is True
    with pytest.raises(RuntimeError, match="blocked by active lock"):
        run_production_loop(bp_path, db_path=db_path, drive_base=drive_base, stage_overrides=overrides)
    release_lock(conn, "other-run")
    conn.close()
