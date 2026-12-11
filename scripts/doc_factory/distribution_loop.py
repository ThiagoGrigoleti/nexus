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
        CREATE TABLE IF NOT EXISTS distribution_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_key TEXT UNIQUE NOT NULL,
            episode_num TEXT NOT NULL,
            platform TEXT NOT NULL,
            reported_status TEXT NOT NULL,
            resulting_state TEXT NOT NULL,
            external_post_id TEXT,
            payload_json TEXT NOT NULL,
            recorded_at TEXT NOT NULL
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


_STATE_RANK: dict[str, int] = {
    "PENDING_REVIEW": 0,
    "APPROVED_BY_OPERATOR": 1,
    "HANDED_OFF": 2,
    "SCHEDULED": 3,
    "REPORTED": 4,
    "CONFIRMED": 5,
    "RECONCILED": 5,
    "FAILED": 2,
}


def reconcile_muse_result(
    episode_num: str,
    platform: Platform,
    result_payload: dict[str, Any],
    *,
    db_path: Path = DEFAULT_DB,
) -> dict[str, Any]:
    """Strictly reconcile a MUSE result.json sidecar with authorization, SHA-256, identity, and monotonic state checks.

    Differentiates SCHEDULED, REPORTED (unverified external id), and CONFIRMED (returned as status='RECONCILED'
    with publication_state='CONFIRMED' for backward compatibility). Rejects incomplete, duplicate, inconsistent,
    or regressive events.
    """
    if not isinstance(result_payload, dict) or not result_payload.get("status"):
        raise ValueError("Incomplete MUSE result payload: 'status' is required.")

    conn = init_distribution_tables(db_path)
    try:
        row = conn.execute(
            """SELECT mp4_sha256, publication_authorized, authorized_by, account_handle,
                      final_caption, scheduled_for, review_state, external_post_id
               FROM distribution_queue WHERE episode_num=? AND platform=?""",
            (episode_num, platform),
        ).fetchone()
        if not row:
            raise ValueError("Entry not found in distribution queue")

        current_state = row["review_state"]
        reported_status = str(result_payload.get("status", "")).strip().lower()
        reported_sha = str(result_payload.get("sha256") or "").strip()
        ext_id = str(result_payload.get("external_post_id") or "").strip() or None

        # 1. Validate identity consistency (profile, platform, content) whenever provided
        if result_payload.get("episode_num") and str(result_payload["episode_num"]) != str(episode_num):
            raise ValueError(f"Episode mismatch during reconciliation: {result_payload['episode_num']} != {episode_num}")
        if result_payload.get("platform") and str(result_payload["platform"]) != str(platform):
            raise ValueError(f"Platform mismatch during reconciliation: {result_payload['platform']} != {platform}")
        if result_payload.get("account_handle") and row["account_handle"]:
            if str(result_payload["account_handle"]).strip().lower() != str(row["account_handle"]).strip().lower():
                raise ValueError(f"Account handle mismatch: {result_payload['account_handle']} != {row['account_handle']}")

        # 2. Monotonicity: a CONFIRMED/RECONCILED publication can never regress or change external_post_id
        if current_state in ("CONFIRMED", "RECONCILED"):
            raise ValueError(f"Cannot regress or overwrite already confirmed publication ({current_state}) with '{reported_status}'.")

        # 3. SHA-256 must match when present; REQUIRED for scheduled, reported, or completed
        if reported_sha and reported_sha != row["mp4_sha256"]:
            raise ValueError(f"SHA-256 mismatch during MUSE reconciliation: {reported_sha} != {row['mp4_sha256']}")

        if reported_status in ("completed", "confirmed", "published", "scheduled", "reported"):
            if not row["publication_authorized"] or not row["authorized_by"] or not row["account_handle"]:
                raise ValueError("Publication cannot be confirmed or scheduled without valid operator authorization.")
            if not reported_sha:
                raise ValueError("Missing artifact sha256 in MUSE result payload.")

        # 4. Determine target state strictly
        if reported_status in ("completed", "confirmed", "published"):
            if not ext_id:
                raise ValueError("Verifiable external_post_id is required to confirm publication.")
            pub_state = "CONFIRMED"
            ret_status = "RECONCILED"
        elif reported_status == "scheduled":
            sched_at = str(result_payload.get("scheduled_for") or row["scheduled_for"] or "").strip()
            if not sched_at:
                raise ValueError("scheduled_for timestamp is required for scheduled state.")
            pub_state = "SCHEDULED"
            ret_status = "SCHEDULED"
        elif reported_status == "reported":
            pub_state = "REPORTED"
            ret_status = "REPORTED"
        elif reported_status == "failed":
            if _STATE_RANK.get(current_state, 0) >= _STATE_RANK["SCHEDULED"]:
                raise ValueError(f"Cannot regress state '{current_state}' to 'FAILED'.")
            pub_state = "FAILED"
            ret_status = "FAILED"
        elif reported_status == "handed_off":
            if _STATE_RANK.get(current_state, 0) > _STATE_RANK["HANDED_OFF"]:
                raise ValueError(f"Cannot regress state '{current_state}' to 'HANDED_OFF'.")
            pub_state = "HANDED_OFF"
            ret_status = "HANDED_OFF"
        else:
            raise ValueError(f"Unsupported MUSE result status: '{reported_status}'")

        # 5. Deduplicate identical reconciliation event replays
        event_key = str(
            result_payload.get("event_id")
            or f"{episode_num}:{platform}:{reported_status}:{reported_sha}:{ext_id or ''}"
        )
        try:
            conn.execute(
                """INSERT INTO distribution_events(
                     event_key, episode_num, platform, reported_status, resulting_state,
                     external_post_id, payload_json, recorded_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (event_key, episode_num, platform, reported_status, pub_state, ext_id, json.dumps(result_payload, sort_keys=True), _now()),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Duplicate reconciliation event rejected: {event_key}") from exc

        conn.execute(
            "UPDATE distribution_queue SET review_state=?, external_post_id=COALESCE(?, external_post_id), updated_at=? WHERE episode_num=? AND platform=?",
            (pub_state, ext_id, _now(), episode_num, platform),
        )
        conn.commit()
        return {
            "status": ret_status,
            "publication_state": pub_state,
            "episode_num": episode_num,
            "platform": platform,
            "external_post_id": ext_id,
            "account_handle": row["account_handle"],
        }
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
