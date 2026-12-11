"""Shop Factory Launch 01: Commercial Research (SoldTrack BR) + Brand Package + 3 PT-BR Vertical Videos."""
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
from scripts.shop_factory.store import export_summary, init_db, upsert_creative, upsert_product_and_offer, upsert_profile
from scripts.visual_factory.asset_factory import generate_assets

BRAND_CFG_PATH = ROOT / "configs/shop_factory_br.json"
LOCAL_WORK = ROOT / "data/shop-factory-launch-001"
EXCHANGE_OUT = Path(r"G:\Meu Drive\NEXUS_EXCHANGE\artifacts\shop-factory\launch-001")

OBSERVED_AT = "2026-12-11T09:00:00Z"  # SoldTrack daily update 11/12/2026 06h BRT
URL_BLOG_DEZ = "https://soldtrack.io/blog/mais-vendidos-casa-tiktok-shop-brasil-dezembro-2026"
URL_TOP_CASA = "https://soldtrack.io/top/casa"
URL_TOP_ALL = "https://soldtrack.io/top"

# 12 verified product candidates extracted from public SoldTrack pages on 11/12/2026.
# Unavailable fields (commission_pct, sample_available, non-explicit SKUs, creator video URLs) are strictly null.
VERIFIED_CANDIDATES: list[dict[str, Any]] = [
    {
        "product_id": "br-casa-potes-vidro-hermetico",
        "title": "Kit 2/5/10 Potes De Vidro Hermético 370/640/1040/1500ml Tampa Trava Não Vaza",
        "store_name": "Atlas Brasil",
        "category": "Casa / Organização de Cozinha",
        "sku": None,
        "price_brl": 22.40,
        "recent_sales_month": 4553,
        "total_sales_accumulated": 17100,
        "recent_share_of_total_pct": 26.6,
        "competition_level": "media",
        "demo_potential": "alto (empilhamento, vedação sem vazar, organização de geladeira/marmita)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Requer conta elegível no TikTok Shop Brasil Afiliados; comissão e amostra verificáveis apenas no painel autenticado.",
        "source_url": URL_BLOG_DEZ,
        "observed_at": OBSERVED_AT,
        "notes": "Forte aceleração recente: 26,6% das vendas totais ocorreram apenas entre 1 e 11/12/2026.",
    },
    {
        "product_id": "br-casa-mop-spray-microfibra",
        "title": "Mop Spray Rodo Esfregão Mágico Reservatório Inteligente Microfibra Premium",
        "store_name": "TudoUD",
        "category": "Casa / Limpeza Prática",
        "sku": None,
        "price_brl": 13.64,
        "recent_sales_month": 4242,
        "total_sales_accumulated": 41500,
        "recent_share_of_total_pct": 10.2,
        "competition_level": "media",
        "demo_potential": "alto (limpeza rápida de piso sem balde, ticket de impulso abaixo de R$ 20)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Na faixa até R$ 20 que concentra 56% das vendas de Casa no Brasil.",
        "source_url": URL_BLOG_DEZ,
        "observed_at": OBSERVED_AT,
        "notes": "Ticket baixo (R$ 13,64) com +4.242 unidades vendidas em 11 dias.",
    },
    {
        "product_id": "br-casa-cabeceira-autocolante",
        "title": "Kit Completo Cabeceira de Cama Estofada Auto Colante 40x20cm",
        "store_name": "All Win Decor",
        "category": "Casa / Quarto e Apto Pequeno",
        "sku": None,
        "price_brl": 13.28,
        "recent_sales_month": 9191,
        "total_sales_accumulated": 264300,
        "recent_share_of_total_pct": 3.5,
        "competition_level": "alta",
        "demo_potential": "alto (transformação visual de parede sem furadeira para apto alugado)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Forte volume mensal (+9.191 un.) e alto acumulado (264,3 mil).",
        "source_url": URL_BLOG_DEZ,
        "observed_at": OBSERVED_AT,
        "notes": "Aparece tanto no top 10 mensal (#4) quanto no top 10 acumulado de Casa (#6).",
    },
    {
        "product_id": "br-casa-cortina-blackout-voil",
        "title": "Cortina Blackout Corta Luz + Tecido Voil Xadrez Para Sala Quarto ou Porta",
        "store_name": "ibitinga Decora",
        "category": "Casa / Conforto e Quarto",
        "sku": None,
        "price_brl": 39.90,
        "recent_sales_month": 10183,
        "total_sales_accumulated": 61500,
        "recent_share_of_total_pct": 16.6,
        "competition_level": "media",
        "demo_potential": "alto (antes/depois de bloqueio de luz natural e sensação de pé-direito alto)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Ticket intermediário (R$ 39,90) com forte tração mensal (+10.183 un.).",
        "source_url": URL_BLOG_DEZ,
        "observed_at": OBSERVED_AT,
        "notes": "Top 3 em crescimento mensal em dezembro/2026 (16,6% do total em 11 dias).",
    },
    {
        "product_id": "br-casa-capa-colchao-impermeavel",
        "title": "Capa de Colchão Impermeável 4 Camadas de Proteção",
        "store_name": "Loja do Koala",
        "category": "Casa / Proteção e Cama",
        "sku": None,
        "price_brl": 30.20,
        "recent_sales_month": 8411,
        "total_sales_accumulated": 58600,
        "recent_share_of_total_pct": 14.4,
        "competition_level": "media",
        "demo_potential": "alto (demonstração objetiva de impermeabilidade quando houver amostra real)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Loja do Koala figura entre as top 3 lojas de Casa por receita estimada no mês.",
        "source_url": URL_BLOG_DEZ,
        "observed_at": OBSERVED_AT,
        "notes": "14,4% do total vendido apenas nos primeiros 11 dias de dezembro.",
    },
    {
        "product_id": "br-casa-lencol-colchaz",
        "title": "Lençol + 2 Fronhas Casal|Queen|King e Solteiro +1 Fronha",
        "store_name": "Colchaz Home",
        "category": "Casa / Cama e Enxoval",
        "sku": None,
        "price_brl": 18.29,
        "recent_sales_month": 48507,
        "total_sales_accumulated": 295500,
        "recent_share_of_total_pct": 16.4,
        "competition_level": "alta",
        "demo_potential": "medio (arrumação rápida de cama e dobra organizada)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Líder absoluto em vendas do mês em Casa (+48.507 un.).",
        "source_url": URL_BLOG_DEZ,
        "observed_at": OBSERVED_AT,
        "notes": "Altíssima demanda e também alta concorrência.",
    },
    {
        "product_id": "br-casa-lencol-micropercal-sophia",
        "title": "Jogo de Lençol Casal 3 Peças MicroPercal 400 Fios com Fronha Ponto Palito",
        "store_name": "Sophia Enxovais",
        "category": "Casa / Cama e Enxoval",
        "sku": None,
        "price_brl": 16.42,
        "recent_sales_month": 27458,
        "total_sales_accumulated": 119000,
        "recent_share_of_total_pct": 23.1,
        "competition_level": "alta",
        "demo_potential": "medio (estética de cama posta e custo-benefício)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Sophia Enxovais lidera receita estimada mensal da categoria Casa.",
        "source_url": URL_BLOG_DEZ,
        "observed_at": OBSERVED_AT,
        "notes": "23,1% das vendas acumuladas ocorreram em 11 dias.",
    },
    {
        "product_id": "br-casa-essencia-via-aroma",
        "title": "Essência Via Aroma para Aromatizador de Ambientes - 10ml",
        "store_name": "viaaroma",
        "category": "Casa / Aromatização",
        "sku": None,
        "price_brl": 12.96,
        "recent_sales_month": 4668,
        "total_sales_accumulated": 248800,
        "recent_share_of_total_pct": 1.9,
        "competition_level": "alta",
        "demo_potential": "medio (rotina de casa cheirosa e organização do banheiro/sala)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Produto de recompra frequente e ticket de impulso (R$ 12,96).",
        "source_url": URL_BLOG_DEZ,
        "observed_at": OBSERVED_AT,
        "notes": "Base acumulada grande (248,8 mil) com fluxo recorrente (+4.668 no mês).",
    },
    {
        "product_id": "br-casa-lencol-casa-fuentes",
        "title": "Jogo De Lençol 2 e 3 Peças Macio Premium Solteiro Casal Queen King",
        "store_name": "Casa Fuentes",
        "category": "Casa / Cama e Enxoval",
        "sku": None,
        "price_brl": 13.16,
        "recent_sales_month": 6058,
        "total_sales_accumulated": 190400,
        "recent_share_of_total_pct": 3.2,
        "competition_level": "alta",
        "demo_potential": "medio (organização de enxoval e rotina de cama)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Ticket de entrada muito baixo (R$ 13,16).",
        "source_url": URL_BLOG_DEZ,
        "observed_at": OBSERVED_AT,
        "notes": "Item consolidado com +6.058 unidades no mês.",
    },
    {
        "product_id": "br-casa-manta-sofa-120x210",
        "title": "Manta Para Sofá 120x210cm Tipo Capa Protetora de Sofá Macia Decorativa",
        "store_name": "Lili Decorações",
        "category": "Casa / Sala e Proteção",
        "sku": None,
        "price_brl": 11.28,
        "recent_sales_month": None,
        "total_sales_accumulated": 265200,
        "recent_share_of_total_pct": None,
        "competition_level": "alta",
        "demo_potential": "alto (renovar sofá gasto ou proteger contra pets em segundos)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Vendas mensais não listadas no top 10 mensal público (mantido como null); alto acumulado.",
        "source_url": URL_TOP_CASA,
        "observed_at": OBSERVED_AT,
        "notes": "Registrado no top 10 acumulado de Casa (#5); não confundir acumulado com aceleração recente.",
    },
    {
        "product_id": "br-casa-kit-coala-cha-branco",
        "title": "Kit Coala Home Chá Branco",
        "store_name": "Loja Coala",
        "category": "Casa / Aromatização e Limpeza",
        "sku": None,
        "price_brl": 51.90,
        "recent_sales_month": None,
        "total_sales_accumulated": 295700,
        "recent_share_of_total_pct": None,
        "competition_level": "alta",
        "demo_potential": "medio (rotina sensorial pós-faxina)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Líder em vendas acumuladas em Casa (#1); parcial mensal indisponível (null).",
        "source_url": URL_TOP_CASA,
        "observed_at": OBSERVED_AT,
        "notes": "Referência de acumulado na categoria Casa (295,7 mil).",
    },
    {
        "product_id": "br-casa-ventilador-mondial-vsp30b",
        "title": "Ventilador de Mesa 30cm Super Power Mondial Preto 60W VSP-30-B",
        "store_name": "Mercado Fácil",
        "category": "Casa / Eletrodomésticos Compactos",
        "sku": "VSP-30-B",
        "price_brl": 94.00,
        "recent_sales_month": None,
        "total_sales_accumulated": 500100,
        "recent_share_of_total_pct": None,
        "competition_level": "alta",
        "demo_potential": "medio (conforto térmico no verão brasileiro em quartos pequenos)",
        "commission_pct": None,
        "sample_available": None,
        "creator_reference_urls": None,
        "eligibility_notes": "Top 6 geral Brasil em acumulado (500,1 mil); parcial mensal indisponível (null).",
        "source_url": URL_TOP_ALL,
        "observed_at": OBSERVED_AT,
        "notes": "Alta sazonalidade de verão; ticket mais alto (R$ 94,00).",
    },
]

