"""Phase 2: Recurring Editorial Production Controller — queue, stock cap (7 approved), daily cap (1/day), resume, and intervention log."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .creative_intelligence import probe_local_gateway, select_topic
from .production_loop import DEFAULT_DB, init_ops_db


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today_prefix() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class EditorialPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_episodes_per_day: int = Field(default=1, ge=1, le=5)
    target_approved_stock: int = Field(default=7, ge=1, le=30)
    recurring_enabled: bool = False
    auto_publish: Literal[False] = False


def init_editorial_queue(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    conn = init_ops_db(db_path)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS editorial_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            opportunity_id TEXT UNIQUE NOT NULL,
            topic TEXT NOT NULL,
            episode_num TEXT,
            blueprint_path TEXT,
            status TEXT NOT NULL DEFAULT 'QUEUED',
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 3,
            claimed_by TEXT,
            claimed_at TEXT,
            last_error TEXT,
            intervention_note TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(editorial_queue)").fetchall()}
    for col_def in ("max_attempts INTEGER NOT NULL DEFAULT 3", "claimed_by TEXT", "claimed_at TEXT"):
        col_name = col_def.split()[0]
        if col_name not in cols:
            conn.execute(f"ALTER TABLE editorial_queue ADD COLUMN {col_def}")
    conn.commit()
    return conn


def enqueue_opportunities(
    opportunities_path: Path,
    episodes_root: Path,
    *,
    db_path: Path = DEFAULT_DB,
) -> dict[str, Any]:
    """Import non-duplicate Trend Radar opportunities into the editorial queue."""
    selection = select_topic(opportunities_path, episodes_root)
    conn = init_editorial_queue(db_path)
    added: list[str] = []
    try:
        for cand in selection["candidates"]:
            try:
                conn.execute(
                    """INSERT INTO editorial_queue(opportunity_id, topic, status, created_at, updated_at)
                       VALUES (?, ?, 'QUEUED', ?, ?)""",
                    (cand["id"], cand["original_hook"] or cand["title"], _now(), _now()),
                )
                added.append(cand["id"])
            except sqlite3.IntegrityError:
                pass
        conn.commit()
    finally:
        conn.close()
    return {"added": added, "skipped_duplicates": len(selection["skipped_duplicates"])}


def record_intervention(opportunity_id: str, error: str, note: str, *, db_path: Path = DEFAULT_DB) -> None:
    conn = init_editorial_queue(db_path)
    try:
        conn.execute(
            """UPDATE editorial_queue
               SET status='INTERVENTION_REQUIRED', attempts=attempts+1, last_error=?, intervention_note=?, updated_at=?
               WHERE opportunity_id=?""",
            (error, note, _now(), opportunity_id),
        )
        conn.commit()
    finally:
        conn.close()


def evaluate_scheduler_tick(
    policy: EditorialPolicy,
    *,
    db_path: Path = DEFAULT_DB,
    drive_base: Path = Path(r"G:\Meu Drive\NEXUS_EXCHANGE\artifacts\beyond-default"),
    ollama_url: str = "http://127.0.0.1:11440/api/tags",
    require_ollama: bool = False,
    enforce_recurring_flag: bool = False,
    claim_worker_id: str | None = None,
) -> dict[str, Any]:
    """Deterministic scheduling decision for one recurring editorial tick (never auto-publishes).

    When enforce_recurring_flag=True, respects policy.recurring_enabled (returns RECURRING_DISABLED if False).
    When claim_worker_id is provided, transactionally claims the selected QUEUED item to prevent double execution.
    """
    conn = init_editorial_queue(db_path)
    try:
        if enforce_recurring_flag and not policy.recurring_enabled:
            return {"action": "RECURRING_DISABLED", "recurring_enabled": False, "auto_publish": False}

        # 1. Concurrency lock check (ignoring expired stale locks)
        now_iso = _now()
        lock = conn.execute(
            "SELECT owner_run_id FROM factory_locks WHERE lock_name='production_loop' AND (expires_at IS NULL OR expires_at >= ?)",
            (now_iso,),
        ).fetchone()
        if lock:
            return {"action": "LOCKED", "owner_run_id": lock["owner_run_id"], "auto_publish": False}

        # 2. Approved stock check (pause when stock >= target_approved_stock)
        approved_stock = conn.execute(
            "SELECT COUNT(*) FROM episode_registry WHERE gate_state='APPROVED'"
        ).fetchone()[0]
        if approved_stock >= policy.target_approved_stock:
            return {
                "action": "PAUSED_STOCK_FULL",
                "approved_stock": approved_stock,
                "target_approved_stock": policy.target_approved_stock,
                "auto_publish": False,
            }

        # 3. Daily cap check (default 1 episode/day)
        today = _today_prefix()
        produced_today = conn.execute(
            "SELECT COUNT(*) FROM factory_runs WHERE started_at LIKE ? AND state IN ('READY_FOR_REVIEW','APPROVED','RUNNING')",
            (f"{today}%",),
        ).fetchone()[0]
        if produced_today >= policy.max_episodes_per_day:
            return {
                "action": "DAILY_LIMIT_REACHED",
                "produced_today": produced_today,
                "max_episodes_per_day": policy.max_episodes_per_day,
                "auto_publish": False,
            }

        # 4. Service readiness check
        if not drive_base.exists():
            return {"action": "INTERVENTION_REQUIRED", "reason": f"Drive path unavailable: {drive_base}", "auto_publish": False}
        if require_ollama:
            gw = probe_local_gateway(ollama_url, timeout=1.0)
            if not gw["available"]:
                return {"action": "INTERVENTION_REQUIRED", "reason": gw.get("blocker", "Ollama unavailable"), "auto_publish": False}

        # 5. Resume interrupted RUNNING job first
        interrupted = conn.execute(
            "SELECT run_id, episode_num, checkpoint FROM factory_runs WHERE state='RUNNING' ORDER BY updated_at ASC LIMIT 1"
        ).fetchone()
        if interrupted:
            return {
                "action": "RESUME_INTERRUPTED",
                "run_id": interrupted["run_id"],
                "episode_num": interrupted["episode_num"],
                "checkpoint": interrupted["checkpoint"],
                "auto_publish": False,
            }

        # 6. Pick next QUEUED opportunity (respecting max_attempts; transactional claim if claim_worker_id set)
        if claim_worker_id:
            conn.execute("BEGIN IMMEDIATE")
        next_item = conn.execute(
            "SELECT id, opportunity_id, topic, blueprint_path, attempts, max_attempts FROM editorial_queue WHERE status='QUEUED' AND attempts < max_attempts ORDER BY id ASC LIMIT 1"
        ).fetchone()
        if not next_item:
            if claim_worker_id:
                conn.rollback()
            return {"action": "IDLE_EMPTY_QUEUE", "approved_stock": approved_stock, "auto_publish": False}

        if claim_worker_id:
            conn.execute(
                "UPDATE editorial_queue SET status='CLAIMED', claimed_by=?, claimed_at=?, attempts=attempts+1, updated_at=? WHERE id=? AND status='QUEUED'",
                (claim_worker_id, now_iso, now_iso, next_item["id"]),
            )
            conn.commit()

        return {
            "action": "READY_TO_PRODUCE",
            "queue_id": next_item["id"],
            "opportunity_id": next_item["opportunity_id"],
            "topic": next_item["topic"],
            "blueprint_path": next_item["blueprint_path"],
            "claimed_by": claim_worker_id,
            "approved_stock": approved_stock,
            "produced_today": produced_today,
            "auto_publish": False,
        }
    finally:
        conn.close()


def recover_stale_claims(max_age_seconds: int = 1800, *, db_path: Path = DEFAULT_DB) -> dict[str, Any]:
    """Re-queue stale CLAIMED editorial items after crash/restart if attempts < max_attempts, else mark INTERVENTION_REQUIRED."""
    from datetime import timedelta
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=max_age_seconds)).isoformat()
    conn = init_editorial_queue(db_path)
    try:
        requeued = conn.execute(
            "UPDATE editorial_queue SET status='QUEUED', claimed_by=NULL, claimed_at=NULL, updated_at=? WHERE status='CLAIMED' AND claimed_at < ? AND attempts < max_attempts",
            (_now(), cutoff),
        ).rowcount
        escalated = conn.execute(
            "UPDATE editorial_queue SET status='INTERVENTION_REQUIRED', last_error='Exceeded max_attempts after stale claim', updated_at=? WHERE status='CLAIMED' AND claimed_at < ? AND attempts >= max_attempts",
            (_now(), cutoff),
        ).rowcount
        conn.commit()
        return {"requeued": requeued, "escalated": escalated}
    finally:
        conn.close()
