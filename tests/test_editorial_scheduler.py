"""Tests for Phase 2 Recurring Editorial Scheduler (stock cap, daily cap, resume, lock, dedup)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from doc_factory.editorial_scheduler import (  # noqa: E402
    EditorialPolicy,
    enqueue_opportunities,
    evaluate_scheduler_tick,
    init_editorial_queue,
    record_intervention,
)
from doc_factory.production_loop import acquire_lock, release_lock  # noqa: E402


def test_scheduler_stock_cap_daily_cap_and_resume(tmp_path: Path):
    db = tmp_path / "ops.sqlite3"
    drive = tmp_path / "drive"
    drive.mkdir()
    opp = tmp_path / "opportunities.json"
    opp.write_text(json.dumps({"opportunities": [{"id": "topic-a", "title": "Topic A", "original_hook": "Hook A", "references": [{"views": 100}]}]}), encoding="utf-8")

    enq = enqueue_opportunities(opp, tmp_path / "eps", db_path=db)
    assert enq["added"] == ["topic-a"]

    policy = EditorialPolicy(max_episodes_per_day=1, target_approved_stock=2)
    tick1 = evaluate_scheduler_tick(policy, db_path=db, drive_base=drive)
    assert tick1["action"] == "READY_TO_PRODUCE"
    assert tick1["opportunity_id"] == "topic-a"
    assert tick1["auto_publish"] is False

    # Lock blocks tick
    conn = init_editorial_queue(db)
    acquire_lock(conn, "active-run")
    assert evaluate_scheduler_tick(policy, db_path=db, drive_base=drive)["action"] == "LOCKED"
    release_lock(conn, "active-run")

    # Daily limit blocks tick
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    conn.execute("INSERT INTO factory_runs(run_id, episode_num, project_id, blueprint_sha256, state, checkpoint, started_at, updated_at) VALUES ('r1','012','p12','sha','READY_FOR_REVIEW','done',?,?)", (now, now))
    conn.commit()
    assert evaluate_scheduler_tick(policy, db_path=db, drive_base=drive)["action"] == "DAILY_LIMIT_REACHED"

    # Stock full pauses production
    for i in (1, 2):
        conn.execute("INSERT INTO episode_registry(episode_num, project_id, title, duration_seconds, gate_state, updated_at) VALUES (?, ?, 'T', 40, 'APPROVED', ?)", (f"0{i}", f"p{i}", now))
    conn.commit()
    assert evaluate_scheduler_tick(policy, db_path=db, drive_base=drive)["action"] == "PAUSED_STOCK_FULL"

    # Record intervention
    record_intervention("topic-a", "err", "needs review", db_path=db)
    row = conn.execute("SELECT status, intervention_note FROM editorial_queue WHERE opportunity_id='topic-a'").fetchone()
    assert row["status"] == "INTERVENTION_REQUIRED"
    conn.close()