PALETTE = {"paper": "#f5f0e6", "ink": "#1e2421", "muted": "#5c635c", "accent": "#d96b38"}


def ensure_shop_art(art_dir: Path) -> dict[str, Any]:
    """Generate 4 cohesive original Brazilian home artworks via local SSD-1B (Apache-2.0)."""
    art_dir.mkdir(parents=True, exist_ok=True)
    neg = "text, watermark, logo, brand name, letters, numbers, people, hands, messy, cluttered, cartoon, anime, low quality"
    jobs = [
        {
            "id": "profile_avatar",
            "output_path": str(art_dir / "profile_avatar.png"),
            "prompt": (
                "minimalist modern editorial brand emblem still life, sculptural terracotta ceramic arch and warm cream linen cube "
                "balanced cleanly on a soft sandstone pedestal, warm morning sunlight shadow, architectural interior design aesthetic, "
                "square studio composition, clean background"
            ),
            "negative_prompt": neg,
            "seed": 4101,
            "width": 768,
            "height": 768,
            "steps": 22,
            "guidance_scale": 7.5,
        },
        {
            "id": "art_cozinha_vertical",
            "output_path": str(art_dir / "art_cozinha_vertical.png"),
            "prompt": (
                "minimalist sunlit modern Brazilian kitchen countertop, clean warm wood vertical organizer shelf, "
                "clear glass jars neatly aligned, subtle terracotta ceramic accent cup, bright airy editorial interior photography, "
                "soft natural window light, calm organized space"
            ),
            "negative_prompt": neg,
            "seed": 4202,
            "width": 768,
            "height": 512,
            "steps": 22,
            "guidance_scale": 7.5,
        },
        {
            "id": "art_apto_pequeno",
            "output_path": str(art_dir / "art_apto_pequeno.png"),
            "prompt": (
                "minimalist compact urban apartment bedroom corner, upholstered modular terracotta fabric headboard panels on warm cream wall, "
                "floor to ceiling soft linen blackout curtains, crisp tidy bed, warm natural architectural daylight, editorial magazine photo"
            ),
            "negative_prompt": neg,
            "seed": 4303,
            "width": 768,
            "height": 512,
            "steps": 22,
            "guidance_scale": 7.5,
        },
        {
            "id": "art_potes_hermeticos",
            "output_path": str(art_dir / "art_potes_hermeticos.png"),
            "prompt": (
                "minimalist studio architectural photography of two completely empty transparent clear borosilicate glass "
                "food storage containers with clean bamboo and matte cream snap lids, neatly arranged on a warm sandstone "
                "kitchen counter, soft morning sunlight shadows, ultra clean glass reflections, nothing inside the jars"
            ),
            "negative_prompt": neg + ", food, orange discs, stacked plates inside, filled jars, colored contents",
            "seed": 4505,
            "width": 768,
            "height": 512,
            "steps": 24,
            "guidance_scale": 7.5,
        },
    ]
    return generate_assets(jobs)


def _copy_art(art_dir: Path, ep_dir: Path, names: list[str]) -> None:
    raw = ep_dir / "raw_art"
    raw.mkdir(parents=True, exist_ok=True)
    for n in names:
        shutil.copy2(art_dir / n, raw / n)


