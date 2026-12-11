"""Unit tests for Fase 2 (shared carousel & F07 silent video support) and Fase 4 (SQLite experiment tracking)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.doc_factory.carousel import CarouselBlueprint, render_carousel
from scripts.doc_factory.experiments import init_experiment_tables, list_experiments, record_metric_snapshot, register_experiment_creative
from scripts.doc_factory.schema import EpisodeBlueprint


def test_carousel_exporter_generates_native_png_slides(tmp_path):
    bp = CarouselBlueprint.model_validate(
        {
            "project_id": "test-f01-carousel",
            "format_id": "F01",
            "brand_label": "CANTO FUNCIONAL",
            "footer": "CANTO FUNCIONAL  /  TEST",
            "title": "Teste de Carrossel F01",
            "scope": "Teste unitário do exportador compartilhado de carrossel nativo.",
            "palette": {"paper": "#f5f0e6", "ink": "#1e2421", "muted": "#5c635c", "accent": "#d96b38"},
            "caption_body": "Legenda de teste para carrossel nativo.",
            "hashtags": ["#CantoFuncional", "#Teste"],
            "sources": [{"id": "SRC-1", "url": "https://example.com", "supports": "Fonte de teste."}],
            "slides": [
                {"theme": "dark_editorial", "chapter": "01", "headline": "Problema"},
                {"theme": "paper", "chapter": "02", "headline": "Passo 1"},
                {"theme": "spotlight", "chapter": "03", "headline": "Passo 2"},
                {"theme": "paper", "chapter": "04", "headline": "Passo 3"},
                {"theme": "dark_editorial", "chapter": "05", "headline": "Resumo", "cta_pill": "SALVE"},
            ],
            "publication_authorized": False,
        }
    )
    qa = render_carousel(bp, tmp_path / "car", campaign_id="test-camp")
    assert qa["gate_state"] == "READY_FOR_REVIEW"
    assert qa["slide_count"] == 5
    assert (tmp_path / "car/slide-01.png").is_file()
    assert (tmp_path / "car/slide-05.png").is_file()
    assert (tmp_path / "car/contact-sheet.png").is_file()
    assert (tmp_path / "car/muse-publication-brief.json").is_file()


def test_silent_f07_short_video_blueprint_validates():
    bp = EpisodeBlueprint.model_validate(
        {
            "episode_num": "207",
            "project_id": "test-f07-silent-12s",
            "title": "Silent feature demo 12s",
            "scope": "Short 12s silent feature demo validation test.",
            "footer": "BEYOND DEFAULT  /  DEMO",
            "duration": 12,
            "fps": 30,
            "resolution": [1080, 1920],
            "caption_body": "Silent feature demo test caption.",
            "hashtags": ["#BeyondDefault", "#Demo"],
            "sources": [
                {"id": "S1", "url": "https://squoosh.app/", "supports": "Tool reference."},
                {"id": "S2", "url": "https://example.com/", "supports": "Secondary reference."},
            ],
            "sprites": {
                "card": {"kind": "torn_cutout", "size": [320, 120], "params": {"text": "DEMO", "fill": "accent"}}
            },
            "thumbnail": {
                "kicker": "DEMO",
                "headline_top": "Silent",
                "headline_bottom": "Feature.",
                "hero_sprites": [{"asset": "card", "position": [100, 700]}],
                "pill_text": "12S DEMO",
            },
            "scenes": [
                {"start": 0.0, "duration": 6.0, "elements": [{"type": "sprite", "asset": "card", "position": [100, 500], "size": [320, 120]}]},
                {"start": 6.0, "duration": 6.0, "elements": [{"type": "sprite", "asset": "card", "position": [100, 600], "size": [320, 120]}]},
            ],
            "narration": [],
            "publication_authorized": False,
        }
    )
    assert bp.duration == 12
    assert bp.narration == []


def test_experiment_tracking_preserves_nulls_and_non_causal_flag(tmp_path):
    conn = init_experiment_tables(tmp_path / "exp.sqlite3")
    register_experiment_creative(
        conn,
        {
            "creative_id": "exp-c1",
            "experiment_id": "exp-01",
            "parent_creative_id": None,
            "format_id": "F05",
            "profile_id": "beyond-default",
            "hypothesis": "Result-first hook improves 3s hold.",
            "tested_variable": "opening_hook",
            "hook_text": "3.99 MB -> 161 KB.",
            "commercial_goal": "follower_growth",
            "offer_ref": None,
            "compute_seconds": 42.5,
            "human_intervention_seconds": None,
            "artifact_dir": "batch-001/exp-c1",
            "qa_gate_state": "READY_FOR_REVIEW",
        },
    )
    record_metric_snapshot(
        conn,
        {
            "creative_id": "exp-c1",
            "source": "tiktok_native",
            "window": "24h",
            "denominator_basis": "views",
            "views": 1200,
            "impressions": None,
            "retention_pct": None,
            "saves": 45,
            "clicks": None,
            "conversions": None,
            "commission_brl": None,
            "revenue_brl": None,
        },
    )
    exps = list_experiments(conn)
    assert len(exps) == 1
    assert exps[0]["offer_ref"] is None
    assert exps[0]["human_intervention_seconds"] is None
    assert exps[0]["publication_authorized"] == 0
    m = conn.execute("SELECT * FROM experiment_metrics WHERE creative_id='exp-c1'").fetchone()
    assert m["causal_claim_allowed"] == 0
    assert m["impressions"] is None
    assert m["revenue_brl"] is None
