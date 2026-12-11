"""Unit tests for Shop Factory Launch 01: brand config, SQLite commercial store, and verified candidates."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.shop_factory import build_launch_001 as bl
from scripts.shop_factory import store


def test_shop_factory_brand_config_is_independent_and_safe():
    cfg = json.loads((ROOT / "configs/shop_factory_br.json").read_text(encoding="utf-8"))
    assert cfg["market"] == "BR"
    assert cfg["language"] == "pt-BR"
    assert cfg["publication_authorized"] is False
    assert cfg["auto_publish"] is False
    assert cfg["brand"]["provisional_name"] == "Canto Funcional"
    assert cfg["brand"]["provisional_handle"] == "@cantofuncional.br"
    assert cfg["brand"]["account_created"] is False
    assert cfg["brand"]["narration"]["engine"] == "kokoro"
    assert cfg["brand"]["narration"]["lang_code"] == "p"
    assert cfg["brand"]["narration"]["license"] == "Apache-2.0"
    assert cfg["brand"]["narration"]["voice_cloning"] is False
    # Palette must be distinct from Beyond Default acid-lime (#c8ff00)
    assert cfg["brand"]["visual_identity"]["palette"]["accent"] != "#c8ff00"


def test_verified_candidates_count_and_null_honesty():
    assert len(bl.VERIFIED_CANDIDATES) >= 10
    for c in bl.VERIFIED_CANDIDATES:
        assert c["source_url"].startswith("https://soldtrack.io/")
        assert c["commission_pct"] is None
        assert c["sample_available"] is None
        assert c["creator_reference_urls"] is None
        assert c["total_sales_accumulated"] is not None


def test_shop_factory_sqlite_store_roundtrip(tmp_path):
    db = tmp_path / "shop_test.sqlite3"
    conn = store.init_db(db)
    store.upsert_profile(
        conn,
        {
            "profile_id": "canto-funcional-br",
            "brand_name": "Canto Funcional",
            "provisional_handle": "@cantofuncional.br",
            "market": "BR",
            "language": "pt-BR",
            "niche": "casa",
        },
    )
    for c in bl.VERIFIED_CANDIDATES:
        store.upsert_product_and_offer(conn, c)
    store.upsert_creative(
        conn,
        {
            "creative_id": "sf-test-a",
            "profile_id": "canto-funcional-br",
            "product_id": bl.VERIFIED_CANDIDATES[0]["product_id"],
            "format_code": "A_dica_pratica",
            "title": "Teste",
            "mp4_path": "video-a/final.mp4",
            "mp4_sha256": "abc123",
            "rights_status": "VERIFIED",
            "qa_gate_state": "READY_FOR_REVIEW",
        },
    )
    summary = store.export_summary(conn)
    assert summary["tables"]["shop_profiles"] == 1
    assert summary["tables"]["shop_products"] == len(bl.VERIFIED_CANDIDATES)
    assert summary["tables"]["shop_offers"] == len(bl.VERIFIED_CANDIDATES)
    assert summary["tables"]["shop_creatives"] == 1

    # Verify nulls preserved in DB
    row = conn.execute("SELECT commission_pct, sample_available FROM shop_offers LIMIT 1").fetchone()
    assert row["commission_pct"] is None
    assert row["sample_available"] is None
    # Verify publication_authorized locked to 0
    pub = conn.execute("SELECT publication_authorized FROM shop_creatives WHERE creative_id='sf-test-a'").fetchone()
    assert pub["publication_authorized"] == 0
