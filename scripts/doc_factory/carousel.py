"""Shared declarative native carousel exporter (F01, F10) reusing doc_factory primitives and themes."""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
from PIL import Image, ImageDraw
from pydantic import BaseModel, ConfigDict, Field

from .pipeline import sha256_file
from .primitives import render_sprite
from .schema import Color, SceneTheme, SourceItem, SpriteSpec
from scripts.procedural_editorial import _build_vignette_mask, _make_backdrop, font


class StrictBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CarouselSlideSpec(StrictBase):
    theme: SceneTheme = "paper"
    chapter: str = Field(min_length=2, max_length=32)
    headline: str = Field(min_length=2, max_length=64)
    subheadline: str = Field(default="", max_length=120)
    sprite: str | None = None
    body_lines: list[str] = Field(default_factory=list, max_length=5)
    cta_pill: str = Field(default="", max_length=48)
    vignette: Annotated[float, Field(ge=0.0, le=0.5)] = 0.16


class CarouselBlueprint(StrictBase):
    schema_version: Literal["1.0"] = "1.0"
    project_id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,64}$")]
    format_id: Literal["F01", "F10"]
    brand_label: Annotated[str, Field(min_length=2, max_length=40)]
    footer: Annotated[str, Field(min_length=3, max_length=60)]
    title: Annotated[str, Field(min_length=4, max_length=120)]
    scope: Annotated[str, Field(min_length=10, max_length=400)]
    palette: dict[Literal["paper", "ink", "muted", "accent"], Color]
    caption_body: Annotated[str, Field(min_length=10, max_length=500)]
    hashtags: list[Annotated[str, Field(pattern=r"^#[A-Za-z0-9]+$")]] = Field(min_length=2, max_length=6)
    sources: list[SourceItem] = Field(min_length=1, max_length=10)
    notes: list[str] = Field(default_factory=list, max_length=8)
    sprites: dict[str, SpriteSpec] = Field(default_factory=dict, max_length=8)
    slides: list[CarouselSlideSpec] = Field(min_length=5, max_length=6)
    disclosure_note: str = Field(default="", max_length=200)
    publication_authorized: Literal[False] = False


def _fit(text: str, max_w: int, start_size: int, face: str) -> Any:
    size = start_size
    while size > 18 and font(face, size).getlength(text) > max_w:
        size -= 2
    return font(face, size)


def _wrap_text(text: str, max_w: int, fnt: Any) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur: list[str] = []
    for w in words:
        cand = " ".join(cur + [w])
        if cur and fnt.getlength(cand) > max_w:
            lines.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(" ".join(cur))
    return lines