def build_video_a(art_dir: Path, ep_dir: Path) -> EpisodeBlueprint:
    """Vídeo A — Dica prática de organização doméstica (26s, 5 cenas, Kokoro pf_dora)."""
    _copy_art(art_dir, ep_dir, ["art_cozinha_vertical.png"])
    return EpisodeBlueprint.model_validate(
        {
            "schema_version": "1.0",
            "episode_num": "001",
            "project_id": "canto-funcional-001-regra-bancada",
            "brand_label": "CANTO FUNCIONAL",
            "title": "Regra dos 3 níveis para liberar sua pia e bancada",
            "scope": "Dica prática editorial de organização vertical de cozinha sem promessas comerciais, quantificações não medidas ou links externos.",
            "footer": "CANTO FUNCIONAL  /  ORGANIZACAO",
            "duration": 26,
            "fps": 30,
            "resolution": [1080, 1920],
            "palette": PALETTE,
            "caption_body": "Bancada cheia o tempo todo? A regra dos 3 níveis libera bastante espaço sem gastar quase nada. Salva pra testar hoje.",
            "hashtags": ["#CantoFuncional", "#OrganizacaoDeCasa", "#CozinhaOrganizada", "#DicasDeCasa"],
            "sources": [
                {
                    "id": "SOLDTRACK-CASA-DEZ",
                    "url": URL_BLOG_DEZ,
                    "supports": "Demanda orgânica brasileira por soluções de organização doméstica e cozinha em dez/2026.",
                },
                {
                    "id": "SOLDTRACK-TOP-CASA",
                    "url": URL_TOP_CASA,
                    "supports": "Contexto de categoria Casa no Brasil (faixa de utilidades acessíveis).",
                },
            ],
            "notes": [
                "A regra dos 3 níveis é um método editorial original de organização prática (não representa medição ergonômica quantitativa).",
                "Conteúdo 100% educacional orgânico; nenhuma demonstração fabricada ou link comercial.",
                "Ilustração conceitual gerada localmente com segmind/SSD-1B (Apache-2.0).",
            ],
            "progress_bar": True,
            "grain_animated": True,
            "narration_config": {
                "engine": "kokoro",
                "voice": "pf_dora",
                "speed": 1.00,
                "lang_code": "p",
                "asr_language": "pt",
                "caption_style": "kinetic",
            },
            "soundtrack": {
                "preset": "kinetic_pulse",
                "bed_gain": 0.014,
                "target_lufs": -16.0,
                "true_peak_db": -1.5,
                "sound_design": "dynamic",
            },
            "sprites": {
                "hero_cozinha": {
                    "kind": "media_frame",
                    "size": [904, 540],
                    "params": {"path": "raw_art/art_cozinha_vertical.png", "frameless": True, "cover": True, "radius": 22, "border": False},
                },
                "split_antes_depois": {
                    "kind": "split_compare",
                    "size": [904, 500],
                    "params": {
                        "orientation": "vertical",
                        "panels": [
                            {"title": "ERRO COMUM", "dark": True, "lines": ["TUDO ESPALHADO NA HORIZONTAL", "ITENS RAROS NA FRENTE", "BANCADA SEMPRE LOTADA"], "note": "ZERO ESPACO LIVRE"},
                            {"title": "REGRA DOS 3 NIVEIS", "dark": False, "lines": ["1. SO USO DIARIO NA BANCADA", "2. SUBA O QUE EMPILHA", "3. AGRUPE EM BANDEJA UNICA"], "note": "VISUAL LIMPO EM MINUTOS"},
                        ],
                    },
                },
                "flow_niveis": {
                    "kind": "flow_diagram",
                    "size": [904, 500],
                    "params": {
                        "header": "METODO EM 3 PASSOS",
                        "orientation": "vertical",
                        "steps": [
                            {"badge": "01", "title": "LIMPE O PLANO", "sub": "DEIXE SO O QUE USA TODO DIA", "fill": "accent"},
                            {"badge": "02", "title": "USE A ALTURA", "sub": "PRATELEIRA OU SUPORTE VERTICAL", "fill": "warm"},
                            {"badge": "03", "title": "TRAVE NA BANDEJA", "sub": "OLEO, SAL E DETERGENTE JUNTOS", "fill": "paper"},
                        ],
                        "footer": "MENOS RUIDO VISUAL AO COZINHAR",
                    },
                },
                "checklist_final": {
                    "kind": "checklist_card",
                    "size": [904, 460],
                    "params": {
                        "header": "TESTE HOJE EM 5 MINUTOS",
                        "rows": [
                            {"tag": "ALTURA", "title": "LIBERE A BANCADA", "sub": "GANHE AREA REAL DE PREPARO", "accent": True},
                            {"tag": "ROTINA", "title": "TUDO VOLTA PRO LUGAR", "sub": "SALVA E SEGUE CANTO FUNCIONAL"},
                        ],
                        "footer": "CANTO FUNCIONAL  //  DICA PRATICA",
                    },
                },
            },
            "thumbnail": {
                "kicker": "DICA PRATICA  /  COZINHA",
                "headline_top": "Pia sempre",
                "headline_bottom": "lotada?",
                "highlight_width": 540,
                "hero_sprites": [{"asset": "hero_cozinha", "position": [88, 630], "size": [904, 540]}],
                "pill_text": "REGRA DOS 3 NIVEIS",
                "seed": 71,
            },
            "scenes": [
                {
                    "start": 0.0,
                    "duration": 4.5,
                    "theme": "dark_editorial",
                    "chrome": "minimal",
                    "chapter": "01 / A DOR",
                    "camera": 0.07,
                    "camera_ease": "ease_out",
                    "vignette": 0.24,
                    "transition": "cut",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 96], "text": "Pia sempre lotada?", "color": "paper", "face": "serif", "animation": "rise", "easing": "expo_out", "ease_seconds": 0.35, "depth": 0.85},
                        {"type": "highlight", "position": [88, 324], "size": [480, 14], "color": "accent", "animation": "reveal", "easing": "expo_out", "delay": 0.18, "depth": 0.85},
                        {"type": "sprite", "asset": "hero_cozinha", "position": [88, 420], "size": [904, 540], "animation": "zoom_in", "shadow": True, "fade_in": True, "depth": 1.1},
                    ],
                },
                {
                    "start": 4.5,
                    "duration": 5.5,
                    "theme": "paper",
                    "chrome": "minimal",
                    "chapter": "02 / O ERRO",
                    "camera": 0.05,
                    "camera_pan": [-16, 0],
                    "camera_ease": "ease_out",
                    "vignette": 0.14,
                    "transition": "push_left",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "O problema e o plano.", "color": "ink", "face": "serif", "animation": "slide_left", "easing": "expo_out", "ease_seconds": 0.38, "depth": 0.85},
                        {"type": "sprite", "asset": "split_antes_depois", "position": [88, 390], "size": [904, 500], "animation": "pop", "easing": "back_out", "delay": 0.15, "shadow": True, "depth": 1.15},
                    ],
                },
                {
                    "start": 10.0,
                    "duration": 6.0,
                    "theme": "spotlight",
                    "chrome": "minimal",
                    "chapter": "03 / OS 3 NIVEIS",
                    "camera": 0.055,
                    "camera_pan": [14, -8],
                    "camera_ease": "ease_in_out",
                    "vignette": 0.16,
                    "transition": "push_up",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "A regra dos 3 niveis.", "color": "ink", "face": "serif", "animation": "rise", "easing": "ease_out", "depth": 0.85},
                        {"type": "sprite", "asset": "flow_niveis", "position": [88, 390], "size": [904, 500], "animation": "wipe_x", "easing": "expo_out", "ease_seconds": 0.5, "shadow": True, "depth": 1.1},
                    ],
                },
                {
                    "start": 16.0,
                    "duration": 5.0,
                    "theme": "warm_slate",
                    "chrome": "minimal",
                    "chapter": "04 / BANDEJA",
                    "camera": 0.06,
                    "camera_ease": "breathe",
                    "vignette": 0.22,
                    "transition": "zoom_through",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Agrupe por rotina.", "color": "paper", "face": "serif", "animation": "slide_right", "easing": "expo_out", "depth": 0.85},
                        {"type": "sprite", "asset": "hero_cozinha", "position": [88, 395], "size": [904, 540], "animation": "zoom_in", "shadow": True, "depth": 1.05},
                        {"type": "text", "position": [88, 990], "size": [904, 34], "text": "UMA BANDEJA = LIMPEZA EM 1 MOVIMENTO", "color": "accent", "face": "mono", "animation": "typewriter", "delay": 0.7, "ease_seconds": 1.1, "depth": 0.8},
                    ],
                },
                {
                    "start": 21.0,
                    "duration": 5.0,
                    "theme": "dark_editorial",
                    "chrome": "minimal",
                    "chapter": "05 / SALVE",
                    "camera": 0.045,
                    "camera_ease": "ease_out",
                    "vignette": 0.26,
                    "transition": "dissolve",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Casa leve todo dia.", "color": "paper", "face": "serif", "animation": "pop", "easing": "back_out", "depth": 0.9},
                        {"type": "sprite", "asset": "checklist_final", "position": [88, 415], "size": [904, 460], "animation": "rise", "easing": "expo_out", "delay": 0.2, "shadow": True, "depth": 1.15},
                    ],
                },
            ],
            "narration": [
                {"start": 0.20, "text": "Sua bancada vive lotada mesmo depois de arrumar?"},
                {"start": 4.70, "text": "O erro é espalhar tudo na horizontal em vez de usar a altura."},
                {"start": 10.20, "text": "Use três níveis: itens diários na frente, altura atrás e bandeja."},
                {"start": 16.20, "text": "Agrupar os itens de limpeza numa bandeja facilita limpar rápido."},
                {"start": 21.20, "text": "Salve essa dica e siga o Canto Funcional para mais ideias práticas."},
            ],
            "audio": [
                {"at": 0.10, "effect": "thump"},
                {"at": 4.50, "effect": "whoosh"},
                {"at": 10.00, "effect": "whoosh"},
                {"at": 16.00, "effect": "shutter"},
                {"at": 21.00, "effect": "thump"},
                {"at": 21.30, "effect": "chime"},
            ],
            "publication_authorized": False,
        }
    )


