"""Phase 6: Distribution & Performance Loop — unique per-platform registry, explicit authorization, MUSE reconciliation, and 24h/72h/7d snapshots."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from .production_loop import DEFAULT_DB, init_ops_db

Platform = Literal["youtube_shorts", "instagram_reels", "tiktok", "x"]
SnapshotWindow = Literal["24h", "72h", "7d"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_distribution_tables(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    conn = init_ops_db(db_path)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS distribution_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            episode_num TEXT NOT NULL,
            platform TEXT NOT NULL,
            account_handle TEXT,
            mp4_sha256 TEXT NOT NULL,
            brief_path TEXT,
            review_state TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
            publication_authorized INTEGER NOT NULL DEFAULT 0,
            authorized_by TEXT,
            authorized_at TEXT,
            scheduled_for TEXT,
            final_caption TEXT,
            external_post_id TEXT,
            is_fixture INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            UNIQUE(episode_num, platform)
        );
        CREATE TABLE IF NOT EXISTS performance_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            episode_num TEXT NOT NULL,
            platform TEXT NOT NULL,
            window TEXT NOT NULL CHECK(window IN ('24h', '72h', '7d')),
            views INTEGER,
            avg_watch_seconds REAL,
            retention_pct REAL,
            shares INTEGER,
            saves INTEGER,
            followers_delta INTEGER,
            clicks INTEGER,
            conversions INTEGER,
            revenue_usd REAL,
            source_provenance TEXT NOT NULL,
            is_fixture INTEGER NOT NULL DEFAULT 0,
            captured_at TEXT NOT NULL,
            UNIQUE(episode_num, platform, window)
        );
        """
    )
    conn.commit()
    return conn


def enqueue_for_review(
    episode_num: str,
    platform: Platform,
    mp4_sha256: str,
    brief_path: str | None = None,
    *,
    db_path: Path = DEFAULT_DB,
    is_fixture: bool = False,
) -> dict[str, Any]:
    """Register episode once per platform in PENDING_REVIEW (prevents duplicate publication)."""
    conn = init_distribution_tables(db_path)
    try:
        conn.execute(
            """INSERT INTO distribution_queue(episode_num, platform, mp4_sha256, brief_path, review_state, publication_authorized, is_fixture, updated_at)
               VALUES (?, ?, ?, ?, 'PENDING_REVIEW', 0, ?, ?)""",
            (episode_num, platform, mp4_sha256, brief_path, int(is_fixture), _now()),
        )
        conn.commit()
        return {"status": "ENQUEUED", "episode_num": episode_num, "platform": platform, "publication_authorized": False}
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"Duplicate distribution entry blocked for episode-{episode_num} on {platform}") from exc
    finally:
        conn.close()


def authorize_publication(
    episode_num: str,
    platform: Platform,
    *,
    operator: str,
    account_handle: str,
    final_caption: str,
    scheduled_for: str,
    db_path: Path = DEFAULT_DB,
) -> dict[str, Any]:
    """Record explicit operator approval without triggering any external publish."""
    if not all([operator.strip(), account_handle.strip(), final_caption.strip(), scheduled_for.strip()]):
        raise ValueError("Explicit operator, account_handle, final_caption, and scheduled_for are required.")
    conn = init_distribution_tables(db_path)
    try:
        cur = conn.execute(
            """UPDATE distribution_queue
               SET review_state='APPROVED_BY_OPERATOR', publication_authorized=1,
                   authorized_by=?, authorized_at=?, account_handle=?, final_caption=?, scheduled_for=?, updated_at=?
               WHERE episode_num=? AND platform=?""",
            (operator, _now(), account_handle, final_caption, scheduled_for, _now(), episode_num, platform),
        )
        if cur.rowcount == 0:
            raise ValueError(f"No queued entry for episode-{episode_num} on {platform}")
        conn.commit()
        return {"status": "APPROVED_BY_OPERATOR", "episode_num": episode_num, "platform": platform, "authorized_by": operator}
    finally:
        conn.close()


def reconcile_muse_result(
    episode_num: str,
    platform: Platform,
    result_payload: dict[str, Any],
    *,
    db_path: Path = DEFAULT_DB,
) -> dict[str, Any]:
    """Reconcile a MUSE result.json sidecar (verifies SHA-256 match and stores external post id if present)."""
    conn = init_distribution_tables(db_path)
    try:
        row = conn.execute(
            "SELECT mp4_sha256, publication_authorized FROM distribution_queue WHERE episode_num=? AND platform=?",
            (episode_num, platform),
        ).fetchone()
        if not row:
            raise ValueError("Entry not found in distribution queue")
        reported_sha = result_payload.get("sha256")
        if reported_sha and reported_sha != row["mp4_sha256"]:
            raise ValueError(f"SHA-256 mismatch during MUSE reconciliation: {reported_sha} != {row['mp4_sha256']}")
        ext_id = result_payload.get("external_post_id")
        new_state = "RECONCILED" if result_payload.get("status") == "completed" else "HANDED_OFF"
        conn.execute(
            "UPDATE distribution_queue SET review_state=?, external_post_id=?, updated_at=? WHERE episode_num=? AND platform=?",
            (new_state, ext_id, _now(), episode_num, platform),
        )
        conn.commit()
        return {"status": new_state, "episode_num": episode_num, "platform": platform, "external_post_id": ext_id}
    finally:
        conn.close()


def import_performance_snapshot(
    episode_num: str,
    platform: Platform,
    window: SnapshotWindow,
    metrics: dict[str, Any],
    *,
    source_provenance: str,
    is_fixture: bool = False,
    db_path: Path = DEFAULT_DB,
) -> dict[str, Any]:
    """Import 24h/72h/7d performance snapshot. Missing metrics remain strictly NULL (never invented)."""
    fields = (
        "views",
        "avg_watch_seconds",
        "retention_pct",
        "shares",
        "saves",
        "followers_delta",
        "clicks",
        "conversions",
        "revenue_usd",
    )
    vals = [metrics.get(k, None) for k in fields]
    conn = init_distribution_tables(db_path)
    try:
        conn.execute(
            """INSERT INTO performance_snapshots(
                 episode_num, platform, window, views, avg_watch_seconds, retention_pct,
                 shares, saves, followers_delta, clicks, conversions, revenue_usd,
                 source_provenance, is_fixture, captured_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(episode_num, platform, window) DO UPDATE SET
                 views=excluded.views, avg_watch_seconds=excluded.avg_watch_seconds,
                 retention_pct=excluded.retention_pct, shares=excluded.shares, saves=excluded.saves,
                 followers_delta=excluded.followers_delta, clicks=excluded.clicks,
                 conversions=excluded.conversions, revenue_usd=excluded.revenue_usd,
                 source_provenance=excluded.source_provenance, is_fixture=excluded.is_fixture,
                 captured_at=excluded.captured_at""",
            (episode_num, platform, window, *vals, source_provenance, int(is_fixture), _now()),
        )
        conn.commit()
        return {
            "status": "RECORDED",
            "episode_num": episode_num,
            "platform": platform,
            "window": window,
            "metrics": dict(zip(fields, vals)),
            "is_fixture": is_fixture,
        }
    finally:
        conn.close()
