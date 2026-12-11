"""Phase 4 Comparative Pilot Builder: Baseline Ep.001 vs Version A (Cinematic) vs Version B (Dynamic)."""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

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
from scripts.visual_factory.asset_factory import generate_assets

EXCHANGE_SPRINT = Path(r"G:\Meu Drive\NEXUS_EXCHANGE\artifacts\beyond-default\quality-sprint-01")
BASELINE_EP001 = Path(r"G:\Meu Drive\NEXUS_EXCHANGE\artifacts\beyond-default\episode-001")
LOCAL_WORK = ROOT / "data/quality-sprint-01"

SHARED_SOURCES = [
    {
        "id": "MDN-INTERNET",
        "url": "https://developer.mozilla.org/en-US/docs/Learn_web_development/Getting_started/Web_standards/How_the_web_works",
        "supports": "Browser and server roles, DNS and request/response overview.",
    },
    {
        "id": "DNS-CACHE",
        "url": "https://www.cloudflare.com/learning/dns/what-is-dns/",
        "supports": "DNS lookups map names to addresses when needed; caching can avoid repeat lookups.",
    },
    {
        "id": "HTTP-CONNECTION",
        "url": "https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Overview",
        "supports": "HTTP connection reuse and request/response mechanics.",
    },
    {
        "id": "HTTPS",
        "url": "https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Evolution_of_HTTP",
        "supports": "HTTPS protects HTTP over TLS; HTTP/3 uses QUIC rather than implying every request uses TCP.",
    },
    {
        "id": "PACKETS",
        "url": "https://www.cloudflare.com/learning/network-layer/how-does-the-internet-work/",
        "supports": "Routers forward packets between networks; diagram illustrates a possible route.",
    },
    {
        "id": "MDN-RENDER",
        "url": "https://developer.mozilla.org/en-US/docs/Learn_web_development/Getting_started/Web_standards/How_browsers_load_websites",
        "supports": "HTML parsing, additional resources and construction of the visible page.",
    },
]

SHARED_NOTES = [
    "Baseline comparison against published Beyond Default Episode 001 using identical verified facts.",
    "Timing and network topology are illustrative; no quantitative performance claims.",
    "Editorial illustrations generated locally via segmind/SSD-1B (Apache-2.0) with no real-person likeness.",
]


def ensure_editorial_art(art_dir: Path) -> dict[str, Any]:
    """Generate 3 cohesive Beyond Default editorial illustrations via local SSD-1B (Apache-2.0)."""
    art_dir.mkdir(parents=True, exist_ok=True)
    neg = "text, watermark, logo, letters, numbers, blurry, cartoon, anime, cluttered, neon cyberpunk, oversaturated"
    jobs = [
        {
            "id": "art_click_relay",
            "output_path": str(art_dir / "art_click_relay.png"),
            "prompt": (
                "minimalist editorial still life photography of sleek dark matte obsidian fiber optic prism "
                "with a single crisp warm chartreuse light pulse traveling inside glass conduit on dark slate desk, "
                "soft architectural studio rim lighting, shallow depth of field, magazine documentary art direction"
            ),
            "negative_prompt": neg,
            "seed": 1011,
            "width": 768,
            "height": 512,
            "steps": 22,
            "guidance_scale": 7.5,
        },
        {
            "id": "art_tls_vault",
            "output_path": str(art_dir / "art_tls_vault.png"),
            "prompt": (
                "minimalist editorial 3d macro studio still life of a precision dark anodized aluminum mechanical padlock "
                "and optical glass lens resting on warm cream textured paper, subtle lime green light refraction, "
                "clean architectural shadows, tactile documentary design"
            ),
            "negative_prompt": neg,
            "seed": 2022,
            "width": 768,
            "height": 512,
            "steps": 22,
            "guidance_scale": 7.5,
        },
        {
            "id": "art_packet_atlas",
            "output_path": str(art_dir / "art_packet_atlas.png"),
            "prompt": (
                "minimalist architectural cutaway model of dark slate ocean floor and glowing thin chartreuse fiber optic "
                "cables curving across minimalist terrain blocks, tactile paper and metal diorama aesthetic, "
                "moody museum lighting, editorial documentary illustration"
            ),
            "negative_prompt": neg,
            "seed": 3033,
            "width": 768,
            "height": 512,
            "steps": 22,
            "guidance_scale": 7.5,
        },
    ]
    return generate_assets(jobs)


