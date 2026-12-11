"""Fase 3/4/5: First Experimental Batch (batch-001) — 6 creatives (2 carousels + 4 short videos with controlled A/B hooks)."""
from __future__ import annotations

import json
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.doc_factory.carousel import CarouselBlueprint, render_carousel
from scripts.doc_factory.experiments import init_experiment_tables, list_experiments, register_experiment_creative
from scripts.doc_factory.pipeline import (
    build_assets,
    build_audio,
    build_sheet,
    compile_metadata,
    render_video,
    run_qa,
    sha256_file,
)
from scripts.doc_factory.schema import EpisodeBlueprint

LOCAL_WORK = ROOT / "data/creative-experiments/batch-001"
EXCHANGE_OUT = Path(r"G:\Meu Drive\NEXUS_EXCHANGE\artifacts\creative-experiments\batch-001")
SQUOOSH_MP4 = ROOT / "data/browser-capture-squoosh/squoosh-capture.mp4"

BD_PALETTE = {"paper": "#e9e4d5", "ink": "#1b2324", "muted": "#515b55", "accent": "#c8ff00"}
CF_PALETTE = {"paper": "#f5f0e6", "ink": "#1e2421", "muted": "#5c635c", "accent": "#d96b38"}


def build_bd_carousel() -> tuple[CarouselBlueprint, dict[str, Any]]:
    bp = CarouselBlueprint.model_validate(
        {
            "project_id": "bd-exp01-f10-tools-carousel",
            "format_id": "F10",
            "brand_label": "BEYOND DEFAULT",
            "footer": "BEYOND DEFAULT  /  TOOL STACK",
            "title": "5 Free Browser Tools That Replace Paid Apps",
            "scope": "Verified free/open web utilities that run locally or without subscriptions.",
            "palette": BD_PALETTE,
            "caption_body": "5 free tools that run right in your browser (or local network) and replace bloated paid apps. Save this stack for later.",
            "hashtags": ["#BeyondDefault", "#FreeTools", "#BrowserTools", "#Productivity", "#TechTips"],
            "sources": [
                {"id": "SQUOOSH", "url": "https://squoosh.app/", "supports": "Local WebAssembly image compression in browser (Apache-2.0)."},
                {"id": "EXCALIDRAW", "url": "https://excalidraw.com/", "supports": "Open-source virtual whiteboard for diagrams (MIT)."},
                {"id": "PHOTOPEA", "url": "https://www.photopea.com/", "supports": "Free browser-based PSD/raster image editor."},
                {"id": "LOCALSEND", "url": "https://localsend.org/", "supports": "Open-source local Wi-Fi file sharing across devices (MIT)."},
                {"id": "PDF24", "url": "https://tools.pdf24.org/", "supports": "Free browser and desktop PDF utilities."},
            ],
            "notes": ["All 5 tools verified as free/open-access without mandatory paid plans; no affiliate links included."],
            "sprites": {
                "stack_grid": {
                    "kind": "checklist_card",
                    "size": [904, 420],
                    "params": {
                        "header": "ZERO-SUBSCRIPTION STACK",
                        "rows": [
                            {"tag": "PRIVACY", "title": "LOCAL PROCESSING FIRST", "sub": "SQUOOSH + EXCALIDRAW + LOCALSEND", "accent": True},
                            {"tag": "SPEED", "title": "ZERO INSTALL FRICTION", "sub": "OPEN ONE TAB AND FINISH THE TASK"},
                        ],
                        "footer": "SAVE FOR YOUR NEXT PROJECT",
                    },
                }
            },
            "slides": [
                {
                    "theme": "dark_editorial",
                    "chapter": "F10 / LIST",
                    "headline": "5 Free Tools That Replace Paid Apps",
                    "subheadline": "No subscriptions. No heavy installs. Just open a tab.",
                    "body_lines": ["Swipe to save all 5 verified utilities."],
                    "cta_pill": "SWIPE FOR THE 5 TOOLS ->",
                },
                {
                    "theme": "paper",
                    "chapter": "01 / IMAGES",
                    "headline": "Squoosh.app",
                    "subheadline": "Compress photos locally in your browser via WebAssembly.",
                    "body_lines": [
                        "Replaces: paid image compressors.",
                        "Files stay on your device — zero cloud upload needed.",
                    ],
                },
                {
                    "theme": "spotlight",
                    "chapter": "02 / DIAGRAMS",
                    "headline": "Excalidraw.com",
                    "subheadline": "Clean hand-drawn architecture diagrams in seconds.",
                    "body_lines": [
                        "Replaces: paid flowchart subscriptions.",
                        "Open-source (MIT) with instant PNG and SVG export.",
                    ],
                },
                {
                    "theme": "dark_editorial",
                    "chapter": "03 / DESIGN",
                    "headline": "Photopea.com",
                    "subheadline": "Full-featured PSD and image editor in one browser tab.",
                    "body_lines": [
                        "Opens Photoshop, Sketch, and XD files directly.",
                        "Useful when you need one quick edit on any computer.",
                    ],
                },
                {
                    "theme": "paper",
                    "chapter": "04 & 05 / FILES",
                    "headline": "LocalSend & PDF24",
                    "subheadline": "Move files and fix PDFs without paywalls.",
                    "body_lines": [
                        "LocalSend: open-source AirDrop alternative over local Wi-Fi.",
                        "PDF24 Tools: merge, split, and compress PDFs for free.",
                    ],
                },
                {
                    "theme": "dark_editorial",
                    "chapter": "SAVE STACK",
                    "headline": "Keep the 5-tool stack handy.",
                    "sprite": "stack_grid",
                    "cta_pill": "FOLLOW BEYOND DEFAULT",
                },
            ],
            "publication_authorized": False,
        }
    )
    meta = {
        "creative_id": "bd-exp01-f10-tools-carousel",
        "experiment_id": "exp-bd-f10-001",
        "parent_creative_id": None,
        "format_id": "F10",
        "profile_id": "beyond-default",
        "hypothesis": "A 6-slide saveable browser-tool carousel generates higher save rate per view than a 40s narrative documentary.",
        "tested_variable": "format_carousel_f10_vs_video",
        "hook_text": "5 Free Tools That Replace Paid Apps",
        "commercial_goal": "organic_follower_and_save_growth",
        "offer_ref": None,
    }
    return bp, meta