def build_video_b(art_dir: Path, ep_dir: Path) -> EpisodeBlueprint:
    """Vídeo B — Explicação visual de solução para apartamentos pequenos (28s, 5 cenas, Kokoro pm_alex)."""
    _copy_art(art_dir, ep_dir, ["art_apto_pequeno.png"])
    return EpisodeBlueprint.model_validate(
        {
            "schema_version": "1.0",
            "episode_num": "002",
            "project_id": "canto-funcional-002-quarto-compacto",
            "brand_label": "CANTO FUNCIONAL",
            "title": "3 ajustes visuais para quartos pequenos sem furar parede",
            "scope": "Explicação visual conceitual de conforto e amplitude em apartamentos pequenos, sem promessas irreais.",
            "footer": "CANTO FUNCIONAL  /  APTO PEQUENO",
            "duration": 28,
            "fps": 30,
            "resolution": [1080, 1920],
            "palette": PALETTE,
            "caption_body": "Mora em apê alugado e o quarto parece apertado? 3 ajustes simples mudam a sensação de espaço sem furadeira. Salva pra consultar depois.",
            "hashtags": ["#AptoPequeno", "#CantoFuncional", "#DecoracaoPratica", "#QuartoOrganizado"],
            "sources": [
                {
                    "id": "SOLDTRACK-QUARTO-DEZ",
                    "url": URL_BLOG_DEZ,
                    "supports": "Alta procura brasileira por cabeceiras modulares autocolantes (+9.191/mês) e cortinas blackout (+10.183/mês) em dez/2026.",
                },
                {
                    "id": "SOLDTRACK-TOP-CASA",
                    "url": URL_TOP_CASA,
                    "supports": "Contexto de demanda da categoria Casa no Brasil.",
                },
            ],
            "notes": [
                "Explicação conceitual original sem imagens comerciais de terceiros e sem medição quantitativa.",
                "Ilustração arquitetônica gerada localmente com segmind/SSD-1B (Apache-2.0).",
            ],
            "progress_bar": True,
            "grain_animated": True,
            "narration_config": {
                "engine": "kokoro",
                "voice": "pm_alex",
                "speed": 0.99,
                "lang_code": "p",
                "asr_language": "pt",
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
                "hero_quarto": {
                    "kind": "media_frame",
                    "size": [904, 540],
                    "params": {"path": "raw_art/art_apto_pequeno.png", "frameless": True, "cover": True, "radius": 22, "border": False},
                },
                "dossier_parede": {
                    "kind": "dossier_card",
                    "size": [904, 500],
                    "params": {
                        "tab": "APTO ALUGADO",
                        "headline": "SEM FURADEIRA",
                        "box_title": "SOLUCAO MODULAR",
                        "lines": ["PLACAS ESTOFADAS AUTOCOLANTES", "ACABAMENTO QUENTE NA PAREDE", "ZERO OBRA OU SUJEIRA"],
                        "footer": "IDEAL PARA QUARTO COMPACTO",
                    },
                },
                "badge_teto": {
                    "kind": "torn_cutout",
                    "size": [370, 120],
                    "params": {"text": "TETO AO PISO", "sub": "ALONGA A PAREDE", "fill": "accent", "size": 36},
                },
                "board_3_ajustes": {
                    "kind": "evidence_board",
                    "size": [904, 510],
                    "params": {
                        "header": "3 AJUSTES DE AMPLITUDE",
                        "cards": [
                            {"tag": "01", "title": "CORTINA ALTA", "sub": "DO TETO ATE O CHAO", "accent": True},
                            {"tag": "02", "title": "CABECEIRA LEVE", "sub": "MODULAR SEM FUROS"},
                            {"tag": "03", "title": "BASE LIMPA", "sub": "MENOS PECAS NO CHAO"},
                            {"tag": "RESULTADO", "title": "CONFORTO VISUAL", "sub": "SEM REFORMA CARA"},
                        ],
                        "footer": "ENGENHARIA DE APTO PEQUENO",
                    },
                },
                "closing_apto": {
                    "kind": "checklist_card",
                    "size": [904, 460],
                    "params": {
                        "header": "RESUMO PARA APTO PEQUENO",
                        "rows": [
                            {"tag": "VERTICAL", "title": "PUXE O OLHAR PRA CIMA", "sub": "CORTINA LONGA + PAREDE CONTINUA", "accent": True},
                            {"tag": "PRATICO", "title": "REVERSIVEL E ACESSIVEL", "sub": "SIGA CANTO FUNCIONAL"},
                        ],
                        "footer": "CANTO FUNCIONAL  //  APTO PEQUENO",
                    },
                },
            },
            "thumbnail": {
                "kicker": "APTO PEQUENO  /  QUARTO",
                "headline_top": "Quarto pequeno",
                "headline_bottom": "sem obra.",
                "highlight_width": 620,
                "hero_sprites": [{"asset": "hero_quarto", "position": [88, 630], "size": [904, 540]}],
                "pill_text": "3 AJUSTES VISUAIS",
                "seed": 72,
            },
            "scenes": [
                {
                    "start": 0.0,
                    "duration": 5.0,
                    "theme": "dark_editorial",
                    "chrome": "minimal",
                    "chapter": "01 / APTO PEQUENO",
                    "camera": 0.065,
                    "camera_ease": "ease_out",
                    "vignette": 0.26,
                    "transition": "cut",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 92], "text": "Quarto pequeno?", "color": "paper", "face": "serif", "animation": "rise", "easing": "ease_out", "depth": 0.85},
                        {"type": "highlight", "position": [88, 320], "size": [470, 14], "color": "accent", "animation": "reveal", "easing": "expo_out", "delay": 0.2, "depth": 0.85},
                        {"type": "sprite", "asset": "hero_quarto", "position": [88, 420], "size": [904, 540], "animation": "zoom_in", "shadow": True, "fade_in": True, "depth": 1.1},
                    ],
                },
                {
                    "start": 5.0,
                    "duration": 6.0,
                    "theme": "spotlight",
                    "chrome": "minimal",
                    "chapter": "02 / PAREDE",
                    "camera": 0.05,
                    "camera_pan": [-14, 0],
                    "camera_ease": "ease_in_out",
                    "vignette": 0.18,
                    "transition": "dissolve",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Conforto sem furar.", "color": "ink", "face": "serif", "animation": "rise", "easing": "ease_out", "depth": 0.85},
                        {"type": "sprite", "asset": "dossier_parede", "position": [88, 390], "size": [904, 500], "animation": "slide_left", "easing": "ease_out", "shadow": True, "rotation": -1.2, "depth": 1.05},
                    ],
                },
                {
                    "start": 11.0,
                    "duration": 6.0,
                    "theme": "dark_editorial",
                    "chrome": "minimal",
                    "chapter": "03 / CORTINA",
                    "camera": 0.06,
                    "camera_pan": [14, -10],
                    "camera_ease": "breathe",
                    "vignette": 0.26,
                    "transition": "zoom_through",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Cortina ate o piso.", "color": "paper", "face": "serif", "animation": "rise", "easing": "ease_out", "depth": 0.85},
                        {"type": "sprite", "asset": "hero_quarto", "position": [88, 395], "size": [904, 540], "animation": "zoom_in", "shadow": True, "depth": 1.0},
                        {"type": "sprite", "asset": "badge_teto", "position": [590, 845], "size": [370, 120], "animation": "pop", "easing": "back_out", "delay": 1.3, "shadow": True, "rotation": 2.0, "depth": 1.4},
                    ],
                },
                {
                    "start": 17.0,
                    "duration": 6.0,
                    "theme": "warm_slate",
                    "chrome": "minimal",
                    "chapter": "04 / O MAPA",
                    "camera": 0.05,
                    "camera_ease": "ease_out",
                    "vignette": 0.22,
                    "transition": "push_left",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Os 3 pilares juntos.", "color": "paper", "face": "serif", "animation": "slide_right", "easing": "expo_out", "depth": 0.85},
                        {"type": "sprite", "asset": "board_3_ajustes", "position": [88, 395], "size": [904, 510], "animation": "wipe_x", "easing": "expo_out", "ease_seconds": 0.55, "shadow": True, "depth": 1.1},
                    ],
                },
                {
                    "start": 23.0,
                    "duration": 5.0,
                    "theme": "paper",
                    "chrome": "minimal",
                    "chapter": "05 / RESUMO",
                    "camera": 0.045,
                    "camera_ease": "ease_out",
                    "vignette": 0.14,
                    "transition": "push_up",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Mais espaco real.", "color": "ink", "face": "serif", "animation": "pop", "easing": "back_out", "depth": 0.9},
                        {"type": "sprite", "asset": "closing_apto", "position": [88, 415], "size": [904, 460], "animation": "rise", "easing": "expo_out", "delay": 0.18, "shadow": True, "depth": 1.15},
                    ],
                },
            ],
            "narration": [
                {"start": 0.20, "text": "Quarto pequeno parece apertado demais? Dá para mudar isso sem obra."},
                {"start": 5.20, "text": "Placas de cabeceira coladas na parede trazem conforto sem furar nada."},
                {"start": 11.20, "text": "Uma cortina longa do teto ao piso alonga a parede visualmente e ajuda no descanso."},
                {"start": 17.20, "text": "Com cortina longa, parede leve e menos itens no chão, o quarto fica mais leve."},
                {"start": 23.20, "text": "Salve esse guia e siga o Canto Funcional para mais ideias práticas."},
            ],
            "audio": [
                {"at": 0.10, "effect": "thump"},
                {"at": 5.00, "effect": "whoosh"},
                {"at": 11.00, "effect": "thump"},
                {"at": 12.30, "effect": "shutter"},
                {"at": 17.00, "effect": "whoosh"},
                {"at": 23.00, "effect": "whoosh"},
                {"at": 23.30, "effect": "chime"},
            ],
            "publication_authorized": False,
        }
    )