def build_version_a_blueprint(art_dir: Path, ep_dir: Path) -> EpisodeBlueprint:
    """Version A: Cinematic Mini-Documentary (40s, 6 acts, warm depth, parallax, Kokoro am_michael)."""
    raw_dir = ep_dir / "raw_art"
    raw_dir.mkdir(parents=True, exist_ok=True)
    for name in ("art_click_relay.png", "art_tls_vault.png", "art_packet_atlas.png"):
        shutil.copy2(art_dir / name, raw_dir / name)

    bp_dict = {
        "schema_version": "1.0",
        "episode_num": "001",
        "project_id": "beyond-default-ep001-version-a-cinematic",
        "title": "What actually happens when you click a link? (Version A — Cinematic)",
        "scope": "Typical HTTPS navigation to a web page; cache, connection reuse, alternative transports and non-page responses are possible.",
        "footer": "FIELD NOTES  /  NETWORKS",
        "duration": 43,
        "fps": 30,
        "resolution": [1080, 1920],
        "palette": {"paper": "#e9e4d5", "ink": "#1b2324", "muted": "#515b55", "accent": "#c8ff00"},
        "caption_body": "What actually happens when you click a link? Follow one browser request from a web address to the pixels on your screen.",
        "hashtags": ["#BeyondDefault", "#HowTheInternetWorks", "#WebExplained"],
        "sources": SHARED_SOURCES,
        "notes": SHARED_NOTES,
        "progress_bar": True,
        "grain_animated": True,
        "narration_config": {
            "engine": "kokoro",
            "voice": "am_michael",
            "speed": 1.03,
            "caption_style": "kinetic",
        },
        "soundtrack": {
            "preset": "cinematic_doc",
            "bed_gain": 0.015,
            "target_lufs": -16.0,
            "true_peak_db": -1.5,
            "sound_design": "cinematic",
        },
        "sprites": {
            "hero_relay": {
                "kind": "media_frame",
                "size": [904, 580],
                "params": {"path": "raw_art/art_click_relay.png", "frameless": True, "cover": True, "radius": 22, "border": False},
            },
            "dns_dossier": {
                "kind": "dossier_card",
                "size": [904, 520],
                "params": {
                    "tab": "02 // DNS",
                    "headline": "NAME TO ADDRESS",
                    "box_title": "DOMAIN LOOKUP",
                    "lines": ["1. CHECK BROWSER CACHE", "2. QUERY DNS RESOLVER", "3. RETURN IP ADDRESS"],
                    "footer": "SKIPPED WHEN ALREADY CACHED",
                },
            },
            "ip_cutout": {
                "kind": "torn_cutout",
                "size": [360, 124],
                "params": {"text": "IP ADDRESS", "sub": "NUMERIC ROUTE", "fill": "accent", "size": 40},
            },
            "hero_tls": {
                "kind": "media_frame",
                "size": [904, 580],
                "params": {"path": "raw_art/art_tls_vault.png", "frameless": True, "cover": True, "radius": 22, "border": False},
            },
            "tls_shield": {
                "kind": "tech_device",
                "size": [270, 270],
                "params": {"device": "shield", "label": "HTTPS", "sub": "TLS LOCK"},
            },
            "packet_map": {
                "kind": "map_panel",
                "size": [904, 520],
                "params": {
                    "header": "ILLUSTRATIVE PACKET RELAY",
                    "nodes": [
                        {"x": 165, "y": 295, "label": "BROWSER", "sub": "REQUEST", "color": "paper", "w": 185, "h": 82},
                        {"x": 452, "y": 195, "label": "ROUTERS", "sub": "HOP BY HOP", "color": "accent", "w": 195, "h": 82},
                        {"x": 740, "y": 315, "label": "SERVER", "sub": "ORIGIN", "color": "paper", "w": 185, "h": 82},
                    ],
                    "edges": [
                        {"from": 0, "to": 1, "color": "accent", "width": 7, "label": "PACKETS"},
                        {"from": 1, "to": 2, "color": "accent", "width": 7, "label": "FORWARD"},
                    ],
                    "footer": "ROUTERS PASS PACKETS NETWORK TO NETWORK",
                },
            },
            "packet_chip": {
                "kind": "torn_cutout",
                "size": [220, 88],
                "params": {"text": "PACKET", "fill": "accent", "size": 30},
            },
            "response_flow": {
                "kind": "flow_diagram",
                "size": [904, 520],
                "params": {
                    "header": "SERVER RESPONSE",
                    "orientation": "vertical",
                    "steps": [
                        {"badge": "01", "title": "HTML ARRIVES FIRST", "sub": "DOCUMENT STRUCTURE", "fill": "accent"},
                        {"badge": "02", "title": "STYLES & SCRIPTS", "sub": "FETCHED AS NEEDED", "fill": "warm"},
                        {"badge": "03", "title": "LAYOUT & PAINT", "sub": "PIXELS ON SCREEN", "fill": "paper"},
                    ],
                    "footer": "TYPICAL WEB PAGE NAVIGATION",
                },
            },
            "closing_card": {
                "kind": "checklist_card",
                "size": [904, 480],
                "params": {
                    "header": "ONE CLICK. FULL RELAY.",
                    "rows": [
                        {"tag": "ROUTE", "title": "DNS + ENCRYPTED LINK", "sub": "FINDS THE SERVER AND LOCKS TRAFFIC", "accent": True},
                        {"tag": "RENDER", "title": "PACKETS TO PIXELS", "sub": "HTML PARSED AND DRAWN IN MILLISECONDS"},
                    ],
                    "footer": "BEYOND DEFAULT  //  FIELD NOTES",
                },
            },
        },
        "thumbnail": {
            "kicker": "FIELD NOTE  /  NETWORKS",
            "headline_top": "Behind",
            "headline_bottom": "the click.",
            "highlight_width": 640,
            "hero_sprites": [{"asset": "hero_relay", "position": [88, 630], "size": [904, 580]}],
            "pill_text": "WHAT HAPPENS IN A BLINK",
            "seed": 41,
        },
        "scenes": [
            {
                "start": 0.0,
                "duration": 6.5,
                "theme": "dark_editorial",
                "chrome": "minimal",
                "chapter": "01 / THE CLICK",
                "camera": 0.065,
                "camera_pan": [0, -14],
                "camera_focus": [0.5, 0.48],
                "camera_ease": "ease_out",
                "vignette": 0.28,
                "transition": "cut",
                "elements": [
                    {"type": "text", "position": [88, 224], "size": [904, 96], "text": "Behind the click.", "color": "paper", "face": "serif", "animation": "rise", "easing": "ease_out", "ease_seconds": 0.55, "fade_in": True, "depth": 0.85},
                    {"type": "highlight", "position": [88, 336], "size": [420, 14], "color": "accent", "animation": "reveal", "easing": "expo_out", "delay": 0.25, "depth": 0.85},
                    {"type": "sprite", "asset": "hero_relay", "position": [88, 430], "size": [904, 580], "animation": "zoom_in", "shadow": True, "fade_in": True, "ease_seconds": 0.65, "depth": 1.05},
                    {"type": "text", "position": [88, 1080], "size": [904, 34], "text": "ONE CLICK TRIGGERS A SILENT GLOBAL RELAY", "color": "accent", "face": "mono", "animation": "typewriter", "delay": 1.1, "ease_seconds": 1.6, "depth": 0.7},
                ],
            },
            {
                "start": 6.5,
                "duration": 7.5,
                "theme": "spotlight",
                "chrome": "minimal",
                "chapter": "02 / DNS LOOKUP",
                "camera": 0.05,
                "camera_pan": [-16, 0],
                "camera_focus": [0.46, 0.50],
                "camera_ease": "ease_in_out",
                "vignette": 0.18,
                "transition": "dissolve",
                "elements": [
                    {"type": "text", "position": [88, 220], "size": [904, 92], "text": "Name to address.", "color": "ink", "face": "serif", "animation": "rise", "easing": "ease_out", "fade_in": True, "depth": 0.8},
                    {"type": "highlight", "position": [88, 326], "size": [470, 16], "color": "accent", "animation": "reveal", "easing": "expo_out", "delay": 0.2, "depth": 0.8},
                    {"type": "sprite", "asset": "dns_dossier", "position": [88, 430], "size": [904, 520], "animation": "slide_left", "easing": "ease_out", "ease_seconds": 0.55, "shadow": True, "rotation": -1.0, "depth": 1.0},
                    {"type": "sprite", "asset": "ip_cutout", "position": [610, 910], "size": [360, 124], "animation": "pop", "easing": "back_out", "delay": 2.3, "shadow": True, "rotation": 2.2, "depth": 1.35},
                ],
            },
            {
                "start": 14.0,
                "duration": 7.5,
                "theme": "dark_editorial",
                "chrome": "minimal",
                "chapter": "03 / ENCRYPTION",
                "camera": 0.06,
                "camera_pan": [14, -10],
                "camera_focus": [0.54, 0.48],
                "camera_ease": "breathe",
                "vignette": 0.28,
                "transition": "zoom_through",
                "elements": [
                    {"type": "text", "position": [88, 220], "size": [904, 92], "text": "Locked in transit.", "color": "paper", "face": "serif", "animation": "rise", "easing": "ease_out", "fade_in": True, "depth": 0.85},
                    {"type": "sprite", "asset": "hero_tls", "position": [88, 400], "size": [904, 580], "animation": "zoom_in", "shadow": True, "fade_in": True, "depth": 1.0},
                    {"type": "sprite", "asset": "tls_shield", "position": [700, 820], "size": [270, 270], "animation": "pop", "easing": "back_out", "delay": 1.8, "shadow": True, "depth": 1.4},
                    {"type": "text", "position": [88, 1085], "size": [600, 32], "text": "HTTPS PROTECTS THE REQUEST", "color": "accent", "face": "mono", "animation": "slide_right", "delay": 2.1, "depth": 0.75},
                ],
            },
            {
                "start": 21.5,
                "duration": 7.5,
                "theme": "warm_slate",
                "chrome": "minimal",
                "chapter": "04 / PACKETS",
                "camera": 0.05,
                "camera_pan": [22, 0],
                "camera_focus": [0.52, 0.50],
                "camera_ease": "ease_in_out",
                "vignette": 0.22,
                "transition": "push_left",
                "elements": [
                    {"type": "text", "position": [88, 220], "size": [904, 92], "text": "Packets in motion.", "color": "paper", "face": "serif", "animation": "rise", "easing": "ease_out", "fade_in": True, "depth": 0.8},
                    {"type": "sprite", "asset": "packet_map", "position": [88, 415], "size": [904, 520], "animation": "wipe_x", "easing": "expo_out", "ease_seconds": 0.65, "shadow": True, "depth": 1.0},
                    {"type": "sprite", "asset": "packet_chip", "position": [160, 890], "size": [220, 88], "animation": "travel", "destination": [720, 890], "travel_seconds": 3.4, "delay": 1.4, "easing": "ease_out", "shadow": True, "depth": 1.35},
                ],
            },
            {
                "start": 29.0,
                "duration": 7.0,
                "theme": "paper",
                "chrome": "minimal",
                "chapter": "05 / RESPONSE",
                "camera": 0.05,
                "camera_pan": [0, 14],
                "camera_focus": [0.5, 0.52],
                "camera_ease": "ease_out",
                "vignette": 0.14,
                "transition": "push_up",
                "elements": [
                    {"type": "text", "position": [88, 220], "size": [904, 92], "text": "Back comes HTML.", "color": "ink", "face": "serif", "animation": "rise", "easing": "ease_out", "fade_in": True, "depth": 0.85},
                    {"type": "highlight", "position": [88, 326], "size": [490, 16], "color": "accent", "animation": "reveal", "easing": "expo_out", "delay": 0.25, "depth": 0.85},
                    {"type": "sprite", "asset": "response_flow", "position": [88, 430], "size": [904, 520], "animation": "wipe_y", "easing": "expo_out", "ease_seconds": 0.6, "shadow": True, "depth": 1.05},
                ],
            },
            {
                "start": 36.0,
                "duration": 7.0,
                "theme": "dark_editorial",
                "chrome": "minimal",
                "chapter": "06 / RENDER",
                "camera": 0.045,
                "camera_pan": [0, -10],
                "camera_focus": [0.5, 0.5],
                "camera_ease": "ease_out",
                "vignette": 0.26,
                "transition": "dissolve",
                "elements": [
                    {"type": "text", "position": [88, 220], "size": [904, 92], "text": "From code to pixels.", "color": "paper", "face": "serif", "animation": "rise", "easing": "ease_out", "fade_in": True, "depth": 0.85},
                    {"type": "highlight", "position": [88, 326], "size": [540, 16], "color": "accent", "animation": "reveal", "easing": "expo_out", "delay": 0.2, "depth": 0.85},
                    {"type": "sprite", "asset": "closing_card", "position": [88, 445], "size": [904, 480], "animation": "pop", "easing": "back_out", "ease_seconds": 0.55, "delay": 0.35, "shadow": True, "depth": 1.1},
                ],
            },
        ],
        "narration": [
            {"start": 0.25, "text": "You click a link, and a page appears. What actually happened in that blink?"},
            {"start": 6.75, "text": "First, your browser needs a real address. Unless it's cached, DNS translates that name into numbers."},
            {"start": 14.25, "text": "Next, it opens or reuses a connection. With HTTPS, your request is locked in transit."},
            {"start": 21.75, "text": "That request splits into packets. Routers relay them across networks toward the destination server."},
            {"start": 29.25, "text": "The server answers back. For a web page, that response usually begins with HTML."},
            {"start": 36.25, "text": "Your browser parses the code, fetches what it needs, and paints every pixel you see."},
        ],
        "audio": [
            {"at": 0.10, "effect": "thump"},
            {"at": 1.10, "effect": "shutter"},
            {"at": 6.00, "effect": "riser"},
            {"at": 6.50, "effect": "whoosh"},
            {"at": 8.80, "effect": "shutter"},
            {"at": 14.00, "effect": "thump"},
            {"at": 15.80, "effect": "chime"},
            {"at": 21.50, "effect": "whoosh"},
            {"at": 23.00, "effect": "shutter"},
            {"at": 29.00, "effect": "whoosh"},
            {"at": 36.00, "effect": "thump"},
            {"at": 36.40, "effect": "chime"},
        ],
        "publication_authorized": False,
    }
    return EpisodeBlueprint.model_validate(bp_dict)