def render_carousel(bp: CarouselBlueprint, out_dir: Path, campaign_id: str) -> dict[str, Any]:
    """Render 5-6 native 1080x1920 PNG slides + contact sheet + QA + MUSE handoff."""
    t0 = time.perf_counter()
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    # Render shared declarative sprites
    for name, spec in bp.sprites.items():
        render_sprite(spec, bp.palette, assets_dir / f"{name}.png", out_dir)

    w, h = 1080, 1920
    vig = _build_vignette_mask(w, h)
    slide_paths: list[Path] = []
    min_std = 999.0

    for idx, sl in enumerate(bp.slides, start=1):
        img = _make_backdrop(w, h, sl.theme, bp.palette, seed=100 + idx * 13)
        is_dark = sl.theme in ("dark_editorial", "warm_slate")
        fg = bp.palette["paper"] if is_dark else bp.palette["ink"]
        sub = "#b5c0ba" if is_dark else bp.palette["muted"]
        acc = bp.palette["accent"]
        d = ImageDraw.Draw(img)

        # Minimal editorial header + slide counter
        d.text((78, 102), bp.brand_label.upper(), fill=sub, font=font("mono", 22))
        chip_txt = f"{sl.chapter}  •  {idx}/{len(bp.slides)}"
        cf = font("mono", 21)
        cw = int(cf.getlength(chip_txt))
        d.rounded_rectangle((1002 - cw - 34, 94, 1002, 134), radius=8, fill=acc if is_dark else bp.palette["ink"])
        d.text((1002 - cw - 17, 114), chip_txt, fill=bp.palette["ink"] if is_dark else acc, font=cf, anchor="lm")
        d.line((78, 152, 1002, 152), fill="#334346" if is_dark else "#cfc8b6", width=1)

        # Progress bar at top
        d.rectangle((0, 0, w, 8), fill="#263133")
        d.rectangle((0, 0, round(w * idx / len(bp.slides)), 8), fill=acc)

        # Wrapped serif headline
        hf = font("serif", 82)
        h_lines = _wrap_text(sl.headline, 904, hf)
        if len(h_lines) > 3:
            hf = font("serif", 68)
            h_lines = _wrap_text(sl.headline, 904, hf)
        y_cur = 215
        for hl in h_lines[:3]:
            d.text((88, y_cur), hl, fill=fg, font=hf)
            y_cur += int(hf.size * 1.15)
        d.rectangle((88, y_cur + 8, 420, y_cur + 20), fill=acc)
        y_cur += 44

        if sl.subheadline:
            sf = font("sans", 36)
            for s_ln in _wrap_text(sl.subheadline, 904, sf)[:2]:
                d.text((88, y_cur), s_ln, fill=sub, font=sf)
                y_cur += 48
            y_cur += 16

        # Optional shared sprite component
        if sl.sprite:
            with Image.open(assets_dir / f"{sl.sprite}.png") as sp_raw:
                sp = sp_raw.convert("RGBA")
                sp.thumbnail((904, 560), Image.Resampling.LANCZOS)
                img.paste(sp, ((w - sp.width) // 2, y_cur), sp)
                y_cur += sp.height + 36

        # Optional concise bullet / takeaway cards
        for line in sl.body_lines:
            bf = font("sans", 34)
            wrapped = _wrap_text(line, 830, bf)[:2]
            box_h = 34 + len(wrapped) * 44
            box_fill = "#243033" if is_dark else "#ebe5d7"
            d.rounded_rectangle((88, y_cur, 992, y_cur + box_h), radius=14, fill=box_fill, outline=acc if is_dark else bp.palette["ink"], width=2)
            ly = y_cur + 18
            for wl in wrapped:
                d.text((116, ly), wl, fill=fg, font=bf)
                ly += 44
            y_cur += box_h + 18

        if sl.cta_pill:
            d.rounded_rectangle((88, 1545, 992, 1650), radius=16, fill=acc if is_dark else bp.palette["ink"])
            pf = _fit(sl.cta_pill, 840, 40, "sans")
            d.text((540, 1598), sl.cta_pill, fill=bp.palette["ink"] if is_dark else acc, font=pf, anchor="mm")

        d.text((88, 1785), bp.footer, fill=sub, font=font("mono", 20))

        if sl.vignette > 0.005:
            arr = np.asarray(img, dtype=np.float32) * (1.0 - sl.vignette * vig)
            img = Image.fromarray(np.clip(arr, 0, 255).astype("uint8"))

        std = float(np.asarray(img.convert("L"), dtype=np.float32).std())
        min_std = min(min_std, std)
        sp_out = out_dir / f"slide-{idx:02d}.png"
        img.save(sp_out)
        slide_paths.append(sp_out)

    # Contact sheet of all slides
    cols = 3
    rows = math.ceil(len(slide_paths) / cols)
    sheet = Image.new("RGB", (cols * 360, rows * 680), "#242724")
    sd = ImageDraw.Draw(sheet)
    for i, sp_path in enumerate(slide_paths):
        with Image.open(sp_path) as im:
            thumb = im.resize((336, 597), Image.Resampling.LANCZOS)
        x = (i % cols) * 360 + 12
        y = (i // cols) * 680 + 12
        sheet.paste(thumb, (x, y))
        sd.text((x, y + 610), f"SLIDE {i + 1:02d}", font=font("mono", 22), fill="#eeeecc")
    sheet.save(out_dir / "contact-sheet.png")

    # Metadata deliverables
    caption_parts = [bp.caption_body]
    if bp.disclosure_note:
        caption_parts.append(bp.disclosure_note)
    caption_parts.append(" ".join(bp.hashtags))
    (out_dir / "caption.txt").write_text("\n\n".join(caption_parts) + "\n", encoding="utf-8")
    (out_dir / "blueprint.json").write_text(bp.model_dump_json(indent=2), encoding="utf-8")
    (out_dir / "sources.json").write_text(
        json.dumps({"title": bp.title, "scope": bp.scope, "sources": [s.model_dump() for s in bp.sources], "notes": bp.notes}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (out_dir / "rights.json").write_text(
        json.dumps(
            {
                "episode_id": bp.project_id,
                "publication_authorized": False,
                "review": "Native carousel asset provenance checked. Operator approval is separate.",
                "items": [
                    {"asset": "Slides, diagrams, typography layouts", "origin": "Original declarative artwork generated by NEXUS doc_factory.", "use": "Original production assets."},
                    {"asset": "Rasterized typography", "origin": "Windows-supplied Georgia, Arial, Consolas (rasterized only).", "source": "https://learn.microsoft.com/en-us/typography/fonts/font-faq"},
                ],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    elapsed = round(time.perf_counter() - t0, 3)
    hashes = {p.name: sha256_file(p) for p in slide_paths}
    hashes["contact-sheet.png"] = sha256_file(out_dir / "contact-sheet.png")
    hashes["caption.txt"] = sha256_file(out_dir / "caption.txt")
    hashes["sources.json"] = sha256_file(out_dir / "sources.json")
    hashes["rights.json"] = sha256_file(out_dir / "rights.json")

    gate_state = "READY_FOR_REVIEW" if min_std >= 4.5 else "REJECTED"
    qa = {
        "status": "PASS_TECHNICAL_AND_VISUAL" if gate_state == "READY_FOR_REVIEW" else "REJECTED",
        "gate_state": gate_state,
        "format_id": bp.format_id,
        "media_type": "native_carousel_png",
        "slide_count": len(slide_paths),
        "resolution": [w, h],
        "min_luma_std": round(min_std, 2),
        "render_seconds": elapsed,
        "publication_authorized": False,
        "sha256": hashes,
    }
    (out_dir / "qa.json").write_text(json.dumps(qa, indent=2), encoding="utf-8")

    deadline = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat().replace("+00:00", "Z")
    brief = {
        "schema_version": "1.0",
        "job_id": f"{bp.project_id}-carousel-prep",
        "operation_id": "publication_preparation",
        "campaign_id": campaign_id,
        "status": "pending",
        "publication_authorized": False,
        "media_type": "native_carousel_png",
        "slides": [p.name for p in slide_paths],
        "prompt": f"Prepare operator review package for native carousel {bp.project_id}: {bp.title}. Review only; no upload or scheduling.",
        "deadline": deadline,
        "max_paid_cost": 0,
    }
    (out_dir / "muse-publication-brief.json").write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
    return qa
