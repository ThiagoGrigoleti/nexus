"""Regression tests reproducing exact P0 & P1 defects identified in codex-operational-audit-001.md."""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.doc_factory.distribution_loop import (
    authorize_publication,
    enqueue_for_review,
    init_distribution_tables,
    reconcile_muse_result,
)
from scripts.doc_factory.editorial_scheduler import (
    EditorialPolicy,
    enqueue_opportunities,
    evaluate_scheduler_tick,
    init_editorial_queue,
    recover_stale_claims,
)
from scripts.doc_factory.production_loop import acquire_lock, init_ops_db, run_production_loop

EXAMPLE_BP = ROOT / "scripts/doc_factory/example_blueprint.json"


def test_p0_reconciliation_rejects_unauthorized_empty_missing_id_mismatch_duplicate_and_regression(tmp_path: Path):
    db = tmp_path / "ops.sqlite3"
    enqueue_for_review("001", "tiktok", "sha-valid-001", "brief.json", db_path=db, is_fixture=True)

    # Codex repro #1: empty completed without authorization MUST fail
    with pytest.raises(ValueError, match="without valid operator authorization"):
        reconcile_muse_result("001", "tiktok", {"status": "completed"}, db_path=db)

    # Authorize explicitly
    authorize_publication(
        "001",
        "tiktok",
        operator="Thiago",
        account_handle="@beyond.default",
        final_caption="Behind the click",
        scheduled_for="2026-12-12T22:00:00Z",
        db_path=db,
    )

    # Missing sha256 MUST fail
    with pytest.raises(ValueError, match="Missing artifact sha256"):
        reconcile_muse_result("001", "tiktok", {"status": "completed", "external_post_id": "tt-123"}, db_path=db)

    # Missing external_post_id for completed MUST fail
    with pytest.raises(ValueError, match="Verifiable external_post_id is required"):
        reconcile_muse_result("001", "tiktok", {"status": "completed", "sha256": "sha-valid-001"}, db_path=db)

    # Profile/handle mismatch MUST fail
    with pytest.raises(ValueError, match="Account handle mismatch"):
        reconcile_muse_result(
            "001",
            "tiktok",
            {"status": "completed", "sha256": "sha-valid-001", "external_post_id": "tt-123", "account_handle": "@wrong.handle"},
            db_path=db,
        )

    # Differentiated states: SCHEDULED -> REPORTED -> CONFIRMED
    sch = reconcile_muse_result("001", "tiktok", {"status": "scheduled", "sha256": "sha-valid-001", "scheduled_for": "2026-12-12T22:00:00Z"}, db_path=db)
    assert sch["publication_state"] == "SCHEDULED"

    # Duplicate scheduled replay rejected
    with pytest.raises(ValueError, match="Duplicate reconciliation event"):
        reconcile_muse_result("001", "tiktok", {"status": "scheduled", "sha256": "sha-valid-001", "scheduled_for": "2026-12-12T22:00:00Z"}, db_path=db)

    rep = reconcile_muse_result("001", "tiktok", {"status": "reported", "sha256": "sha-valid-001"}, db_path=db)
    assert rep["publication_state"] == "REPORTED"

    conf = reconcile_muse_result(
        "001",
        "tiktok",
        {"status": "completed", "sha256": "sha-valid-001", "external_post_id": "7717801686877621522", "account_handle": "@beyond.default"},
        db_path=db,
    )
    assert conf["status"] == "RECONCILED"
    assert conf["publication_state"] == "CONFIRMED"

    # Codex repro #2: late 'failed' event MUST NOT regress confirmed publication to HANDED_OFF or FAILED
    with pytest.raises(ValueError, match="Cannot regress"):
        reconcile_muse_result("001", "tiktok", {"status": "failed", "sha256": "sha-valid-001"}, db_path=db)

    conn = init_distribution_tables(db)
    row = conn.execute("SELECT review_state, external_post_id FROM distribution_queue WHERE episode_num='001'").fetchone()
    assert row["review_state"] == "CONFIRMED"
    assert row["external_post_id"] == "7717801686877621522"
    conn.close()