def build_version_b_blueprint(art_dir: Path, ep_dir: Path) -> EpisodeBlueprint:
    """Version B: Dynamic Short-Form Retention Doc (35s, 8 fast beats, kinetic typography, Kokoro af_heart)."""
    raw_dir = ep_dir / "raw_art"
    raw_dir.mkdir(parents=True, exist_ok=True)
    for name in ("art_click_relay.png", "art_tls_vault.png", "art_packet_atlas.png"):
        shutil.copy2(art_dir / name, raw_dir / name)

    bp_dict = {
        "schema_version": "1.0",
        "episode_num": "001",
        "project_id": "beyond-default-ep001-version-b-dynamic",
        "title": "What actually happens when you click a link? (Version B — Dynamic)",
        "scope": "Typical HTTPS navigation to a web page; cache, connection reuse, alternative transports and non-page responses are possible.",
        "footer": "BEYOND DEFAULT  /  FAST BREAKDOWN",
        "duration": 39,
        "fps": 30,
        "resolution": [1080, 1920],
        "palette": {"paper": "#e9e4d5", "ink": "#1b2324", "muted": "#515b55", "accent": "#c8ff00"},
        "caption_body": "One click. Six hidden steps before a web page ever hits your screen.",
        "hashtags": ["#BeyondDefault", "#HowTheInternetWorks", "#WebExplained"],
        "sources": SHARED_SOURCES,
        "notes": SHARED_NOTES,
        "progress_bar": True,
        "grain_animated": True,
        "narration_config": {
            "engine": "kokoro",
            "voice": "af_heart",
            "speed": 1.12,
            "caption_style": "kinetic",
        },
        "soundtrack": {
            "preset": "kinetic_pulse",
            "bed_gain": 0.015,
            "target_lufs": -16.0,
            "true_peak_db": -1.5,
            "sound_design": "dynamic",
        },
        "sprites": {
            "hero_relay": {
                "kind": "media_frame",
                "size": [904, 520],
                "params": {"path": "raw_art/art_click_relay.png", "frameless": True, "cover": True, "radius": 20, "border": False},
            },
            "dns_split": {
                "kind": "split_compare",
                "size": [904, 500],
                "params": {
                    "orientation": "vertical",
                    "panels": [
                        {"title": "WHAT YOU TYPE", "dark": True, "chips": [{"text": "example.com", "accent": True}], "note": "HUMAN-READABLE NAME"},
                        {"title": "WHAT DNS FINDS", "dark": False, "chips": [{"text": "IP ADDRESS", "accent": True}], "note": "CACHED OR LOOKED UP"},
                    ],
                },
            },
            "hero_tls": {
                "kind": "media_frame",
                "size": [904, 520],
                "params": {"path": "raw_art/art_tls_vault.png", "frameless": True, "cover": True, "radius": 20, "border": False},
            },
            "tls_stamp": {
                "kind": "tech_device",
                "size": [340, 140],
                "params": {"device": "stamp", "label": "HTTPS ENCRYPTED", "fill": "accent"},
            },
            "hero_atlas": {
                "kind": "media_frame",
                "size": [904, 520],
                "params": {"path": "raw_art/art_packet_atlas.png", "frameless": True, "cover": True, "radius": 20, "border": False},
            },
            "packet_map": {
                "kind": "map_panel",
                "size": [904, 500],
                "params": {
                    "header": "PACKET ROUTE",
                    "nodes": [
                        {"x": 165, "y": 280, "label": "DEVICE", "color": "paper", "w": 175, "h": 76},
                        {"x": 452, "y": 185, "label": "ROUTERS", "color": "accent", "w": 185, "h": 76},
                        {"x": 740, "y": 295, "label": "SERVER", "color": "paper", "w": 175, "h": 76},
                    ],
                    "edges": [
                        {"from": 0, "to": 1, "color": "accent", "width": 8},
                        {"from": 1, "to": 2, "color": "accent", "width": 8},
                    ],
                    "footer": "PACKETS HOP ACROSS NETWORKS",
                },
            },
            "html_flow": {
                "kind": "flow_diagram",
                "size": [904, 500],
                "params": {
                    "header": "BROWSER BUILD PIPELINE",
                    "orientation": "horizontal",
                    "steps": [
                        {"title": "HTML", "sub": "STRUCTURE", "fill": "accent"},
                        {"title": "ASSETS", "sub": "CSS + JS", "fill": "warm"},
                        {"title": "PAINT", "sub": "PIXELS", "fill": "ink"},
                    ],
                    "footer": "BUILT LIVE ON YOUR SCREEN",
                },
            },
            "final_board": {
                "kind": "checklist_card",
                "size": [904, 460],
                "params": {
                    "header": "THE 1-CLICK CHAIN",
                    "rows": [
                        {"tag": "1-3", "title": "DNS -> HTTPS -> PACKETS", "sub": "LOCATE, LOCK, AND ROUTE", "accent": True},
                        {"tag": "4-6", "title": "SERVER -> HTML -> PIXELS", "sub": "FETCH AND DRAW THE PAGE"},
                    ],
                    "footer": "FOLLOW BEYOND DEFAULT",
                },
            },
        },
        "thumbnail": {
            "kicker": "FAST BREAKDOWN  /  NETWORKS",
            "headline_top": "1 Click.",
            "headline_bottom": "6 Hidden Steps.",
            "highlight_width": 760,
            "hero_sprites": [{"asset": "hero_atlas", "position": [88, 650], "size": [904, 520]}],
            "pill_text": "HOW THE WEB LOADS",
            "seed": 52,
        },
        "scenes": [
            {
                "start": 0.0,
                "duration": 4.0,
                "theme": "dark_editorial",
                "chrome": "minimal",
                "chapter": "01 / HOOK",
                "camera": 0.08,
                "camera_ease": "ease_out",
                "vignette": 0.25,
                "transition": "cut",
                "elements": [
                    {"type": "text", "position": [88, 220], "size": [904, 108], "text": "One click.", "color": "accent", "face": "serif", "animation": "pop", "easing": "back_out", "ease_seconds": 0.32, "depth": 1.0},
                    {"type": "text", "position": [88, 336], "size": [904, 86], "text": "Six hidden steps.", "color": "paper", "face": "serif", "animation": "slide_left", "easing": "expo_out", "delay": 0.22, "ease_seconds": 0.38, "depth": 0.9},
                    {"type": "sprite", "asset": "hero_relay", "position": [88, 490], "size": [904, 520], "animation": "zoom_in", "shadow": True, "fade_in": True, "depth": 1.1},
                ],
            },
            {
                "start": 4.0,
                "duration": 5.0,
                "theme": "paper",
                "chrome": "minimal",
                "chapter": "02 / DNS",
                "camera": 0.06,
                "camera_pan": [-18, 0],
                "camera_ease": "ease_out",
                "vignette": 0.14,
                "transition": "push_left",
                "elements": [
                    {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Step 1: Find the IP.", "color": "ink", "face": "serif", "animation": "rise", "easing": "expo_out", "ease_seconds": 0.35, "depth": 0.85},
                    {"type": "sprite", "asset": "dns_split", "position": [88, 390], "size": [904, 500], "animation": "pop", "easing": "back_out", "delay": 0.15, "ease_seconds": 0.4, "shadow": True, "depth": 1.15},
                    {"type": "text", "position": [88, 975], "size": [904, 34], "text": "CACHE FIRST -> DNS LOOKUP IF NEEDED", "color": "muted", "face": "mono", "animation": "typewriter", "delay": 0.9, "ease_seconds": 1.1, "depth": 0.8},
                ],
            },
            {
                "start": 9.0,
                "duration": 5.0,
                "theme": "dark_editorial",
                "chrome": "minimal",
                "chapter": "03 / CONNECT",
                "camera": 0.07,
                "camera_pan": [16, -8],
                "camera_ease": "ease_out",
                "vignette": 0.26,
                "transition": "push_up",
                "elements": [
                    {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Step 2: Lock it down.", "color": "paper", "face": "serif", "animation": "slide_right", "easing": "expo_out", "ease_seconds": 0.35, "depth": 0.85},
                    {"type": "sprite", "asset": "hero_tls", "position": [88, 385], "size": [904, 520], "animation": "zoom_in", "shadow": True, "depth": 1.0},
                    {"type": "sprite", "asset": "tls_stamp", "position": [580, 820], "size": [340, 140], "animation": "pop", "easing": "back_out", "delay": 1.2, "shadow": True, "rotation": -3.0, "depth": 1.4},
                ],
            },
            {
                "start": 14.0,
                "duration": 5.0,
                "theme": "warm_slate",
                "chrome": "minimal",
                "chapter": "04 / PACKETS",
                "camera": 0.07,
                "camera_ease": "ease_out",
                "vignette": 0.24,
                "transition": "curtain",
                "elements": [
                    {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Step 3: Split to packets.", "color": "paper", "face": "serif", "animation": "rise", "easing": "expo_out", "ease_seconds": 0.35, "depth": 0.85},
                    {"type": "sprite", "asset": "hero_atlas", "position": [88, 385], "size": [904, 520], "animation": "wipe_x", "easing": "expo_out", "ease_seconds": 0.45, "shadow": True, "depth": 1.05},
                    {"type": "text", "position": [88, 980], "size": [904, 34], "text": "DATA TRAVELS IN TINY PIECES", "color": "accent", "face": "mono", "animation": "typewriter", "delay": 0.7, "ease_seconds": 0.9, "depth": 0.8},
                ],
            },
            {
                "start": 19.0,
                "duration": 5.0,
                "theme": "dark_editorial",
                "chrome": "minimal",
                "chapter": "05 / ROUTERS",
                "camera": 0.06,
                "camera_pan": [22, 0],
                "camera_ease": "ease_out",
                "vignette": 0.22,
                "transition": "push_left",
                "elements": [
                    {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Step 4: Hop the grid.", "color": "paper", "face": "serif", "animation": "slide_left", "easing": "expo_out", "ease_seconds": 0.35, "depth": 0.85},
                    {"type": "sprite", "asset": "packet_map", "position": [88, 395], "size": [904, 500], "animation": "pop", "easing": "back_out", "delay": 0.1, "shadow": True, "depth": 1.15},
                ],
            },
            {
                "start": 24.0,
                "duration": 5.0,
                "theme": "spotlight",
                "chrome": "minimal",
                "chapter": "06 / HTML",
                "camera": 0.06,
                "camera_ease": "ease_out",
                "vignette": 0.16,
                "transition": "zoom_through",
                "elements": [
                    {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Step 5: HTML returns.", "color": "ink", "face": "serif", "animation": "rise", "easing": "expo_out", "ease_seconds": 0.35, "depth": 0.85},
                    {"type": "highlight", "position": [88, 316], "size": [520, 16], "color": "accent", "animation": "reveal", "easing": "expo_out", "delay": 0.15, "depth": 0.85},
                    {"type": "sprite", "asset": "html_flow", "position": [88, 410], "size": [904, 500], "animation": "wipe_x", "easing": "expo_out", "ease_seconds": 0.45, "shadow": True, "depth": 1.1},
                ],
            },
            {
                "start": 29.0,
                "duration": 5.0,
                "theme": "paper",
                "chrome": "minimal",
                "chapter": "07 / PAINT",
                "camera": 0.06,
                "camera_pan": [0, -14],
                "camera_ease": "ease_out",
                "vignette": 0.14,
                "transition": "push_up",
                "elements": [
                    {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Step 6: Draw the page.", "color": "ink", "face": "serif", "animation": "slide_right", "easing": "expo_out", "ease_seconds": 0.35, "depth": 0.85},
                    {"type": "sprite", "asset": "html_flow", "position": [88, 405], "size": [904, 500], "animation": "pulse", "shadow": True, "depth": 1.1},
                    {"type": "text", "position": [88, 980], "size": [904, 34], "text": "PARSE CODE -> FETCH ASSETS -> PAINT PIXELS", "color": "ink", "face": "mono", "animation": "typewriter", "delay": 0.5, "ease_seconds": 1.1, "depth": 0.8},
                ],
            },
            {
                "start": 34.0,
                "duration": 5.0,
                "theme": "dark_editorial",
                "chrome": "minimal",
                "chapter": "08 / TAKEAWAY",
                "camera": 0.05,
                "camera_ease": "ease_out",
                "vignette": 0.26,
                "transition": "dissolve",
                "elements": [
                    {"type": "text", "position": [88, 215], "size": [904, 88], "text": "All in a blink.", "color": "paper", "face": "serif", "animation": "pop", "easing": "back_out", "ease_seconds": 0.38, "depth": 0.9},
                    {"type": "sprite", "asset": "final_board", "position": [88, 415], "size": [904, 460], "animation": "rise", "easing": "expo_out", "delay": 0.18, "shadow": True, "depth": 1.15},
                ],
            },
        ],
        "narration": [
            {"start": 0.15, "text": "One click. Six hidden steps before a page appears."},
            {"start": 4.15, "text": "First, if the address isn't cached, DNS turns the name into numbers."},
            {"start": 9.15, "text": "Next, your browser opens or reuses a link, encrypted with HTTPS."},
            {"start": 14.15, "text": "Your request breaks into packets built to travel fast."},
            {"start": 19.15, "text": "Routers pass those packets network to network toward the server."},
            {"start": 24.15, "text": "The server answers back—for a web page, usually starting with HTML."},
            {"start": 29.15, "text": "Your browser reads that code, fetches extra assets, and draws the page."},
            {"start": 34.15, "text": "Every link triggers that entire chain. Follow Beyond Default."},
        ],
        "audio": [
            {"at": 0.05, "effect": "thump"},
            {"at": 0.25, "effect": "shutter"},
            {"at": 4.00, "effect": "whoosh"},
            {"at": 9.00, "effect": "whoosh"},
            {"at": 10.20, "effect": "chime"},
            {"at": 14.00, "effect": "thump"},
            {"at": 19.00, "effect": "whoosh"},
            {"at": 24.00, "effect": "shutter"},
            {"at": 29.00, "effect": "whoosh"},
            {"at": 34.00, "effect": "thump"},
            {"at": 34.30, "effect": "chime"},
        ],
        "publication_authorized": False,
    }
    return EpisodeBlueprint.model_validate(bp_dict)


def run_variant(name: str, bp: EpisodeBlueprint, ep_dir: Path, dst_dir: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    ep_dir.mkdir(parents=True, exist_ok=True)
    (ep_dir / "blueprint.json").write_text(bp.model_dump_json(indent=2), encoding="utf-8")
    compile_metadata(bp, ep_dir)
    build_assets(bp, ep_dir)
    build_audio(bp, ep_dir)
    build_sheet(bp, ep_dir)
    render_sec = render_video(bp, ep_dir)
    qa = run_qa(
        bp,
        ep_dir,
        visual_review_note=f"Creative Quality Sprint pilot ({name}): contact sheet & thumbnail generated for operator review.",
    )
    total_sec = round(time.perf_counter() - t0, 3)

    # Copy full deliverable set to NEXUS_EXCHANGE/artifacts/beyond-default/quality-sprint-01/<name>/
    dst_dir.mkdir(parents=True, exist_ok=True)
    files_to_copy = [
        "final.mp4",
        "contact-sheet.png",
        "thumbnail.png",
        "script.txt",
        "caption.txt",
        "sources.json",
        "rights.json",
        "qa.json",
        "narration-meta.json",
        "blueprint.json",
    ]
    hashes: dict[str, str] = {}
    for fname in files_to_copy:
        src_f = ep_dir / fname
        if src_f.exists():
            dst_f = dst_dir / fname
            shutil.copy2(src_f, dst_f)
            hashes[fname] = sha256_file(dst_f)

    narration_meta = json.loads((ep_dir / "narration-meta.json").read_text(encoding="utf-8"))
    return {
        "variant": name,
        "duration_seconds": bp.duration,
        "scenes": len(bp.scenes),
        "narration_engine": narration_meta["actual_engine"],
        "narration_voice": narration_meta["voice"],
        "narration_license": narration_meta["license"],
        "narration_fallback_used": narration_meta["fallback_used"],
        "render_seconds": round(render_sec, 3),
        "total_pipeline_seconds": total_sec,
        "integrated_lufs": qa["audio"]["integrated_lufs"],
        "true_peak_dbfs": qa["audio"]["true_peak_dbfs"],
        "whisper_asr_similarity": qa["audio"]["final_mix_whisper_token_similarity"],
        "gate_state": qa["gate_state"],
        "blocking_issues": qa["quality_intelligence"]["deterministic_checks"]["blocking_issues"],
        "warnings": qa["quality_intelligence"]["deterministic_checks"]["warnings"],
        "mp4_size_bytes": (dst_dir / "final.mp4").stat().st_size,
        "mp4_sha256": hashes.get("final.mp4"),
        "output_dir": str(dst_dir),
    }


def main() -> None:
    LOCAL_WORK.mkdir(parents=True, exist_ok=True)
    EXCHANGE_SPRINT.mkdir(parents=True, exist_ok=True)

    # 1. Copy baseline reference metadata (do NOT modify original episode-001!)
    ref_dir = EXCHANGE_SPRINT / "baseline-ep001-reference"
    ref_dir.mkdir(parents=True, exist_ok=True)
    for fname in ("final.mp4", "contact-sheet.png", "thumbnail.png", "script.txt", "sources.json", "rights.json", "qa.json"):
        src = BASELINE_EP001 / fname
        if src.exists():
            shutil.copy2(src, ref_dir / fname)

    # 2. Generate 3 bespoke editorial illustrations on local RTX 4060 Ti (SSD-1B Apache-2.0)
    print("=== Generating SSD-1B editorial illustrations ===", flush=True)
    art_dir = LOCAL_WORK / "art"
    art_report = ensure_editorial_art(art_dir)
    print("Art report:", json.dumps(art_report, indent=2), flush=True)

    # 3. Build Version A (Cinematic)
    print("\n=== Building Version A (Cinematic Mini-Documentary) ===", flush=True)
    ep_a_dir = LOCAL_WORK / "version-a-cinematic"
    bp_a = build_version_a_blueprint(art_dir, ep_a_dir)
    res_a = run_variant("version-a-cinematic", bp_a, ep_a_dir, EXCHANGE_SPRINT / "version-a-cinematic")
    print("Version A:", json.dumps(res_a, indent=2), flush=True)

    # 4. Build Version B (Dynamic Retention)
    print("\n=== Building Version B (Dynamic Short-Form Retention) ===", flush=True)
    ep_b_dir = LOCAL_WORK / "version-b-dynamic"
    bp_b = build_version_b_blueprint(art_dir, ep_b_dir)
    res_b = run_variant("version-b-dynamic", bp_b, ep_b_dir, EXCHANGE_SPRINT / "version-b-dynamic")
    print("Version B:", json.dumps(res_b, indent=2), flush=True)

    # 5. Save combined benchmark.json
    base_qa = json.loads((BASELINE_EP001 / "qa.json").read_text(encoding="utf-8"))
    benchmark = {
        "sprint": "quality-sprint-01",
        "baseline_episode": {
            "episode": "episode-001",
            "published_tiktok_url": "https://www.tiktok.com/@beyond.default/video/7717801686877621522",
            "published_at": "2026-12-10 19:12 -03",
            "duration_seconds": base_qa["duration_seconds"],
            "narration_engine": "piper",
            "narration_voice": "en_US-kathleen-medium",
            "integrated_lufs": base_qa["audio"]["integrated_lufs"],
            "true_peak_dbfs": base_qa["audio"]["true_peak_dbfs"],
            "whisper_asr_similarity": base_qa["audio"]["final_mix_whisper_token_similarity"],
            "render_seconds": base_qa.get("render_seconds"),
            "mp4_sha256": base_qa["sha256"]["final.mp4"],
        },
        "ssd1b_art_generation": art_report,
        "version_a_cinematic": res_a,
        "version_b_dynamic": res_b,
        "evaluation_boundary": {
            "perceptual_visual": "Contact sheets and thumbnails inspected visually by agent.",
            "perceptual_auditory": "Human listening NOT performed by agent; WAV samples and MP4 mixes delivered for operator review.",
            "publication_authorized": False,
        },
    }
    (EXCHANGE_SPRINT / "benchmark.json").write_text(json.dumps(benchmark, indent=2), encoding="utf-8")
    print(f"\nSaved combined benchmark to {EXCHANGE_SPRINT / 'benchmark.json'}")


if __name__ == "__main__":
    main()
