"""Minimal SQLite commercial registry for Shop Factory (profiles, products, offers, creatives, metrics, commissions).

Reuses standard SQLite without creating any new orchestrator, dashboard, or fake TikTok Shop API integration.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "data/shop_factory.sqlite3"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def init_db(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS shop_profiles (
            profile_id TEXT PRIMARY KEY,
            brand_name TEXT NOT NULL,
            provisional_handle TEXT NOT NULL,
            market TEXT NOT NULL,
            language TEXT NOT NULL,
            niche TEXT NOT NULL,
            eligibility_status TEXT NOT NULL DEFAULT 'PRE_ELIGIBLE_ORGANIC',
            publication_authorized INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS shop_products (
            product_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            store_name TEXT NOT NULL,
            category TEXT NOT NULL,
            sku TEXT,
            source_url TEXT NOT NULL,
            observed_at TEXT NOT NULL,
            recent_sales_month INTEGER,
            total_sales_accumulated INTEGER,
            demo_potential TEXT NOT NULL,
            competition_level TEXT NOT NULL,
            notes TEXT
        );

        CREATE TABLE IF NOT EXISTS shop_offers (
            offer_id TEXT PRIMARY KEY,
            product_id TEXT NOT NULL REFERENCES shop_products(product_id),
            price_brl REAL,
            commission_pct REAL,
            sample_available INTEGER,
            eligibility_notes TEXT,
            source_url TEXT NOT NULL,
            observed_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS shop_creatives (
            creative_id TEXT PRIMARY KEY,
            profile_id TEXT NOT NULL REFERENCES shop_profiles(profile_id),
            product_id TEXT REFERENCES shop_products(product_id),
            format_code TEXT NOT NULL,
            title TEXT NOT NULL,
            mp4_path TEXT NOT NULL,
            mp4_sha256 TEXT,
            rights_status TEXT NOT NULL,
            qa_gate_state TEXT NOT NULL,
            publication_authorized INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS shop_metrics (
            metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
            creative_id TEXT NOT NULL REFERENCES shop_creatives(creative_id),
            window TEXT NOT NULL,
            views INTEGER,
            likes INTEGER,
            saves INTEGER,
            shares INTEGER,
            followers_gained INTEGER,
            captured_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS shop_commissions (
            commission_id INTEGER PRIMARY KEY AUTOINCREMENT,
            creative_id TEXT REFERENCES shop_creatives(creative_id),
            offer_id TEXT REFERENCES shop_offers(offer_id),
            orders_count INTEGER,
            gmv_brl REAL,
            commission_brl REAL,
            status TEXT NOT NULL DEFAULT 'PENDING_ELIGIBILITY',
            recorded_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    return conn


def upsert_profile(conn: sqlite3.Connection, profile: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO shop_profiles (
            profile_id, brand_name, provisional_handle, market, language, niche,
            eligibility_status, publication_authorized, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
        ON CONFLICT(profile_id) DO UPDATE SET
            brand_name=excluded.brand_name,
            provisional_handle=excluded.provisional_handle,
            niche=excluded.niche,
            eligibility_status=excluded.eligibility_status
        """,
        (
            profile["profile_id"],
            profile["brand_name"],
            profile["provisional_handle"],
            profile["market"],
            profile["language"],
            profile["niche"],
            profile.get("eligibility_status", "PRE_ELIGIBLE_ORGANIC"),
            utc_now(),
        ),
    )
    conn.commit()


def upsert_product_and_offer(conn: sqlite3.Connection, item: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO shop_products (
            product_id, title, store_name, category, sku, source_url, observed_at,
            recent_sales_month, total_sales_accumulated, demo_potential, competition_level, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(product_id) DO UPDATE SET
            title=excluded.title,
            recent_sales_month=excluded.recent_sales_month,
            total_sales_accumulated=excluded.total_sales_accumulated,
            observed_at=excluded.observed_at
        """,
        (
            item["product_id"],
            item["title"],
            item["store_name"],
            item["category"],
            item.get("sku"),
            item["source_url"],
            item["observed_at"],
            item.get("recent_sales_month"),
            item.get("total_sales_accumulated"),
            item["demo_potential"],
            item["competition_level"],
            item.get("notes"),
        ),
    )
    conn.execute(
        """
        INSERT INTO shop_offers (
            offer_id, product_id, price_brl, commission_pct, sample_available,
            eligibility_notes, source_url, observed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(offer_id) DO UPDATE SET
            price_brl=excluded.price_brl,
            commission_pct=excluded.commission_pct,
            sample_available=excluded.sample_available,
            observed_at=excluded.observed_at
        """,
        (
            f"offer-{item['product_id']}",
            item["product_id"],
            item.get("price_brl"),
            item.get("commission_pct"),
            item.get("sample_available"),
            item.get("eligibility_notes"),
            item["source_url"],
            item["observed_at"],
        ),
    )
    conn.commit()


def upsert_creative(conn: sqlite3.Connection, creative: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO shop_creatives (
            creative_id, profile_id, product_id, format_code, title, mp4_path,
            mp4_sha256, rights_status, qa_gate_state, publication_authorized, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        ON CONFLICT(creative_id) DO UPDATE SET
            mp4_path=excluded.mp4_path,
            mp4_sha256=excluded.mp4_sha256,
            qa_gate_state=excluded.qa_gate_state
        """,
        (
            creative["creative_id"],
            creative["profile_id"],
            creative.get("product_id"),
            creative["format_code"],
            creative["title"],
            creative["mp4_path"],
            creative.get("mp4_sha256"),
            creative["rights_status"],
            creative["qa_gate_state"],
            utc_now(),
        ),
    )
    conn.commit()


def export_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    tables = ("shop_profiles", "shop_products", "shop_offers", "shop_creatives", "shop_metrics", "shop_commissions")
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    return {"tables": counts}