def build_bd_squoosh_variant(variant: str, ep_dir: Path) -> tuple[EpisodeBlueprint, dict[str, Any]]:
    """F02/F05 vs F02/F08: Identical 18s real Squoosh capture demo, varying EXCLUSIVELY the initial hook."""
    footage_dir = ep_dir / "footage"
    footage_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SQUOOSH_MP4, footage_dir / "squoosh-capture.mp4")

    if variant == "hook-a":
        cid = "bd-exp02a-f02-squoosh-hook-a"
        fmt = "F05"
        parent = None
        hook_headline = "3.99 MB -> 161 KB."
        hook_sub = "ONE FREE BROWSER TAB (-96%)"
        hook_narration = "One free browser tab shrank a four megabyte photo by ninety six percent."
        title = "Squoosh Demo — Hook A (Result First)"
        caption = "3.99 MB down to 161 KB (-96%) in one free browser tab using Squoosh.app. Real local Playwright capture, zero cloud upload."
        pill = "96% SMALLER IN 1 TAB"
    else:
        cid = "bd-exp02b-f02-squoosh-hook-b"
        fmt = "F08"
        parent = "bd-exp02a-f02-squoosh-hook-a"
        hook_headline = "Stop paying for this."
        hook_sub = "YOUR BROWSER DOES IT FREE"
        hook_narration = "Stop paying for image compressors when your browser already does this free."
        title = "Squoosh Demo — Hook B (Pain / Expectation Break)"
        caption = "Stop paying for image compression apps when Squoosh.app runs locally in your browser. Real capture: 3.99 MB to 161 KB (-96%)."
        pill = "FREE IN YOUR BROWSER"

    bp = EpisodeBlueprint.model_validate(
        {
            "schema_version": "1.0",
            "episode_num": "102",
            "project_id": cid,
            "brand_label": "BEYOND DEFAULT",
            "title": title,
            "scope": "Real Playwright capture of Squoosh.app compressing a 3,991,720-byte PNG to a 161,424-byte MozJPEG (Q=75) locally.",
            "footer": "BEYOND DEFAULT  /  REAL DEMO",
            "duration": 18,
            "fps": 30,
            "resolution": [1080, 1920],
            "palette": BD_PALETTE,
            "caption_body": caption,
            "hashtags": ["#BeyondDefault", "#Squoosh", "#FreeTools", "#WebTools"],
            "sources": [
                {"id": "SQUOOSH-REAL-CAPTURE", "url": "https://squoosh.app/", "supports": "Real local browser capture compressing 3,991,720 bytes to 161,424 bytes (-96.0%) via MozJPEG Q=75."},
                {"id": "SQUOOSH-GITHUB", "url": "https://github.com/GoogleChromeLabs/squoosh", "supports": "Open-source WebAssembly local image compression (Apache-2.0)."},
            ],
            "notes": [
                "Controlled A/B hook experiment: scenes 2-4, footage, and facts are 100% identical between Hook A and Hook B.",
                "Real Playwright capture reused from data/browser-capture-squoosh/squoosh-capture.mp4.",
            ],
            "progress_bar": True,
            "grain_animated": False,
            "narration_config": {
                "engine": "kokoro",
                "voice": "af_heart",
                "speed": 1.06,
                "lang_code": "a",
                "asr_language": "en",
                "caption_style": "kinetic",
            },
            "soundtrack": {
                "preset": "kinetic_pulse",
                "bed_gain": 0.013,
                "target_lufs": -16.0,
                "true_peak_db": -1.5,
                "sound_design": "dynamic",
            },
            "footage": {
                "squoosh_demo": {"path": "footage/squoosh-capture.mp4", "rights": "original_playwright_capture_squoosh_app"}
            },
            "sprites": {
                "result_bar": {
                    "kind": "bar_chart",
                    "size": [904, 440],
                    "params": {
                        "header": "REAL CAPTURE RESULT (MOZJPEG Q=75)",
                        "bars": [
                            {"label": "ORIGINAL PNG", "value": "3.99 MB", "ratio": 1.0},
                            {"label": "AFTER SQUOOSH", "value": "161 KB (-96%)", "ratio": 0.08, "accent": True},
                        ],
                        "footer": "LOCAL WEBASSEMBLY — ZERO CLOUD UPLOAD",
                    },
                },
                "close_card": {
                    "kind": "checklist_card",
                    "size": [904, 440],
                    "params": {
                        "header": "SQUOOSH.APP",
                        "rows": [
                            {"tag": "FREE", "title": "NO ACCOUNT OR WATERMARK", "sub": "RUNS LOCALLY IN YOUR BROWSER", "accent": True},
                            {"tag": "SAVE", "title": "FOLLOW BEYOND DEFAULT", "sub": "MORE REAL TOOL DEMOS"},
                        ],
                        "footer": "BEYOND DEFAULT  //  TOOL LAB",
                    },
                },
            },
            "thumbnail": {
                "kicker": "REAL TOOL DEMO  /  SQUOOSH",
                "headline_top": hook_headline[:22],
                "headline_bottom": "Real capture.",
                "highlight_width": 620,
                "hero_sprites": [{"asset": "result_bar", "position": [88, 650], "size": [904, 440]}],
                "pill_text": pill,
                "seed": 81 if variant == "hook-a" else 82,
            },
            "scenes": [
                {
                    "start": 0.0,
                    "duration": 4.5,
                    "theme": "dark_editorial",
                    "chrome": "minimal",
                    "chapter": "01 / HOOK",
                    "camera": 0.06,
                    "camera_ease": "ease_out",
                    "vignette": 0.24,
                    "transition": "cut",
                    "elements": [
                        {"type": "text", "position": [88, 225], "size": [904, 96], "text": hook_headline, "color": "accent", "face": "serif", "animation": "pop", "easing": "back_out", "ease_seconds": 0.32, "depth": 0.95},
                        {"type": "text", "position": [88, 345], "size": [904, 38], "text": hook_sub, "color": "paper", "face": "mono", "animation": "slide_left", "easing": "expo_out", "delay": 0.15, "depth": 0.85},
                        {"type": "sprite", "asset": "result_bar", "position": [88, 450], "size": [904, 440], "animation": "wipe_x", "easing": "expo_out", "delay": 0.2, "shadow": True, "depth": 1.1},
                    ],
                },
                {
                    "start": 4.5,
                    "duration": 9.0,
                    "theme": "paper",
                    "chrome": "minimal",
                    "chapter": "02 / REAL CAPTURE",
                    "camera": 0.03,
                    "camera_ease": "ease_out",
                    "vignette": 0.12,
                    "transition": "push_left",
                    "elements": [
                        {"type": "text", "position": [88, 205], "size": [904, 72], "text": "Open Squoosh.app.", "color": "ink", "face": "serif", "animation": "rise", "easing": "expo_out", "depth": 0.85},
                        {"type": "footage", "asset": "squoosh_demo", "position": [88, 330], "size": [904, 860], "animation": "static", "depth": 1.0},
                        {"type": "text", "position": [88, 1230], "size": [904, 32], "text": "REAL BROWSER CAPTURE // 3.99 MB -> 161 KB", "color": "muted", "face": "mono", "animation": "typewriter", "delay": 0.4, "ease_seconds": 1.2, "depth": 0.8},
                    ],
                },
                {
                    "start": 13.5,
                    "duration": 4.5,
                    "theme": "dark_editorial",
                    "chrome": "minimal",
                    "chapter": "03 / SAVE",
                    "camera": 0.04,
                    "camera_ease": "ease_out",
                    "vignette": 0.25,
                    "transition": "dissolve",
                    "elements": [
                        {"type": "text", "position": [88, 220], "size": [904, 86], "text": "Zero upload. Zero fee.", "color": "paper", "face": "serif", "animation": "pop", "easing": "back_out", "depth": 0.9},
                        {"type": "sprite", "asset": "close_card", "position": [88, 430], "size": [904, 440], "animation": "rise", "easing": "expo_out", "delay": 0.15, "shadow": True, "depth": 1.1},
                    ],
                },
            ],
            "narration": [
                {"start": 0.15, "text": hook_narration},
                {"start": 4.70, "text": "Drop your image into Squoosh dot app. It compresses locally right inside your browser with no upload."},
                {"start": 13.70, "text": "Save Squoosh for later and follow Beyond Default."},
            ],
            "audio": [
                {"at": 0.05, "effect": "thump"},
                {"at": 4.50, "effect": "whoosh"},
                {"at": 13.50, "effect": "shutter"},
                {"at": 13.80, "effect": "chime"},
            ],
            "publication_authorized": False,
        }
    )
    meta = {
        "creative_id": cid,
        "experiment_id": "exp-bd-f02-squoosh-hook-ab",
        "parent_creative_id": parent,
        "format_id": fmt,
        "profile_id": "beyond-default",
        "hypothesis": "Testing Result-First hook (F05) vs Pain/Expectation-Break hook (F08) on identical 18s real Squoosh capture.",
        "tested_variable": "opening_hook",
        "hook_text": hook_narration,
        "commercial_goal": "retention_and_follower_growth",
        "offer_ref": None,
    }
    return bp, meta