def test_p0_production_resume_rejects_empty_qa_and_rebuilds_zeroed_mp4(tmp_path: Path):
    ep_dir = tmp_path / "episode-099"
    ep_dir.mkdir()
    bp_path = ep_dir / "blueprint.json"
    shutil.copy2(EXAMPLE_BP, bp_path)
    db_path = tmp_path / "ops.sqlite3"
    drive_base = tmp_path / "drive"

    def stub_stage(target: Path, content: str):
        def _fn():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return _fn

    # Codex repro #3: empty QA {} MUST result in REJECTED, never READY_FOR_REVIEW
    bad_qa_overrides = {
        "audio": stub_stage(ep_dir / "mix.wav", "wavdata"),
        "sheet": stub_stage(ep_dir / "contact-sheet.png", "pngdata"),
        "render": stub_stage(ep_dir / "final.mp4", "mp4data"),
        "qa": stub_stage(ep_dir / "qa.json", "{}"),
        "sync": stub_stage(drive_base / "episode-099" / "final.mp4", "mp4data"),
    }
    res_bad = run_production_loop(bp_path, db_path=db_path, drive_base=drive_base, stage_overrides=bad_qa_overrides)
    assert res_bad["state"] == "REJECTED"

    # Now run with valid QA
    valid_qa = json.dumps({"gate_state": "READY_FOR_REVIEW", "audio": {"integrated_lufs": -16.0, "final_mix_whisper_token_similarity": 0.95}, "sha256": {"final.mp4": "valid"}})
    good_overrides = {**bad_qa_overrides, "qa": stub_stage(ep_dir / "qa.json", valid_qa)}
    res_ok = run_production_loop(bp_path, db_path=db_path, drive_base=drive_base, stage_overrides=good_overrides)
    assert res_ok["state"] == "READY_FOR_REVIEW"

    # Codex repro #4: zero out final.mp4 -> resume MUST NOT skip render/qa/sync
    (ep_dir / "final.mp4").write_bytes(b"")
    res_rebuild = run_production_loop(bp_path, db_path=db_path, drive_base=drive_base, stage_overrides=good_overrides)
    assert "render" in res_rebuild["executed_stages"]
    assert "qa" in res_rebuild["executed_stages"]
    assert "sync" in res_rebuild["executed_stages"]
    assert (ep_dir / "final.mp4").stat().st_size > 0

    # Stale expired lock lease recovery
    conn = init_ops_db(db_path)
    assert acquire_lock(conn, "crashed-run", lease_seconds=-10) is True
    conn.close()
    res_reclaimed = run_production_loop(bp_path, db_path=db_path, drive_base=drive_base, stage_overrides=good_overrides)
    assert res_reclaimed["state"] == "READY_FOR_REVIEW"


def test_p1_scheduler_enforces_recurring_flag_transactional_claim_and_crash_recovery(tmp_path: Path):
    db = tmp_path / "ops.sqlite3"
    drive = tmp_path / "drive"
    drive.mkdir()
    opp = tmp_path / "opportunities.json"
    opp.write_text(json.dumps({"opportunities": [{"id": "topic-1", "title": "T1", "original_hook": "H1", "references": [{"views": 50}]}]}), encoding="utf-8")
    enqueue_opportunities(opp, tmp_path / "eps", db_path=db)

    # recurring_enabled=False MUST block recurring tick when enforce_recurring_flag=True
    pol_off = EditorialPolicy(recurring_enabled=False)
    assert evaluate_scheduler_tick(pol_off, db_path=db, drive_base=drive, enforce_recurring_flag=True)["action"] == "RECURRING_DISABLED"

    # Transactional claim prevents two workers claiming the same topic
    pol_on = EditorialPolicy(recurring_enabled=True)
    t1 = evaluate_scheduler_tick(pol_on, db_path=db, drive_base=drive, enforce_recurring_flag=True, claim_worker_id="worker-1")
    assert t1["action"] == "READY_TO_PRODUCE" and t1["claimed_by"] == "worker-1"
    t2 = evaluate_scheduler_tick(pol_on, db_path=db, drive_base=drive, enforce_recurring_flag=True, claim_worker_id="worker-2")
    assert t2["action"] == "IDLE_EMPTY_QUEUE"

    # Simulate stale claim after crash -> recover_stale_claims requeues it
    conn = init_editorial_queue(db)
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    conn.execute("UPDATE editorial_queue SET claimed_at=? WHERE opportunity_id='topic-1'", (old_ts,))
    conn.commit()
    conn.close()

    rec = recover_stale_claims(max_age_seconds=1800, db_path=db)
    assert rec["requeued"] == 1
    t3 = evaluate_scheduler_tick(pol_on, db_path=db, drive_base=drive, enforce_recurring_flag=True, claim_worker_id="worker-3")
    assert t3["action"] == "READY_TO_PRODUCE" and t3["opportunity_id"] == "topic-1"