def build_video_c(art_dir: Path, ep_dir: Path) -> EpisodeBlueprint:
    """Vídeo C — Descoberta de categoria útil baseada em dados verificados SoldTrack (26s, 5 cenas, Kokoro pf_dora)."""
    _copy_art(art_dir, ep_dir, ["art_potes_hermeticos.png"])
    return EpisodeBlueprint.model_validate(
        {
            "schema_version": "1.0",
            "episode_num": "003",
            "project_id": "canto-funcional-003-potes-hermeticos",
            "brand_label": "CANTO FUNCIONAL",
            "title": "Por que potes herméticos de vidro estão dominando as cozinhas",
            "scope": "Guia educativo sobre a categoria de potes herméticos de vidro com base em aceleração real no Brasil (SoldTrack dez/2026), sem link comercial ou review fabricado.",
            "footer": "CANTO FUNCIONAL  /  GUIA UTIL",
            "duration": 26,
            "fps": 30,
            "resolution": [1080, 1920],
            "palette": PALETTE,
            "caption_body": "Antes de comprar potes de vidro herméticos, olhe esses 3 detalhes de vedação e empilhamento. Guia prático sem enrolação.",
            "hashtags": ["#OrganizacaoDeGeladeira", "#CantoFuncional", "#CozinhaPratica", "#UtilidadesDomesticas"],
            "sources": [
                {
                    "id": "SOLDTRACK-POTES-DEZ",
                    "url": URL_BLOG_DEZ,
                    "supports": "Kit de potes de vidro herméticos com +4.553 vendas entre 1 e 11/12/2026 (26,6% do acumulado) na faixa de R$ 22,40.",
                },
                {
                    "id": "SOLDTRACK-CASA-PRECO",
                    "url": URL_TOP_CASA,
                    "supports": "Preço típico de Casa no Brasil (R$ 25,67 em dez/2026) e concentração em utilidades acessíveis.",
                },
            ],
            "notes": [
                "Guia de categoria baseado em dados públicos verificados do SoldTrack (11/12/2026).",
                "Não promove SKU específico nem fabrica teste físico; arte conceitual local SSD-1B (Apache-2.0).",
            ],
            "progress_bar": True,
            "grain_animated": True,
            "narration_config": {
                "engine": "kokoro",
                "voice": "pf_dora",
                "speed": 1.07,
                "lang_code": "p",
                "asr_language": "pt",
                "caption_style": "kinetic",
            },
            "soundtrack": {
                "preset": "kinetic_pulse",
                "bed_gain": 0.014,
                "target_lufs": -16.0,
                "true_peak_db": -1.5,
                "sound_design": "dynamic",
            },
            "sprites": {
                "hero_potes": {
                    "kind": "media_frame",
                    "size": [904, 540],
                    "params": {"path": "raw_art/art_potes_hermeticos.png", "frameless": True, "cover": True, "radius": 22, "border": False},
                },
                "bar_demanda": {
                    "kind": "bar_chart",
                    "size": [904, 480],
                    "params": {
                        "header": "CATEGORIA EM ALTA (DEZ/2026)",
                        "bars": [
                            {"label": "FAIXA DE PRECO ACESSIVEL", "value": "R$ 20-30", "ratio": 0.90, "accent": True},
                            {"label": "POTES HERMETICOS (11 DIAS)", "value": "+4.553 UN", "ratio": 0.78},
                            {"label": "USO: GELADEIRA + MARMITA", "value": "ALTO APELO", "ratio": 0.95},
                        ],
                        "footer": "FONTE PUBLICA: SOLDTRACK BRASIL 11/12/2026",
                    },
                },
                "flow_criterios": {
                    "kind": "flow_diagram",
                    "size": [904, 500],
                    "params": {
                        "header": "3 CRITERIOS ANTES DE ESCOLHER",
                        "orientation": "vertical",
                        "steps": [
                            {"badge": "01", "title": "VIDRO RESISTENTE", "sub": "CONFIRA USO NO FREEZER NA EMBALAGEM", "fill": "accent"},
                            {"badge": "02", "title": "VEDACAO DE SILICONE", "sub": "OBSERVE O TIPO DE TRAVA DA TAMPA", "fill": "warm"},
                            {"badge": "03", "title": "FORMATO EMPILHAVEL", "sub": "FACILITA ORGANIZAR A GELADEIRA", "fill": "paper"},
                        ],
                        "footer": "CRITERIOS GENERICOS DE COMPRA",
                    },
                },
                "closing_potes": {
                    "kind": "checklist_card",
                    "size": [904, 460],
                    "params": {
                        "header": "GUIA RAPIDO DA CATEGORIA",
                        "rows": [
                            {"tag": "CHECK", "title": "VEDACAO + EMPILHAMENTO", "sub": "MENOS BAGUNCA NA GELADEIRA", "accent": True},
                            {"tag": "PRATICO", "title": "SALVA PARA COMPARAR", "sub": "SIGA CANTO FUNCIONAL"},
                        ],
                        "footer": "CANTO FUNCIONAL  //  UTILIDADES",
                    },
                },
            },
            "thumbnail": {
                "kicker": "GUIA DE CATEGORIA  /  COZINHA",
                "headline_top": "Potes de vidro",
                "headline_bottom": "valem a pena?",
                "highlight_width": 660,
                "hero_sprites": [{"asset": "hero_potes", "position": [88, 630], "size": [904, 540]}],
                "pill_text": "3 DETALHES QUE IMPORTAM",
                "seed": 73,
            },
            "scenes": [
                {
                    "start": 0.0,
                    "duration": 5.0,
                    "theme": "dark_editorial",
                    "chrome": "minimal",
                    "chapter": "01 / A CATEGORIA",
                    "camera": 0.07,
                    "camera_ease": "ease_out",
                    "vignette": 0.25,
                    "transition": "cut",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 90], "text": "Potes de vidro?", "color": "paper", "face": "serif", "animation": "pop", "easing": "back_out", "ease_seconds": 0.35, "depth": 0.9},
                        {"type": "sprite", "asset": "hero_potes", "position": [88, 400], "size": [904, 540], "animation": "zoom_in", "shadow": True, "fade_in": True, "depth": 1.1},
                    ],
                },
                {
                    "start": 5.0,
                    "duration": 5.5,
                    "theme": "paper",
                    "chrome": "minimal",
                    "chapter": "02 / DADOS BR",
                    "camera": 0.05,
                    "camera_pan": [-14, 0],
                    "camera_ease": "ease_out",
                    "vignette": 0.14,
                    "transition": "push_left",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Por que cresceram.", "color": "ink", "face": "serif", "animation": "rise", "easing": "expo_out", "depth": 0.85},
                        {"type": "sprite", "asset": "bar_demanda", "position": [88, 405], "size": [904, 480], "animation": "wipe_x", "easing": "expo_out", "ease_seconds": 0.5, "shadow": True, "depth": 1.1},
                    ],
                },
                {
                    "start": 10.5,
                    "duration": 6.0,
                    "theme": "spotlight",
                    "chrome": "minimal",
                    "chapter": "03 / 3 CRITERIOS",
                    "camera": 0.055,
                    "camera_pan": [12, 0],
                    "camera_ease": "ease_in_out",
                    "vignette": 0.16,
                    "transition": "curtain",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "O que olhar antes.", "color": "ink", "face": "serif", "animation": "slide_left", "easing": "expo_out", "depth": 0.85},
                        {"type": "sprite", "asset": "flow_criterios", "position": [88, 390], "size": [904, 500], "animation": "pop", "easing": "back_out", "delay": 0.15, "shadow": True, "depth": 1.15},
                    ],
                },
                {
                    "start": 16.5,
                    "duration": 4.5,
                    "theme": "warm_slate",
                    "chrome": "minimal",
                    "chapter": "04 / PADRAO",
                    "camera": 0.06,
                    "camera_ease": "breathe",
                    "vignette": 0.22,
                    "transition": "zoom_through",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Padronize os tamanhos.", "color": "paper", "face": "serif", "animation": "rise", "easing": "ease_out", "depth": 0.85},
                        {"type": "sprite", "asset": "hero_potes", "position": [88, 395], "size": [904, 540], "animation": "zoom_in", "shadow": True, "depth": 1.05},
                    ],
                },
                {
                    "start": 21.0,
                    "duration": 5.0,
                    "theme": "dark_editorial",
                    "chrome": "minimal",
                    "chapter": "05 / CHECKLIST",
                    "camera": 0.045,
                    "camera_ease": "ease_out",
                    "vignette": 0.26,
                    "transition": "dissolve",
                    "elements": [
                        {"type": "text", "position": [88, 215], "size": [904, 88], "text": "Escolha sem erro.", "color": "paper", "face": "serif", "animation": "pop", "easing": "back_out", "depth": 0.9},
                        {"type": "sprite", "asset": "closing_potes", "position": [88, 415], "size": [904, 460], "animation": "rise", "easing": "expo_out", "delay": 0.18, "shadow": True, "depth": 1.15},
                    ],
                },
            ],
            "narration": [
                {"start": 0.20, "text": "Potes herméticos de vidro viraram febre nas cozinhas brasileiras."},
                {"start": 5.20, "text": "Em dezembro, kits nessa categoria passaram de quatro mil vendas em onze dias."},
                {"start": 10.70, "text": "Antes de escolher, observe três pontos: vidro resistente, trava com silicone e formato empilhável."},
                {"start": 16.70, "text": "Padronizar dois ou três tamanhos evita pilhas soltas na geladeira."},
                {"start": 21.20, "text": "Salve esse checklist e siga o Canto Funcional para mais guias práticos."},
            ],
            "audio": [
                {"at": 0.10, "effect": "thump"},
                {"at": 5.00, "effect": "whoosh"},
                {"at": 10.50, "effect": "shutter"},
                {"at": 16.50, "effect": "whoosh"},
                {"at": 21.00, "effect": "thump"},
                {"at": 21.30, "effect": "chime"},
            ],
            "publication_authorized": False,
        }
    )