def build_cf_carousel() -> tuple[CarouselBlueprint, dict[str, Any]]:
    bp = CarouselBlueprint.model_validate(
        {
            "project_id": "cf-exp03-f01-geladeira-carousel",
            "format_id": "F01",
            "brand_label": "CANTO FUNCIONAL",
            "footer": "CANTO FUNCIONAL  /  COZINHA",
            "title": "Geladeira bagunçada? 4 zonas simples para parar de esquecer comida",
            "scope": "Carrossel problema-solução educativo sobre organização por zonas na geladeira, sem promessas comerciais ou links.",
            "palette": CF_PALETTE,
            "caption_body": "Abre a geladeira e sempre esquece comida no fundo? Dividir em 4 zonas simples resolve a bagunça visual em poucos minutos. Salva pra organizar hoje.",
            "hashtags": ["#CantoFuncional", "#OrganizacaoDeGeladeira", "#CozinhaPratica", "#CasaOrganizada"],
            "sources": [
                {"id": "SOLDTRACK-CASA-DEZ", "url": "https://soldtrack.io/blog/mais-vendidos-casa-tiktok-shop-brasil-dezembro-2026", "supports": "Alta demanda orgânica brasileira por organização de cozinha e geladeira em dez/2026."}
            ],
            "notes": ["Conteúdo educativo orgânico sem simulação de produto físico e sem oferta comercial ativa."],
            "sprites": {
                "zonas_flow": {
                    "kind": "flow_diagram",
                    "size": [904, 460],
                    "params": {
                        "header": "MAPA DAS 4 ZONAS",
                        "orientation": "vertical",
                        "steps": [
                            {"badge": "TOPO", "title": "PRONTOS E SOBRAS", "sub": "NA ALTURA DOS OLHOS", "fill": "accent"},
                            {"badge": "MEIO", "title": "LATICINIOS E POTES", "sub": "EMPILHADOS POR TAMANHO", "fill": "warm"},
                            {"badge": "BASE", "title": "GAVETA DE VERDURAS", "sub": "HIGIENIZADAS E SECAS", "fill": "paper"},
                        ],
                        "footer": "PORTA: MOLHOS E BEBIDAS",
                    },
                }
            },
            "slides": [
                {
                    "theme": "dark_editorial",
                    "chapter": "F01 / PROBLEMA",
                    "headline": "Geladeira cheia, mas voce esquece o que tem?",
                    "subheadline": "O problema quase nunca e falta de espaco — e falta de zona fixa.",
                    "body_lines": ["Arraste para ver o mapa das 4 zonas simples."],
                    "cta_pill": "ARRASTE PARA ORGANIZAR ->",
                },
                {
                    "theme": "paper",
                    "chapter": "ZONA 01 / TOPO",
                    "headline": "Prateleira de cima: consuma primeiro",
                    "subheadline": "Deixe marmitas e sobras na altura dos olhos.",
                    "body_lines": [
                        "O que fica escondido no fundo quase sempre vence antes da hora.",
                        "Potes transparentes ajudam a ver tudo de uma vez.",
                    ],
                },
                {
                    "theme": "spotlight",
                    "chapter": "ZONA 02 / MEIO",
                    "headline": "Meio: laticinios e uso diario",
                    "subheadline": "Agrupe itens de cafe da manha em uma cesta ou bandeja.",
                    "body_lines": [
                        "Puxar uma bandeja e mais rapido do que mover cinco potes soltos.",
                    ],
                },
                {
                    "theme": "dark_editorial",
                    "chapter": "ZONA 03 / BASE",
                    "headline": "Gaveta: verduras secas duram mais",
                    "subheadline": "Papel toalha no fundo absorve o excesso de umidade.",
                    "body_lines": [
                        "Mantenha frutas e folhas separadas em recipientes limpos.",
                    ],
                },
                {
                    "theme": "paper",
                    "chapter": "ZONA 04 / PORTA",
                    "headline": "Porta: molhos e bebidas",
                    "subheadline": "A porta varia mais de temperatura ao abrir.",
                    "body_lines": [
                        "Evite guardar alimentos muito sensiveis na porta.",
                    ],
                },
                {
                    "theme": "dark_editorial",
                    "chapter": "RESUMO",
                    "headline": "Salve o mapa das 4 zonas.",
                    "sprite": "zonas_flow",
                    "cta_pill": "SIGA @CANTOFUNCIONAL.BR",
                },
            ],
            "publication_authorized": False,
        }
    )
    meta = {
        "creative_id": "cf-exp03-f01-geladeira-carousel",
        "experiment_id": "exp-cf-f01-001",
        "parent_creative_id": None,
        "format_id": "F01",
        "profile_id": "canto-funcional-br",
        "hypothesis": "Carrossel problema-solução de 6 slides sobre geladeira gera maior taxa de salvamento por visualização que vídeo explicativo longo.",
        "tested_variable": "format_carousel_f01_vs_video",
        "hook_text": "Geladeira cheia, mas você esquece o que tem?",
        "commercial_goal": "organic_saves_and_followers_pre_eligibility",
        "offer_ref": None,
    }
    return bp, meta


