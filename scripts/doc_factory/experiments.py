"""Fase 4: SQLite Experiment Tracking reusing data/doc_factory.sqlite3.

Preserves denominators, sources, time windows, nulls for unavailable data,
and explicitly marks organic non-randomized tests as causal_claim_allowed=0.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "data/doc_factory.sqlite3"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def init_experiment_tables(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS creative_experiments (
            creative_id TEXT PRIMARY KEY,
            experiment_id TEXT NOT NULL,
            parent_creative_id TEXT,
            format_id TEXT NOT NULL,
            profile_id TEXT NOT NULL,
            hypothesis TEXT NOT NULL,
            tested_variable TEXT NOT NULL,
            hook_text TEXT NOT NULL,
            commercial_goal TEXT NOT NULL,
            offer_ref TEXT,
            compute_seconds REAL,
            human_intervention_seconds REAL,
            artifact_dir TEXT NOT NULL,
            qa_gate_state TEXT NOT NULL,
            publication_authorized INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS experiment_metrics (
            metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
            creative_id TEXT NOT NULL REFERENCES creative_experiments(creative_id),
            source TEXT NOT NULL,
            window TEXT NOT NULL,
            denominator_basis TEXT NOT NULL,
            views INTEGER,
            impressions INTEGER,
            retention_pct REAL,
            shares INTEGER,
            saves INTEGER,
            attributable_followers INTEGER,
            clicks INTEGER,
            conversions INTEGER,
            commission_brl REAL,
            revenue_brl REAL,
            causal_claim_allowed INTEGER NOT NULL DEFAULT 0,
            captured_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    return conn


def register_experiment_creative(conn: sqlite3.Connection, rec: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO creative_experiments (
            creative_id, experiment_id, parent_creative_id, format_id, profile_id,
            hypothesis, tested_variable, hook_text, commercial_goal, offer_ref,
            compute_seconds, human_intervention_seconds, artifact_dir, qa_gate_state,
            publication_authorized, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        ON CONFLICT(creative_id) DO UPDATE SET
            experiment_id=excluded.experiment_id,
            parent_creative_id=excluded.parent_creative_id,
            hook_text=excluded.hook_text,
            compute_seconds=excluded.compute_seconds,
            human_intervention_seconds=excluded.human_intervention_seconds,
            artifact_dir=excluded.artifact_dir,
            qa_gate_state=excluded.qa_gate_state
        """,
        (
            rec["creative_id"],
            rec["experiment_id"],
            rec.get("parent_creative_id"),
            rec["format_id"],
            rec["profile_id"],
            rec["hypothesis"],
            rec["tested_variable"],
            rec["hook_text"],
            rec["commercial_goal"],
            rec.get("offer_ref"),
            rec.get("compute_seconds"),
            rec.get("human_intervention_seconds"),
            rec["artifact_dir"],
            rec["qa_gate_state"],
            utc_now(),
        ),
    )
    conn.commit()


def record_metric_snapshot(conn: sqlite3.Connection, snap: dict[str, Any]) -> None:
    """Record an organic observation snapshot; unavailable fields stay NULL and causal_claim_allowed=0."""
    conn.execute(
        """
        INSERT INTO experiment_metrics (
            creative_id, source, window, denominator_basis,
            views, impressions, retention_pct, shares, saves,
            attributable_followers, clicks, conversions, commission_brl, revenue_brl,
            causal_claim_allowed, captured_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (
            snap["creative_id"],
            snap["source"],
            snap["window"],
            snap["denominator_basis"],
            snap.get("views"),
            snap.get("impressions"),
            snap.get("retention_pct"),
            snap.get("shares"),
            snap.get("saves"),
            snap.get("attributable_followers"),
            snap.get("clicks"),
            snap.get("conversions"),
            snap.get("commission_brl"),
            snap.get("revenue_brl"),
            utc_now(),
        ),
    )
    conn.commit()


def list_experiments(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM creative_experiments ORDER BY created_at, creative_id").fetchall()
    return [dict(r) for r in rows]
