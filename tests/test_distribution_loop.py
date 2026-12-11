"""Tests for Phase 6 Distribution & Performance Loop using isolated fixtures."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from doc_factory.distribution_loop import (  # noqa: E402
    authorize_publication,
    enqueue_for_review,
    import_performance_snapshot,
    init_distribution_tables,
    reconcile_muse_result,
)


def test_distribution_dedup_authorization_reconciliation_and_null_metrics(tmp_path: Path):
    db = tmp_path / "ops.sqlite3"
    res = enqueue_for_review("005", "youtube_shorts", "sha-005", "brief.json", db_path=db, is_fixture=True)
    assert res["publication_authorized"] is False

    # Prevent duplicate publication on same platform
    with pytest.raises(ValueError, match="Duplicate distribution entry"):
        enqueue_for_review("005", "youtube_shorts", "sha-005", "brief.json", db_path=db, is_fixture=True)

    # Explicit operator approval
    auth = authorize_publication(
        "005",
        "youtube_shorts",
        operator="Thiago",
        account_handle="@BeyondDefault",
        final_caption="Why is Save a floppy disk?",
        scheduled_for="2026-12-15T18:00:00Z",
        db_path=db,
    )
    assert auth["status"] == "APPROVED_BY_OPERATOR"

    # Reconcile MUSE result with SHA mismatch rejected, matching SHA accepted
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        reconcile_muse_result("005", "youtube_shorts", {"status": "completed", "sha256": "wrong"}, db_path=db)

    rec = reconcile_muse_result("005", "youtube_shorts", {"status": "completed", "sha256": "sha-005", "external_post_id": "fixture-yt-1"}, db_path=db)
    assert rec["status"] == "RECONCILED"

    # Performance snapshot preserves missing metrics as None (null)
    snap = import_performance_snapshot(
        "005",
        "youtube_shorts",
        "24h",
        {"views": 1200, "retention_pct": 74.5},
        source_provenance="isolated_fixture",
        is_fixture=True,
        db_path=db,
    )
    assert snap["metrics"]["views"] == 1200
    assert snap["metrics"]["shares"] is None
    assert snap["metrics"]["revenue_usd"] is None

    conn = init_distribution_tables(db)
    row = conn.execute("SELECT views, shares, is_fixture FROM performance_snapshots WHERE episode_num='005'").fetchone()
    assert row["views"] == 1200 and row["shares"] is None and row["is_fixture"] == 1
    conn.close()