def build_cf_cabos_variant(variant: str) -> tuple[EpisodeBlueprint, dict[str, Any]]:
    """F13: Identical 18s 3-step saveable microtutorial on desk cable organization, varying EXCLUSIVELY the initial hook."""
    if variant == "hook-a":
        cid = "cf-exp04a-f13-cabos-hook-a"
        parent = None
        hook_title = "Fios embolados na mesa?"
        hook_narration = "Fios embolados na mesa? Resolva em três passos simples."
        title = "Microtutorial Cabos — Hook A (Dor Direta)"
        caption = "Fios embolados embaixo da mesa? 3 passos simples para deixar o cantinho limpo hoje. Salve e siga o Canto Funcional."
        pill = "RESOLVA EM 3 PASSOS"
    else:
        cid = "cf-exp04b-f13-cabos-hook-b"
        parent = "cf-exp04a-f13-cabos-hook-a"
        hook_title = "Salve esse guia de 3 passos."
        hook_narration = "Salve esse guia de três passos para organizar seus cabos."
        title = "Microtutorial Cabos — Hook B (Checklist Guardável)"
        caption = "Salve esse guia de 3 passos para organizar os cabos da sua mesa sem gastar quase nada. Siga o Canto Funcional."
        pill = "GUIA DE 3 PASSOS"

    bp = EpisodeBlueprint.model_validate(
        {
            "schema_version": "1.0",
            "episode_num": "104",
            "project_id": cid,
            "brand_label": "CANTO FUNCIONAL",
            "title": title,
            "scope": "Microtutorial guardável de 3 passos para organização de cabos domésticos, sem promessa comercial ou marca específica.",
            "footer": "CANTO FUNCIONAL  /  MICROTUTORIAL",
            "duration": 18,
            "fps": 30,
            "resolution": [1080, 1920],
            "palette": CF_PALETTE,
            "caption_body": caption,
            "hashtags": ["#CantoFuncional", "#OrganizacaoDeMesa", "#DicasDeCasa", "#HomeOfficePratico"],
            "sources": [
                {"id": "SOLDTRACK-TOP-CASA", "url": "https://soldtrack.io/top/casa", "supports": "Contexto de demanda brasileira por organização doméstica acessível."},
                {"id": "SOLDTRACK-CASA-DEZ", "url": "https://soldtrack.io/blog/mais-vendidos-casa-tiktok-shop-brasil-dezembro-2026", "supports": "Parcial de dezembro/2026 confirmando tração na categoria Casa no Brasil."},
            ],
            "notes": [
                "Experimento controlado de hook A/B: cenas 2-3, passos e fatos são 100% idênticos entre Hook A e Hook B.",
                "Conteúdo educativo orgânico sem oferta comercial ativa.",
            ],
            "progress_bar": True,
            "grain_animated": False,
            "narration_config": {
                "engine": "kokoro",
                "voice": "pf_dora",
                "speed": 0.99,
                "lang_code": "p",
                "asr_language": "pt",
                "caption_style": "kinetic",
            },
            "soundtrack": {
                "preset": "kinetic_pulse",
                "bed_gain": 0.013,
                "target_lufs": -16.0,
                "true_peak_db": -1.5,
                "sound_design": "dynamic",
            },
            "sprites": {
                "steps_cabos": {
                    "kind": "flow_diagram",
                    "size": [904, 520],
                    "params": {
                        "header": "3 PASSOS PARA ORGANIZAR CABOS",
                        "orientation": "vertical",
                        "steps": [
                            {"badge": "01", "title": "SEPARE E IDENTIFIQUE", "sub": "TIRE O QUE NAO USA E ETIQUETE", "fill": "accent"},
                            {"badge": "02", "title": "AGRUPE POR CAMINHO", "sub": "JUNTAR FIOS COM VELCRO OU PRESILHA", "fill": "warm"},
                            {"badge": "03", "title": "TIRE DO CHAO", "sub": "FIXE O FILTRO EMBAIXO DO TAMPO", "fill": "paper"},
                        ],
                        "footer": "LIMPEZA DO CHAO MUITO MAIS FACIL",
                    },
                },
                "close_cabos": {
                    "kind": "checklist_card",
                    "size": [904, 440],
                    "params": {
                        "header": "MESA LIMPA EM 10 MINUTOS",
                        "rows": [
                            {"tag": "PASSO 1-3", "title": "ETIQUETE -> AGRUPE -> ELEVE", "sub": "MENOS POEIRA E ZERO NOS", "accent": True},
                            {"tag": "SALVE", "title": "SIGA CANTO FUNCIONAL", "sub": "IDEIAS PRATICAS TODO DIA"},
                        ],
                        "footer": "CANTO FUNCIONAL  //  ORGANIZACAO",
                    },
                },
            },
            "thumbnail": {
                "kicker": "MICROTUTORIAL  /  3 PASSOS",
                "headline_top": hook_title[:24],
                "headline_bottom": "Sem bagunca.",
                "highlight_width": 580,
                "hero_sprites": [{"asset": "steps_cabos", "position": [88, 630], "size": [904, 520]}],
                "pill_text": pill,
                "seed": 91 if variant == "hook-a" else 92,
            },
            "scenes": [
                {
                    "start": 0.0,
                    "duration": 4.5,
                    "theme": "dark_editorial",
                    "chrome": "minimal",
                    "chapter": "01 / HOOK",
                    "camera": 0.06,
                    "camera_ease": "ease_out",
                    "vignette": 0.24,
                    "transition": "cut",
                    "elements": [
                        {"type": "text", "position": [88, 225], "size": [904, 92], "text": hook_title, "color": "paper", "face": "serif", "animation": "pop", "easing": "back_out", "ease_seconds": 0.34, "depth": 0.9},
                        {"type": "highlight", "position": [88, 332], "size": [480, 14], "color": "accent", "animation": "reveal", "easing": "expo_out", "delay": 0.16, "depth": 0.9},
                        {"type": "sprite", "asset": "steps_cabos", "position": [88, 420], "size": [904, 520], "animation": "slide_left", "easing": "expo_out", "delay": 0.2, "shadow": True, "depth": 1.1},
                    ],
                },
                {
                    "start": 4.5,
                    "duration": 9.0,
                    "theme": "paper",
                    "chrome": "minimal",
                    "chapter": "02 / 3 PASSOS",
                    "camera": 0.04,
                    "camera_pan": [-10, 0],
                    "camera_ease": "ease_out",
                    "vignette": 0.14,
                    "transition": "push_left",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 86], "text": "Faca nessa ordem.", "color": "ink", "face": "serif", "animation": "rise", "easing": "expo_out", "depth": 0.85},
                        {"type": "sprite", "asset": "steps_cabos", "position": [88, 395], "size": [904, 520], "animation": "wipe_x", "easing": "expo_out", "ease_seconds": 0.45, "shadow": True, "depth": 1.1},
                    ],
                },
                {
                    "start": 13.5,
                    "duration": 4.5,
                    "theme": "dark_editorial",
                    "chrome": "minimal",
                    "chapter": "03 / SALVE",
                    "camera": 0.045,
                    "camera_ease": "ease_out",
                    "vignette": 0.26,
                    "transition": "dissolve",
                    "elements": [
                        {"type": "text", "position": [88, 220], "size": [904, 86], "text": "Cantinho organizado.", "color": "paper", "face": "serif", "animation": "pop", "easing": "back_out", "depth": 0.9},
                        {"type": "sprite", "asset": "close_cabos", "position": [88, 430], "size": [904, 440], "animation": "rise", "easing": "expo_out", "delay": 0.15, "shadow": True, "depth": 1.1},
                    ],
                },
            ],
            "narration": [
                {"start": 0.15, "text": hook_narration},
                {"start": 4.70, "text": "Primeiro, tire os cabos que não usa. Depois, junte os fios e prenda o filtro na mesa."},
                {"start": 13.70, "text": "Salve esse passo a passo e siga o Canto Funcional."},
            ],
            "audio": [
                {"at": 0.05, "effect": "thump"},
                {"at": 4.50, "effect": "whoosh"},
                {"at": 13.50, "effect": "shutter"},
                {"at": 13.80, "effect": "chime"},
            ],
            "publication_authorized": False,
        }
    )
    meta = {
        "creative_id": cid,
        "experiment_id": "exp-cf-f13-cabos-hook-ab",
        "parent_creative_id": parent,
        "format_id": "F13",
        "profile_id": "canto-funcional-br",
        "hypothesis": "Testar hook de dor direta (Hook A) vs hook de checklist guardável (Hook B) no mesmo microtutorial de 18s.",
        "tested_variable": "opening_hook",
        "hook_text": hook_narration,
        "commercial_goal": "saves_and_follower_growth_pre_eligibility",
        "offer_ref": None,
    }
    return bp, meta