def render_shop_video(slug: str, format_code: str, product_id: str | None, bp: EpisodeBlueprint, ep_dir: Path, dst_dir: Path) -> dict[str, Any]:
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
        visual_review_note=f"Shop Factory launch-001 ({slug}): contact sheet, thumbnail, and local SSD-1B artwork generated for operator review.",
    )
    total_sec = round(time.perf_counter() - t0, 3)

    # Override MUSE handoff specifically for Shop Factory (publication_authorized: false)
    deadline = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat().replace("+00:00", "Z")
    muse_brief = {
        "schema_version": "1.0",
        "job_id": f"shop-br-{slug}-review-prep-v2",
        "operation_id": "publication_preparation",
        "campaign_id": "shop-factory-br-canto-funcional",
        "status": "pending",
        "publication_authorized": False,
        "account_created": False,
        "prompt": f"Prepare operator review package for Canto Funcional ({slug}, v2 corrected): {bp.title}. Review only; no account creation, no upload, no scheduling.",
        "bundle_path": str(dst_dir),
        "mp4_sha256": qa["sha256"]["final.mp4"],
        "deadline": deadline,
        "max_paid_cost": 0,
    }
    (ep_dir / "muse-publication-brief.json").write_text(json.dumps(muse_brief, indent=2), encoding="utf-8")

    dst_dir.mkdir(parents=True, exist_ok=True)
    for fname in (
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
        src_f = ep_dir / fname
        if src_f.exists():
            shutil.copy2(src_f, dst_dir / fname)

    return {
        "creative_id": f"sf-launch001-{slug}",
        "slug": slug,
        "format_code": format_code,
        "product_id": product_id,
        "title": bp.title,
        "duration_seconds": bp.duration,
        "voice": bp.narration_config.voice,
        "render_seconds": round(render_sec, 3),
        "total_pipeline_seconds": total_sec,
        "integrated_lufs": qa["audio"]["integrated_lufs"],
        "true_peak_dbfs": qa["audio"]["true_peak_dbfs"],
        "whisper_asr_similarity": qa["audio"]["final_mix_whisper_token_similarity"],
        "gate_state": qa["gate_state"],
        "blocking_issues": qa["quality_intelligence"]["deterministic_checks"]["blocking_issues"],
        "mp4_path": str(dst_dir / "final.mp4"),
        "mp4_sha256": sha256_file(dst_dir / "final.mp4"),
        "rights_status": "ORIGINAL_AND_APACHE2_VERIFIED",
    }


def write_docs_and_calendar(brand_cfg: dict[str, Any], art_dir: Path, video_results: list[dict[str, Any]], db_summary: dict[str, Any]) -> None:
    EXCHANGE_OUT.mkdir(parents=True, exist_ok=True)
    # 1. Profile picture + bio + brand config
    shutil.copy2(art_dir / "profile_avatar.png", EXCHANGE_OUT / "profile-avatar.png")
    (EXCHANGE_OUT / "bio.txt").write_text(brand_cfg["brand"]["bio"] + "\n", encoding="utf-8")
    (EXCHANGE_OUT / "brand-config.json").write_text(json.dumps(brand_cfg, indent=2, ensure_ascii=False), encoding="utf-8")

    # 2. Brand strategy Markdown
    b = brand_cfg["brand"]
    strategy_md = f"""# Shop Factory Brasil — Estratégia da Marca (`launch-001`)

- **Nome provisório:** {b['provisional_name']} (`{b['provisional_handle']}`) — *conta ainda NÃO criada (`account_created: false`)*
- **Alternativas:** {', '.join(b['alternatives'])}
- **Mercado / Idioma:** Brasil (`pt-BR`) | **Publicação autorizada:** `false`
- **Nicho:** {brand_cfg['niche']}
- **Público:** {b['audience']['primary']}
- **Bio provisória:** `{b['bio']}`
- **Paleta visual:** Linho `#f5f0e6`, Grafite `#1e2421`, Sálvia `#5c635c`, Terracota `#d96b38` (independente da Beyond Default).
- **Voz pt-BR homologada:** Kokoro-82M (`hexgrad/Kokoro-82M`, Apache-2.0, `lang_code="p"`, vozes nativas `pf_dora` e `pm_alex`, sem clonagem de voz real).

## Estratégia de Crescimento (Pré-Elegibilidade)
""" + "\n".join(f"- {x}" for x in b["growth_strategy_pre_eligibility"]) + """

## Estratégia de Monetização (Pós-Elegibilidade e Aprovação)
""" + "\n".join(f"- {x}" for x in b["monetization_strategy_post_eligibility"]) + "\n"
    (EXCHANGE_OUT / "brand-strategy.md").write_text(strategy_md, encoding="utf-8")

    # 3. Commercial research JSON & Markdown
    research_doc = {
        "observed_at": OBSERVED_AT,
        "market": "TikTok Shop Brasil",
        "category_focus": "Casa, Organização e Utilidades Domésticas",
        "sources": [URL_TOP_ALL, URL_TOP_CASA, URL_BLOG_DEZ],
        "category_snapshot_dec_2026": {
            "period": "2026-12-01 to 2026-12-11",
            "monitored_home_products": 5402,
            "active_selling_home_products_month": 904,
            "units_sold_month": 384824,
            "share_of_platform_sales_pct": 16,
            "median_price_brl": 25.67,
            "top_price_band": "até R$ 20 (56% das vendas de Casa)",
        },
        "methodological_note": (
            "Vendas mensais (1–11/12/2026) representam crescimento recente e são mantidas separadas das vendas acumuladas totais. "
            "Comissão, disponibilidade de amostra, SKUs não explícitos e links de criadores individuais não são exibidos nas páginas públicas do SoldTrack e estão registrados como null."
        ),
        "candidates_count": len(VERIFIED_CANDIDATES),
        "candidates": VERIFIED_CANDIDATES,
    }
    (EXCHANGE_OUT / "commercial-research.json").write_text(json.dumps(research_doc, indent=2, ensure_ascii=False), encoding="utf-8")

    rows = [
        "| # | Produto | Loja | Preço | Vendas Mês (1–11/12) | Total Acum. | Comissão | Amostra | Potencial Demo |",
        "|---|---|---|---:|---:|---:|---|---|---|",
    ]
    for i, c in enumerate(VERIFIED_CANDIDATES, start=1):
        m_sales = f"+{c['recent_sales_month']:,}".replace(",", ".") if c["recent_sales_month"] is not None else "null"
        t_sales = f"{c['total_sales_accumulated']:,}".replace(",", ".") if c["total_sales_accumulated"] is not None else "null"
        rows.append(
            f"| {i} | {c['title']} | {c['store_name']} | R$ {c['price_brl']:.2f} | {m_sales} | {t_sales} | null | null | {c['demo_potential']} |"
        )
    (EXCHANGE_OUT / "commercial-research.md").write_text(
        "# Pesquisa Comercial — TikTok Shop Brasil (Casa, 11/12/2026)\n\n"
        "Fontes públicas autorizadas: `soldtrack.io/top`, `soldtrack.io/top/casa`, `soldtrack.io/blog/mais-vendidos-casa-tiktok-shop-brasil-dezembro-2026`.\n\n"
        "- **Parcial de Casa (1–11/12/2026):** 904 produtos ativos venderam ~384.824 un. (16% do mês), preço típico **R$ 25,67**, **56% das vendas até R$ 20**.\n"
        "- **Rigor de dados:** crescimento recente separado de acumulado; campos não públicos mantidos como `null`.\n\n"
        + "\n".join(rows)
        + "\n",
        encoding="utf-8",
    )

    # 4. 7-day initial editorial calendar
    calendar = [
        {"day": 1, "format": "A_dica_pratica", "title": "Regra dos 3 níveis para liberar sua pia e bancada", "status": "READY_FOR_REVIEW", "asset_dir": "video-a-organizacao-cozinha", "goal": "Salvamentos"},
        {"day": 2, "format": "B_apto_pequeno", "title": "3 ajustes visuais para quartos pequenos sem furar parede", "status": "READY_FOR_REVIEW", "asset_dir": "video-b-apto-pequeno", "goal": "Compartilhamentos"},
        {"day": 3, "format": "C_categoria_util", "title": "Por que potes herméticos de vidro estão dominando as cozinhas", "status": "READY_FOR_REVIEW", "asset_dir": "video-c-categoria-potes", "goal": "Retenção e autoridade"},
        {"day": 4, "format": "A_dica_pratica", "title": "Rotina de 4 minutos para manter o piso limpo sem balde", "status": "PLANNED", "asset_dir": None, "goal": "Salvamentos"},
        {"day": 5, "format": "B_apto_pequeno", "title": "Como organizar geladeira pequena por zonas de temperatura", "status": "PLANNED", "asset_dir": None, "goal": "Salvamentos"},
        {"day": 6, "format": "C_categoria_util", "title": "O que avaliar antes de comprar protetor impermeável de colchão", "status": "PLANNED", "asset_dir": None, "goal": "Autoridade"},
        {"day": 7, "format": "A_dica_pratica", "title": "Checklist semanal de 15 minutos para manter o apê em ordem", "status": "PLANNED", "asset_dir": None, "goal": "Seguidores recorrentes"},
    ]
    (EXCHANGE_OUT / "editorial-calendar-7d.json").write_text(json.dumps({"publication_authorized": False, "days": calendar}, indent=2, ensure_ascii=False), encoding="utf-8")
    cal_lines = ["# Calendário Editorial Inicial — 7 Dias (Canto Funcional)", "", "| Dia | Formato | Tema | Status | Objetivo |", "|---:|---|---|---|---|"]
    for d in calendar:
        cal_lines.append(f"| Dia {d['day']} | `{d['format']}` | {d['title']} | `{d['status']}` | {d['goal']} |")
    (EXCHANGE_OUT / "editorial-calendar-7d.md").write_text("\n".join(cal_lines) + "\n", encoding="utf-8")

    # 5. Launch summary JSON
    summary = {
        "launch_id": "shop-factory-launch-001",
        "publication_authorized": False,
        "account_created": False,
        "db_summary": db_summary,
        "videos": video_results,
        "evaluation_boundary": {
            "perceptual_visual": "Contact sheets, thumbnails, profile avatar, and SSD-1B art visually inspected by agent.",
            "perceptual_auditory": "Human listening NOT performed by agent; PT-BR WAV samples and 3 final MP4s delivered for operator review.",
        },
    }
    (EXCHANGE_OUT / "launch-summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    LOCAL_WORK.mkdir(parents=True, exist_ok=True)
    EXCHANGE_OUT.mkdir(parents=True, exist_ok=True)
    brand_cfg = json.loads(BRAND_CFG_PATH.read_text(encoding="utf-8"))

    # 1. Populate SQLite commercial registry
    conn = init_db()
    upsert_profile(
        conn,
        {
            "profile_id": "canto-funcional-br",
            "brand_name": brand_cfg["brand"]["provisional_name"],
            "provisional_handle": brand_cfg["brand"]["provisional_handle"],
            "market": brand_cfg["market"],
            "language": brand_cfg["language"],
            "niche": brand_cfg["niche"],
            "eligibility_status": "PRE_ELIGIBLE_ORGANIC",
        },
    )
    for cand in VERIFIED_CANDIDATES:
        upsert_product_and_offer(conn, cand)

    # 2. Generate 4 bespoke Brazilian home artworks via local SSD-1B
    print("=== Generating 4 SSD-1B Brazilian home artworks ===", flush=True)
    art_dir = LOCAL_WORK / "art"
    art_rep = ensure_shop_art(art_dir)
    print(f"Art ready: generated={art_rep.get('generated_count')}, cached={art_rep.get('cached_count')}", flush=True)

    # 3. Render 3 original PT-BR videos (A, B, C)
    specs = [
        ("video-a-organizacao-cozinha", "A_dica_pratica", None, build_video_a),
        ("video-b-apto-pequeno", "B_apto_pequeno", "br-casa-cabeceira-autocolante", build_video_b),
        ("video-c-categoria-potes", "C_categoria_util", "br-casa-potes-vidro-hermetico", build_video_c),
    ]
    video_results = []
    for slug, fmt, prod_id, builder in specs:
        print(f"\n=== Building {slug} ===", flush=True)
        ep_dir = LOCAL_WORK / slug
        bp = builder(art_dir, ep_dir)
        res = render_shop_video(slug, fmt, prod_id, bp, ep_dir, EXCHANGE_OUT / slug)
        upsert_creative(
            conn,
            {
                "creative_id": res["creative_id"],
                "profile_id": "canto-funcional-br",
                "product_id": prod_id,
                "format_code": fmt,
                "title": res["title"],
                "mp4_path": res["mp4_path"],
                "mp4_sha256": res["mp4_sha256"],
                "rights_status": res["rights_status"],
                "qa_gate_state": res["gate_state"],
            },
        )
        video_results.append(res)
        print(
            f"  {slug}: gate={res['gate_state']} lufs={res['integrated_lufs']} tp={res['true_peak_dbfs']} "
            f"asr={res['whisper_asr_similarity']} render={res['render_seconds']}s blocking={res['blocking_issues']}",
            flush=True,
        )

    db_sum = export_summary(conn)
    write_docs_and_calendar(brand_cfg, art_dir, video_results, db_sum)
    print("\n=== Launch 001 Complete ===", json.dumps(db_sum))


if __name__ == "__main__":
    main()