def run_video_experiment(bp: EpisodeBlueprint, exp_meta: dict[str, Any], campaign_id: str, ep_dir: Path, dst_dir: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    ep_dir.mkdir(parents=True, exist_ok=True)
    (ep_dir / "blueprint.json").write_text(bp.model_dump_json(indent=2), encoding="utf-8")
    compile_metadata(bp, ep_dir)
    build_assets(bp, ep_dir)
    build_audio(bp, ep_dir)
    build_sheet(bp, ep_dir)
    render_video(bp, ep_dir)
    qa = run_qa(
        bp,
        ep_dir,
        visual_review_note=f"Experimental batch-001 ({exp_meta['creative_id']}): contact sheet and thumbnail generated for operator review.",
    )
    compute_s = round(time.perf_counter() - t0, 3)

    deadline = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat().replace("+00:00", "Z")
    brief = {
        "schema_version": "1.0",
        "job_id": f"{exp_meta['creative_id']}-review-prep",
        "operation_id": "publication_preparation",
        "campaign_id": campaign_id,
        "experiment_id": exp_meta["experiment_id"],
        "format_id": exp_meta["format_id"],
        "status": "pending",
        "publication_authorized": False,
        "bundle_path": str(dst_dir),
        "mp4_sha256": qa["sha256"]["final.mp4"],
        "deadline": deadline,
        "max_paid_cost": 0,
    }
    (ep_dir / "muse-publication-brief.json").write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")

    dst_dir.mkdir(parents=True, exist_ok=True)
    for fn in (
        "final.mp4",
        "contact-sheet.png",
        "thumbnail.png",
        "script.txt",
        "caption.txt",
        "sources.json",
        "rights.json",
        "qa.json",
        "asr-transcript.json",
        "narration-meta.json",
        "muse-publication-brief.json",
        "blueprint.json",
    ):
        src_f = ep_dir / fn
        if src_f.exists():
            shutil.copy2(src_f, dst_dir / fn)

    record = {
        **exp_meta,
        "compute_seconds": compute_s,
        "human_intervention_seconds": None,
        "artifact_dir": str(dst_dir),
        "qa_gate_state": qa["gate_state"],
        "lufs": qa["audio"]["integrated_lufs"],
        "true_peak_dbfs": qa["audio"]["true_peak_dbfs"],
        "asr_similarity": qa["audio"]["final_mix_whisper_token_similarity"],
        "mp4_sha256": sha256_file(dst_dir / "final.mp4"),
        "blocking_issues": qa["quality_intelligence"]["deterministic_checks"]["blocking_issues"],
    }
    (dst_dir / "experiment.json").write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return record


def main() -> None:
    LOCAL_WORK.mkdir(parents=True, exist_ok=True)
    EXCHANGE_OUT.mkdir(parents=True, exist_ok=True)
    conn = init_experiment_tables()
    results: list[dict[str, Any]] = []

    # 1. Beyond Default F10 Carousel
    print("=== 1/6 Beyond Default F10 Carousel ===", flush=True)
    bp1, meta1 = build_bd_carousel()
    dst1 = EXCHANGE_OUT / meta1["creative_id"]
    qa1 = render_carousel(bp1, dst1, campaign_id="beyond-default")
    rec1 = {**meta1, "compute_seconds": qa1["render_seconds"], "human_intervention_seconds": None, "artifact_dir": str(dst1), "qa_gate_state": qa1["gate_state"], "slide_count": qa1["slide_count"]}
    (dst1 / "experiment.json").write_text(json.dumps(rec1, indent=2, ensure_ascii=False), encoding="utf-8")
    register_experiment_creative(conn, rec1)
    results.append(rec1)
    print("  OK:", rec1["creative_id"], rec1["qa_gate_state"], f"{rec1['compute_seconds']}s", flush=True)

    # 2. Canto Funcional F01 Carousel
    print("=== 2/6 Canto Funcional F01 Carousel ===", flush=True)
    bp2, meta2 = build_cf_carousel()
    dst2 = EXCHANGE_OUT / meta2["creative_id"]
    qa2 = render_carousel(bp2, dst2, campaign_id="shop-factory-br-canto-funcional")
    rec2 = {**meta2, "compute_seconds": qa2["render_seconds"], "human_intervention_seconds": None, "artifact_dir": str(dst2), "qa_gate_state": qa2["gate_state"], "slide_count": qa2["slide_count"]}
    (dst2 / "experiment.json").write_text(json.dumps(rec2, indent=2, ensure_ascii=False), encoding="utf-8")
    register_experiment_creative(conn, rec2)
    results.append(rec2)
    print("  OK:", rec2["creative_id"], rec2["qa_gate_state"], f"{rec2['compute_seconds']}s", flush=True)

    # 3 & 4. Beyond Default Squoosh Real Demo (Hook A & Hook B)
    for idx, var in enumerate(("hook-a", "hook-b"), start=3):
        ep_dir = LOCAL_WORK / f"bd-squoosh-{var}"
        bp, meta = build_bd_squoosh_variant(var, ep_dir)
        dst = EXCHANGE_OUT / meta["creative_id"]
        exp_f = dst / "experiment.json"
        if exp_f.exists():
            rec = json.loads(exp_f.read_text(encoding="utf-8"))
            print(f"=== {idx}/6 Beyond Default Squoosh ({var}) [reused] ===", rec["qa_gate_state"], flush=True)
        else:
            print(f"=== {idx}/6 Beyond Default Squoosh ({var}) ===", flush=True)
            rec = run_video_experiment(bp, meta, "beyond-default", ep_dir, dst)
            print("  OK:", rec["creative_id"], rec["qa_gate_state"], "lufs=", rec["lufs"], "asr=", rec["asr_similarity"], "blocking=", rec["blocking_issues"], flush=True)
        register_experiment_creative(conn, rec)
        results.append(rec)

    # 5 & 6. Canto Funcional Microtutorial Cabos (Hook A & Hook B)
    for idx, var in enumerate(("hook-a", "hook-b"), start=5):
        print(f"=== {idx}/6 Canto Funcional Cabos ({var}) ===", flush=True)
        ep_dir = LOCAL_WORK / f"cf-cabos-{var}"
        bp, meta = build_cf_cabos_variant(var)
        rec = run_video_experiment(bp, meta, "shop-factory-br-canto-funcional", ep_dir, EXCHANGE_OUT / meta["creative_id"])
        register_experiment_creative(conn, rec)
        results.append(rec)
        print("  OK:", rec["creative_id"], rec["qa_gate_state"], "lufs=", rec["lufs"], "asr=", rec["asr_similarity"], "blocking=", rec["blocking_issues"], flush=True)

    # Save batch manifest + unified non-duplicating distribution calendar
    (EXCHANGE_OUT / "experiment-manifest.json").write_text(
        json.dumps(
            {
                "batch_id": "batch-001",
                "publication_authorized": False,
                "causal_claim_allowed": False,
                "methodological_note": "Organic non-randomized tests; metrics must preserve source, window, denominator, and nulls without causal attribution.",
                "creatives_count": len(results),
                "creatives": results,
                "sqlite_experiments_total": len(list_experiments(conn)),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    calendar = [
        {"day": 1, "profile": "beyond-default", "creative_id": "bd-exp01-f10-tools-carousel", "source_pool": "batch-001", "format": "F10", "note": "Carrossel nativo 6 PNGs (sem duplicar estoque)"},
        {"day": 1, "profile": "canto-funcional-br", "creative_id": "canto-funcional-001-regra-bancada", "source_pool": "launch-001 (v2 corrigido)", "format": "A_dica_pratica", "note": "Reuso do estoque corrigido"},
        {"day": 2, "profile": "beyond-default", "creative_id": "bd-exp02a-f02-squoosh-hook-a", "source_pool": "batch-001", "format": "F05", "note": "Hook A (resultado primeiro) — aguardar 48h antes de publicar Hook B"},
        {"day": 2, "profile": "canto-funcional-br", "creative_id": "cf-exp03-f01-geladeira-carousel", "source_pool": "batch-001", "format": "F01", "note": "Carrossel problema-solução 6 PNGs"},
        {"day": 3, "profile": "beyond-default", "creative_id": "episode-005", "source_pool": "estoque existente (ep 005-013)", "format": "doc_editorial", "note": "Reuso controlado do estoque existente"},
        {"day": 3, "profile": "canto-funcional-br", "creative_id": "cf-exp04a-f13-cabos-hook-a", "source_pool": "batch-001", "format": "F13", "note": "Hook A (dor direta) — aguardar 48h antes de publicar Hook B"},
        {"day": 4, "profile": "beyond-default", "creative_id": "bd-exp02b-f02-squoosh-hook-b", "source_pool": "batch-001", "format": "F08", "note": "Hook B (quebra de expectativa) — espaçado 48h do Hook A"},
        {"day": 4, "profile": "canto-funcional-br", "creative_id": "canto-funcional-002-quarto-compacto", "source_pool": "launch-001 (v2 corrigido)", "format": "B_apto_pequeno", "note": "Reuso do estoque corrigido"},
        {"day": 5, "profile": "beyond-default", "creative_id": "episode-013", "source_pool": "estoque existente (ep 005-013)", "format": "doc_editorial", "note": "Reuso controlado do estoque existente"},
        {"day": 5, "profile": "canto-funcional-br", "creative_id": "cf-exp04b-f13-cabos-hook-b", "source_pool": "batch-001", "format": "F13", "note": "Hook B (checklist guardável) — espaçado 48h do Hook A"},
        {"day": 6, "profile": "canto-funcional-br", "creative_id": "canto-funcional-003-potes-hermeticos", "source_pool": "launch-001 (v2 corrigido)", "format": "C_categoria_util", "note": "Reuso do estoque corrigido"},
    ]
    (EXCHANGE_OUT / "distribution-calendar.json").write_text(
        json.dumps({"publication_authorized": False, "anti_duplication_rule": "Variantes A/B de hook são espaçadas >=48h e nunca duplicam o mesmo arquivo.", "schedule": calendar}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    cal_md = ["# Calendário de Distribuição — Batch 001 + Estoque Existente", "", "`publication_authorized: false` — nenhuma publicação automática. Variantes de hook A/B espaçadas em 48h para evitar duplicação.", "", "| Dia | Perfil | Criativo | Origem | Formato | Regra / Nota |", "|---:|---|---|---|---|---|"]
    for item in calendar:
        cal_md.append(f"| Dia {item['day']} | `{item['profile']}` | `{item['creative_id']}` | {item['source_pool']} | `{item['format']}` | {item['note']} |")
    (EXCHANGE_OUT / "distribution-calendar.md").write_text("\n".join(cal_md) + "\n", encoding="utf-8")
    print("\n=== Batch 001 Complete ===")


if __name__ == "__main__":
    main()
