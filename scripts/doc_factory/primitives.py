"""Reusable procedural editorial components for Beyond Default. Declarative JSON-driven only."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .schema import EpisodeBlueprint, SpriteSpec

FONT_DIR = Path("C:/Windows/Fonts")
DEFAULT_COLORS = {
    "accent": "#c8ff00",
    "ink": "#1b2324",
    "muted": "#515b55",
    "gray": "#aeb4a8",
    "paper": "#eee9d9",
    "paper_bg": "#e9e4d5",
    "shadow": "#777e72",
    "warm": "#ded7c3",
    "dark_panel": "#243336",
    "dark_cell": "#2d3a3c",
}


@lru_cache(maxsize=64)
def get_font(size: int, face: str = "sans") -> ImageFont.FreeTypeFont:
    mapping = {
        "serif": "georgiab.ttf",
        "sans": "arialbd.ttf",
        "mono": "consola.ttf",
        "monob": "consolab.ttf",
    }
    return ImageFont.truetype(str(FONT_DIR / mapping.get(face, "arialbd.ttf")), max(10, int(size)))


def resolve_color(name: str | None, palette: dict[str, str], default: str = "paper") -> str:
    key = name or default
    if key.startswith("#") and len(key) == 7:
        return key
    if key in palette:
        return palette[key]
    return DEFAULT_COLORS.get(key, DEFAULT_COLORS[default])


def fit_text(d: ImageDraw.ImageDraw, text: str, max_w: int, start_size: int, face: str = "monob") -> ImageFont.FreeTypeFont:
    size = start_size
    while size > 12 and get_font(size, face).getlength(text) > max_w:
        size -= 1
    return get_font(size, face)


def draw_box(
    d: ImageDraw.ImageDraw,
    rect: tuple[int, int, int, int],
    fill: str = DEFAULT_COLORS["paper"],
    outline: str = DEFAULT_COLORS["ink"],
    radius: int = 14,
    width: int = 5,
    shadow: bool = True,
) -> None:
    x1, y1, x2, y2 = rect
    if shadow:
        d.rounded_rectangle((x1 + 12, y1 + 14, x2 + 12, y2 + 14), radius, fill=DEFAULT_COLORS["shadow"])
    d.rounded_rectangle(rect, radius, fill=fill, outline=outline, width=width)


def draw_torn_rect(
    d: ImageDraw.ImageDraw,
    rect: tuple[int, int, int, int],
    fill: str = DEFAULT_COLORS["paper"],
    outline: str = DEFAULT_COLORS["ink"],
    width: int = 5,
    shadow: bool = True,
    jagged_left: bool = False,
    jagged_right: bool = False,
) -> None:
    x1, y1, x2, y2 = rect
    pts: list[tuple[float, float]] = []
    if jagged_left:
        steps = max(4, (y2 - y1) // 26)
        for i in range(steps + 1):
            pts.append((x1 + (10 if i % 2 else 0), y1 + (y2 - y1) * i / steps))
    else:
        pts.extend([(x1, y1), (x1, y2)])
    if jagged_right:
        steps = max(4, (y2 - y1) // 26)
        for i in range(steps, -1, -1):
            pts.append((x2 - (10 if i % 2 else 0), y1 + (y2 - y1) * i / steps))
    else:
        pts.extend([(x2, y2), (x2, y1)])
    if shadow:
        d.polygon([(px + 10, py + 12) for px, py in pts], fill=DEFAULT_COLORS["shadow"])
    d.polygon(pts, fill=fill, outline=outline, width=width)


def apply_paper_grain(w: int, h: int, paper_hex: str, seed: int = 21) -> Image.Image:
    rgb = np.array(tuple(bytes.fromhex(paper_hex[1:])))
    noise = np.random.default_rng(seed).normal(0, 2.7, (h, w, 1))
    return Image.fromarray(np.clip(rgb + noise, 0, 255).astype("uint8")).convert("RGBA")


def _render_dossier_card(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, warm, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], DEFAULT_COLORS["warm"], pal["muted"]
    tab_label = str(p.get("tab", "CASE FILE"))
    d.polygon([(30, 26), (310, 26), (345, 80), (30, 80)], fill=warm, outline=ink, width=5)
    d.text((58, 53), tab_label, font=get_font(23, "monob"), fill=ink, anchor="lm")
    draw_box(d, (20, 76, w - 30, h - 24), fill=paper, outline=ink)
    headline = str(p.get("headline", "RECORD"))
    d.text((54, 114), headline, font=fit_text(d, headline, w - 140, 40, "monob"), fill=ink)
    d.line((54, 172, w - 66, 172), fill=ink, width=4)

    box_title = str(p.get("box_title", ""))
    lines = p.get("lines", [])
    box_top = 198
    box_bottom = h - 92
    d.rounded_rectangle((50, box_top, w - 62, box_bottom), radius=10, fill=ink)
    if box_title:
        d.text((76, box_top + 22), box_title, font=fit_text(d, box_title, w - 170, 23, "monob"), fill=acc)
    y_cur = box_top + (68 if box_title else 28)
    for line in lines[:5]:
        d.text((76, y_cur), str(line), font=fit_text(d, str(line), w - 170, 24, "mono"), fill=paper)
        y_cur += 38
    foot = str(p.get("footer", ""))
    if foot:
        d.text((54, h - 72), foot, font=fit_text(d, foot, w - 140, 24, "monob"), fill=muted)


def _render_split_compare(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, warm, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], DEFAULT_COLORS["warm"], pal["muted"]
    orientation = p.get("orientation", "vertical")
    panels = p.get("panels", [])[:2]
    if orientation == "horizontal" and len(panels) == 2:
        gap = 24
        pw = (w - 40 - gap) // 2
        rects = [(16, 16, 16 + pw, h - 24), (16 + pw + gap, 16, w - 26, h - 24)]
    else:
        gap = 26
        ph = (h - 40 - gap) // 2
        rects = [(16, 16, w - 26, 16 + ph), (16, 16 + ph + gap, w - 26, h - 24)]

    for idx, (panel, rect) in enumerate(zip(panels, rects)):
        x1, y1, x2, y2 = rect
        dark = bool(panel.get("dark", idx == 0))
        fill = ink if dark else paper
        fg = paper if dark else ink
        title_col = acc if dark else ink
        draw_box(d, rect, fill=fill, outline=ink)
        title = str(panel.get("title", ""))
        d.text((x1 + 32, y1 + 28), title, font=fit_text(d, title, (x2 - x1) - 64, 28, "monob"), fill=title_col)

        chips = panel.get("chips", [])
        if chips:
            n = len(chips)
            avail = (x2 - x1) - 64
            cw = min(130, (avail - (n - 1) * 14) // max(1, n))
            cy1 = y1 + 84
            cy2 = min(y2 - 74, cy1 + 78)
            for ci, ch in enumerate(chips):
                cx = x1 + 32 + ci * (cw + 14)
                hi = isinstance(ch, dict) and ch.get("accent")
                txt = ch["text"] if isinstance(ch, dict) else str(ch)
                cfill = acc if hi else (DEFAULT_COLORS["dark_cell"] if dark else warm)
                tcol = ink if (hi or not dark) else paper
                out = acc if (dark and not hi) else ink
                d.rounded_rectangle((cx, cy1, cx + cw, cy2), radius=8, fill=cfill, outline=out, width=3)
                d.text((cx + cw // 2, (cy1 + cy2) // 2), txt, font=fit_text(d, txt, cw - 12, 24, "monob"), fill=tcol, anchor="mm")
        else:
            lines = panel.get("lines", [])
            ly = y1 + 84
            for ln in lines[:4]:
                d.text((x1 + 32, ly), str(ln), font=fit_text(d, str(ln), (x2 - x1) - 64, 24, "mono"), fill=fg)
                ly += 36

        note = str(panel.get("note", ""))
        if note:
            d.text((x1 + 32, y2 - 48), note, font=fit_text(d, note, (x2 - x1) - 64, 22, "monob"), fill=paper if dark else muted)


def _render_flow_diagram(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, warm, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], DEFAULT_COLORS["warm"], pal["muted"]
    draw_box(d, (16, 16, w - 26, h - 24), fill=paper, outline=ink)
    header = str(p.get("header", "PIPELINE"))
    d.rounded_rectangle((20, 20, w - 30, 86), radius=10, fill=ink)
    d.text((48, 53), header, font=fit_text(d, header, w - 100, 25, "monob"), fill=acc, anchor="lm")

    steps = p.get("steps", [])
    orientation = p.get("orientation", "vertical")
    n = max(1, len(steps))
    if orientation == "horizontal":
        margin_x = 46
        arrow_w = 46
        bw = (w - 2 * margin_x - 16 - (n - 1) * arrow_w) // n
        by1, by2 = 140, h - 105
        for i, st in enumerate(steps):
            bx1 = margin_x + i * (bw + arrow_w)
            bx2 = bx1 + bw
            cfill = resolve_color(st.get("fill"), pal, "warm")
            tcol = paper if cfill == ink else ink
            draw_box(d, (bx1, by1, bx2, by2), fill=cfill, outline=ink, shadow=False)
            title = str(st.get("title", ""))
            sub = str(st.get("sub", ""))
            d.text(((bx1 + bx2) // 2, by1 + 56), title, font=fit_text(d, title, bw - 22, 30, "monob"), fill=tcol, anchor="mm")
            if sub:
                d.text(((bx1 + bx2) // 2, by1 + 114), sub, font=fit_text(d, sub, bw - 22, 21, "mono"), fill=acc if cfill == ink else muted, anchor="mm")
            if i < n - 1:
                ay = (by1 + by2) // 2
                d.line((bx2 + 6, ay, bx2 + arrow_w - 10, ay), fill=ink, width=6)
                d.polygon([(bx2 + arrow_w - 4, ay), (bx2 + arrow_w - 18, ay - 11), (bx2 + arrow_w - 18, ay + 11)], fill=ink)
    else:
        top_y = 114
        gap = 34
        bh = (h - top_y - 78 - (n - 1) * gap) // n
        for i, st in enumerate(steps):
            by1 = top_y + i * (bh + gap)
            by2 = by1 + bh
            cfill = resolve_color(st.get("fill"), pal, "warm")
            tcol = paper if cfill == ink else ink
            draw_box(d, (54, by1, w - 64, by2), fill=cfill, outline=ink, shadow=False)
            badge = str(st.get("badge", f"0{i + 1}"))
            d.rounded_rectangle((74, by1 + 16, 174, by2 - 16), radius=8, fill=acc if cfill == ink else ink)
            d.text((124, (by1 + by2) // 2), badge, font=fit_text(d, badge, 86, 26, "monob"), fill=ink if cfill == ink else acc, anchor="mm")
            title = str(st.get("title", ""))
            sub = str(st.get("sub", ""))
            d.text((200, by1 + (22 if sub else (bh // 2 - 14))), title, font=fit_text(d, title, w - 285, 29, "sans"), fill=tcol)
            if sub:
                d.text((200, by1 + 58), sub, font=fit_text(d, sub, w - 285, 21, "mono"), fill=acc if cfill == ink else muted)
            if i < n - 1:
                ax = w // 2
                d.line((ax, by2 + 2, ax, by2 + gap - 10), fill=ink, width=5)
                d.polygon([(ax, by2 + gap - 2), (ax - 11, by2 + gap - 16), (ax + 11, by2 + gap - 16)], fill=ink)
    footer = str(p.get("footer", ""))
    if footer:
        d.text((w // 2 - 4, h - 52), footer, font=fit_text(d, footer, w - 100, 22, "monob"), fill=muted, anchor="mm")


def _render_grid_matrix(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, warm, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], DEFAULT_COLORS["warm"], pal["muted"]
    draw_box(d, (16, 16, w - 26, h - 24), fill=paper, outline=ink)
    header = str(p.get("header", "MATRIX"))
    d.rounded_rectangle((20, 20, w - 30, 86), radius=10, fill=ink)
    d.text((48, 53), header, font=fit_text(d, header, w - 100, 25, "monob"), fill=acc, anchor="lm")

    rows = int(p.get("rows", 9))
    cols = int(p.get("cols", 9))
    pattern = p.get("pattern", [])  # list of strings of length cols: '#' ink, 'A' accent, '.' paper, 'G' gray
    legend = p.get("legend", [])

    grid_box_w = 430 if legend else (w - 120)
    grid_box_h = h - 185
    cell = max(8, min(grid_box_w // cols, grid_box_h // rows))
    gx0 = 56 if legend else (w - cell * cols) // 2
    gy0 = 116 + (grid_box_h - cell * rows) // 2

    for r in range(rows):
        row_str = pattern[r] if r < len(pattern) else "." * cols
        for c in range(cols):
            ch = row_str[c] if c < len(row_str) else "."
            cfill = {"#": ink, "A": acc, "G": DEFAULT_COLORS["gray"], "W": warm}.get(ch, paper)
            x1, y1 = gx0 + c * cell, gy0 + r * cell
            d.rectangle((x1, y1, x1 + cell - 2, y1 + cell - 2), fill=cfill, outline="#c7c2b0", width=1)

    if legend:
        lx = gx0 + cell * cols + 36
        ly = 132
        for item in legend[:5]:
            swatch = resolve_color(item.get("color"), pal, "accent")
            d.rounded_rectangle((lx, ly, lx + 30, ly + 30), radius=5, fill=swatch, outline=ink, width=3)
            d.text((lx + 44, ly + 1), str(item.get("title", "")), font=fit_text(d, str(item.get("title", "")), w - lx - 84, 24, "monob"), fill=ink)
            if item.get("sub"):
                d.text((lx + 44, ly + 30), str(item.get("sub", "")), font=fit_text(d, str(item.get("sub", "")), w - lx - 84, 19, "mono"), fill=muted)
            ly += 82

    footer = str(p.get("footer", ""))
    if footer:
        d.text((w // 2 - 4, h - 52), footer, font=fit_text(d, footer, w - 100, 22, "monob"), fill=muted, anchor="mm")


def _render_concentric_diagram(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], pal["muted"]
    draw_box(d, (16, 16, w - 26, h - 24), fill=paper, outline=ink)
    header = str(p.get("header", "LAYERS"))
    d.rounded_rectangle((20, 20, w - 30, 86), radius=10, fill=ink)
    d.text((48, 53), header, font=fit_text(d, header, w - 100, 25, "monob"), fill=acc, anchor="lm")

    cx, cy = 270, (h + 70) // 2
    rings = p.get("rings", [])
    for ring in rings:
        r = int(ring["r"])
        col = resolve_color(ring.get("color"), pal, "warm")
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col, outline=ink, width=4)
    center_text = str(p.get("center_text", ""))
    if center_text:
        d.text((cx, cy), center_text, font=get_font(22, "monob"), fill=ink, anchor="mm")

    callouts = p.get("callouts", [])
    start_y = 148
    step_y = max(72, (h - 210) // max(1, len(callouts)))
    for i, co in enumerate(callouts[:4]):
        yy = start_y + i * step_y
        d.line((cx + 120, yy, 505, yy), fill=ink, width=3)
        d.ellipse((499, yy - 6, 511, yy + 6), fill=acc, outline=ink, width=2)
        d.text((526, yy - 16), str(co.get("title", "")), font=fit_text(d, str(co.get("title", "")), w - 565, 25, "monob"), fill=ink)
        if co.get("sub"):
            d.text((526, yy + 14), str(co.get("sub", "")), font=fit_text(d, str(co.get("sub", "")), w - 565, 20, "mono"), fill=muted)


def _render_timeline_strip(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, warm, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], DEFAULT_COLORS["warm"], pal["muted"]
    draw_box(d, (16, 16, w - 26, h - 24), fill=paper, outline=ink)
    header = str(p.get("header", "TIMELINE"))
    d.rounded_rectangle((20, 20, w - 30, 86), radius=10, fill=ink)
    d.text((48, 53), header, font=fit_text(d, header, w - 100, 25, "monob"), fill=acc, anchor="lm")

    items = p.get("items", [])
    n = max(1, len(items))
    line_y = h // 2 + 12
    d.line((76, line_y, w - 86, line_y), fill=ink, width=6)
    xs = [76 + int((w - 162) * i / max(1, n - 1)) for i in range(n)] if n > 1 else [w // 2]
    for i, (it, xx) in enumerate(zip(items, xs)):
        active = bool(it.get("accent", False))
        r = 22 if active else 16
        d.ellipse((xx - r, line_y - r, xx + r, line_y + r), fill=acc if active else paper, outline=ink, width=5)
        yr = str(it.get("year", ""))
        lbl = str(it.get("label", ""))
        above = (i % 2 == 0)
        box_y1 = line_y - 118 if above else line_y + 38
        box_y2 = box_y1 + 82
        bx1 = max(40, min(w - 260, xx - 105))
        bx2 = bx1 + 210
        d.rounded_rectangle((bx1, box_y1, bx2, box_y2), radius=10, fill=acc if active else warm, outline=ink, width=4)
        d.text(((bx1 + bx2) // 2, box_y1 + 26), yr, font=fit_text(d, yr, 190, 26, "monob"), fill=ink, anchor="mm")
        d.text(((bx1 + bx2) // 2, box_y1 + 58), lbl, font=fit_text(d, lbl, 190, 20, "mono"), fill=ink if active else muted, anchor="mm")
    footer = str(p.get("footer", ""))
    if footer:
        d.text((w // 2 - 4, h - 52), footer, font=fit_text(d, footer, w - 100, 22, "monob"), fill=muted, anchor="mm")


def _render_bar_chart(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, warm, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], DEFAULT_COLORS["warm"], pal["muted"]
    draw_box(d, (16, 16, w - 26, h - 24), fill=paper, outline=ink)
    header = str(p.get("header", "COMPARISON"))
    d.rounded_rectangle((20, 20, w - 30, 86), radius=10, fill=ink)
    d.text((48, 53), header, font=fit_text(d, header, w - 100, 25, "monob"), fill=acc, anchor="lm")

    bars = p.get("bars", [])
    n = max(1, len(bars))
    top_y = 122
    slot_h = (h - top_y - 84) // n
    max_bar_w = w - 160
    for i, bar in enumerate(bars):
        yy = top_y + i * slot_h
        lbl = str(bar.get("label", ""))
        val = str(bar.get("value", ""))
        pct = max(0.06, min(1.0, float(bar.get("ratio", 0.5))))
        col = resolve_color(bar.get("color"), pal, "accent" if bar.get("accent") else "ink")
        d.text((54, yy), lbl, font=fit_text(d, lbl, w - 260, 24, "monob"), fill=ink)
        d.text((w - 64, yy), val, font=get_font(24, "monob"), fill=muted, anchor="rt")
        by1, by2 = yy + 36, yy + min(slot_h - 18, 78)
        d.rounded_rectangle((54, by1, 54 + max_bar_w, by2), radius=8, fill=warm, outline=ink, width=3)
        bw = max(24, int(max_bar_w * pct))
        d.rounded_rectangle((54, by1, 54 + bw, by2), radius=8, fill=col, outline=ink, width=4)
    footer = str(p.get("footer", ""))
    if footer:
        d.text((w // 2 - 4, h - 52), footer, font=fit_text(d, footer, w - 100, 22, "monob"), fill=muted, anchor="mm")


def _render_torn_cutout(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink = pal["ink"]
    fill = resolve_color(p.get("fill"), pal, "accent")
    draw_torn_rect(
        d,
        (14, 16, w - 24, h - 24),
        fill=fill,
        outline=ink,
        jagged_left=bool(p.get("jagged_left", True)),
        jagged_right=bool(p.get("jagged_right", True)),
    )
    text = str(p.get("text", ""))
    sub = str(p.get("sub", ""))
    tcol = DEFAULT_COLORS["paper"] if fill == ink else ink
    d.text((w // 2 - 4, h // 2 - (14 if sub else 2)), text, font=fit_text(d, text, w - 70, int(p.get("size", 56)), p.get("face", "serif")), fill=tcol, anchor="mm")
    if sub:
        d.text((w // 2 - 4, h - 46), sub, font=fit_text(d, sub, w - 70, 22, "monob"), fill=pal["accent"] if fill == ink else pal["muted"], anchor="mm")


def _render_tech_device(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, gray, warm, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], DEFAULT_COLORS["gray"], DEFAULT_COLORS["warm"], pal["muted"]
    kind = p.get("device", "floppy")
    if kind == "floppy":
        # Classic 3.5-inch floppy disk paper cutout
        pts = [(24, 20), (w - 86, 20), (w - 30, 76), (w - 30, h - 30), (24, h - 30)]
        d.polygon([(x + 12, y + 14) for x, y in pts], fill=DEFAULT_COLORS["shadow"])
        d.polygon(pts, fill=ink, outline=ink, width=5)
        # Metal sliding shutter at top
        d.rounded_rectangle((112, 24, w - 135, 198), radius=8, fill=gray, outline=ink, width=4)
        d.rectangle((w - 210, 46, w - 164, 174), fill=ink)
        # Paper label at bottom
        d.rounded_rectangle((74, 244, w - 80, h - 48), radius=10, fill=paper, outline=ink, width=4)
        d.rectangle((74, 244, w - 80, 294), fill=acc, outline=ink, width=4)
        lbl = str(p.get("label", "3.5 INCH  //  1.44 MB"))
        d.text((w // 2 - 3, 269), lbl, font=fit_text(d, lbl, w - 190, 25, "monob"), fill=ink, anchor="mm")
        for i, txt in enumerate(p.get("lines", ["SAVE ICON", "BORN IN THE 1980s"])):
            d.text((w // 2 - 3, 340 + i * 44), str(txt), font=fit_text(d, str(txt), w - 190, 28, "monob"), fill=ink if i == 0 else muted, anchor="mm")
    elif kind == "shield":
        pts = [(w // 2, 18), (w - 22, 68), (w - 30, h - 98), (w // 2, h - 22), (30, h - 98), (22, 68)]
        d.polygon([(x + 10, y + 12) for x, y in pts], fill=DEFAULT_COLORS["shadow"])
        d.polygon(pts, fill=acc, outline=ink, width=6)
        d.text((w // 2, h // 2 - 26), str(p.get("label", "VPN")), font=fit_text(d, str(p.get("label", "VPN")), w - 84, 42, "monob"), fill=ink, anchor="mm")
        if p.get("sub"):
            d.text((w // 2, h // 2 + 16), str(p["sub"]), font=fit_text(d, str(p["sub"]), w - 92, 20, "monob"), fill=ink, anchor="mm")
    elif kind == "stamp":
        fill = resolve_color(p.get("fill"), pal, "accent")
        draw_box(d, (10, 10, w - 18, h - 18), fill=fill, outline=ink, radius=10)
        d.text((w // 2 - 4, h // 2 - 2), str(p.get("label", "SAVED")), font=fit_text(d, str(p.get("label", "SAVED")), w - 48, 36, "monob"), fill=paper if fill == ink else ink, anchor="mm")
    elif kind == "camera_lens":
        draw_box(d, (16, 16, w - 26, h - 24), fill=paper, outline=ink)
        d.rounded_rectangle((44, 44, w - 54, h - 50), radius=16, fill=ink)
        cx, cy = w // 2 - 5, h // 2 - 22
        for r, col in ((102, gray), (76, ink), (50, acc), (24, ink)):
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col, outline=ink, width=4)
        d.text((w // 2 - 5, h - 76), str(p.get("label", "RAW SENSOR CAPTURE")), font=get_font(22, "monob"), fill=paper, anchor="mm")
    else:
        # Generic tech card / server / device cutout
        draw_box(d, (16, 16, w - 26, h - 24), fill=warm, outline=ink)
        d.rounded_rectangle((36, 36, w - 46, 102), radius=10, fill=ink)
        d.text((w // 2 - 4, 69), str(p.get("label", kind.upper())), font=fit_text(d, str(p.get("label", kind.upper())), w - 100, 28, "monob"), fill=acc, anchor="mm")
        if p.get("sub"):
            d.text((w // 2 - 4, h // 2 + 24), str(p["sub"]), font=fit_text(d, str(p["sub"]), w - 90, 24, "mono"), fill=ink, anchor="mm")


def _render_map_panel(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], pal["muted"]
    draw_box(d, (16, 16, w - 26, h - 24), fill=DEFAULT_COLORS["dark_panel"], outline=ink)
    for gx in range(80, w - 40, 88):
        d.line((gx, 24, gx, h - 32), fill="#334549", width=2)
    for gy in range(70, h - 40, 80):
        d.line((24, gy, w - 34, gy), fill="#334549", width=2)
    header = str(p.get("header", "NETWORK ROUTE"))
    d.rounded_rectangle((34, 34, w - 44, 88), radius=8, fill=ink)
    d.text((w // 2 - 4, 61), header, font=fit_text(d, header, w - 110, 24, "monob"), fill=acc, anchor="mm")

    nodes = p.get("nodes", [])
    edges = p.get("edges", [])
    for e in edges:
        u, v = nodes[e["from"]], nodes[e["to"]]
        col = resolve_color(e.get("color"), pal, "accent")
        wd = int(e.get("width", 8))
        d.line((u["x"], u["y"], v["x"], v["y"]), fill=col, width=wd)
        if e.get("label"):
            mx, my = (u["x"] + v["x"]) // 2, (u["y"] + v["y"]) // 2 - 22
            d.text((mx, my), str(e["label"]), font=get_font(20, "monob"), fill=paper, anchor="mm")
    for nd in nodes:
        x, y = int(nd["x"]), int(nd["y"])
        col = resolve_color(nd.get("color"), pal, "paper")
        bw = int(nd.get("w", 180))
        bh = int(nd.get("h", 74))
        d.rounded_rectangle((x - bw // 2, y - bh // 2, x + bw // 2, y + bh // 2), radius=10, fill=col, outline=ink, width=4)
        tcol = paper if col == ink else ink
        d.text((x, y - (10 if nd.get("sub") else 0)), str(nd.get("label", "")), font=fit_text(d, str(nd.get("label", "")), bw - 18, 24, "monob"), fill=tcol, anchor="mm")
        if nd.get("sub"):
            d.text((x, y + 18), str(nd["sub"]), font=fit_text(d, str(nd["sub"]), bw - 18, 18, "mono"), fill=acc if col == ink else muted, anchor="mm")
    footer = str(p.get("footer", ""))
    if footer:
        d.rounded_rectangle((40, h - 84, w - 50, h - 38), radius=8, fill=ink)
        d.text((w // 2 - 4, h - 61), footer, font=fit_text(d, footer, w - 120, 21, "monob"), fill=paper, anchor="mm")


def _render_checklist_card(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, warm, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], DEFAULT_COLORS["warm"], pal["muted"]
    draw_box(d, (16, 16, w - 26, h - 24), fill=paper, outline=ink)
    header = str(p.get("header", "KEY TAKEAWAYS"))
    d.rounded_rectangle((20, 20, w - 30, 88), radius=10, fill=ink)
    d.text((w // 2 - 4, 54), header, font=fit_text(d, header, w - 100, 26, "monob"), fill=acc, anchor="mm")

    rows = p.get("rows", [])
    n = max(1, len(rows))
    top_y = 114
    gap = 20
    rh = (h - top_y - 82 - (n - 1) * gap) // n
    for i, row in enumerate(rows):
        ry1 = top_y + i * (rh + gap)
        ry2 = ry1 + rh
        cfill = resolve_color(row.get("fill"), pal, "accent" if row.get("accent") else "warm")
        draw_box(d, (44, ry1, w - 54, ry2), fill=cfill, outline=ink, shadow=False)
        tag = str(row.get("tag", f"0{i + 1}"))
        d.rounded_rectangle((62, ry1 + 16, 184, ry2 - 16), radius=8, fill=ink)
        d.text((123, (ry1 + ry2) // 2), tag, font=fit_text(d, tag, 108, 25, "monob"), fill=acc if i == 0 else paper, anchor="mm")
        title = str(row.get("title", ""))
        sub = str(row.get("sub", ""))
        d.text((206, ry1 + 18), title, font=fit_text(d, title, w - 280, 29, "sans"), fill=ink)
        if sub:
            d.text((206, ry1 + 56), sub, font=fit_text(d, sub, w - 280, 20, "mono"), fill=ink if cfill == acc else muted)
    footer = str(p.get("footer", "FOLLOW BEYOND DEFAULT FOR THE NEXT FIELD NOTE"))
    d.text((w // 2 - 4, h - 52), footer, font=fit_text(d, footer, w - 100, 22, "monob"), fill=muted, anchor="mm")


def _render_media_frame(im: Image.Image, d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str], ep_dir: Path) -> None:
    ink, acc, paper = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"]
    frameless = bool(p.get("frameless", False))
    cover = bool(p.get("cover", False))
    radius = int(p.get("radius", 18))
    caption = str(p.get("caption", ""))
    if not frameless:
        draw_box(d, (16, 16, w - 26, h - 24), fill=paper, outline=ink)
    rel = Path(str(p.get("path", "")))
    if rel.is_absolute() or ".." in rel.parts or ":" in str(rel):
        raise ValueError("media_frame path must be relative inside episode directory")
    src_path = (ep_dir / rel).resolve(strict=True)
    if not src_path.is_relative_to(ep_dir.resolve()):
        raise ValueError("media_frame escaped episode directory")
    with Image.open(src_path) as src:
        crop = src.convert("RGBA")
        if frameless:
            tw, th = w - 20, h - 20
            if cover:
                scale = max(tw / max(1, crop.width), th / max(1, crop.height))
                resized = crop.resize((max(1, int(crop.width * scale)), max(1, int(crop.height * scale))), Image.Resampling.LANCZOS)
                lx = (resized.width - tw) // 2
                ly = (resized.height - th) // 2
                crop = resized.crop((lx, ly, lx + tw, ly + th))
            else:
                crop.thumbnail((tw, th), Image.Resampling.LANCZOS)
            mask = Image.new("L", crop.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, crop.width - 1, crop.height - 1), radius=radius, fill=255)
            crop.putalpha(mask)
            px, py = (w - crop.width) // 2, (h - crop.height) // 2
            im.paste(crop, (px, py), crop)
            if p.get("border", True):
                d.rounded_rectangle((px, py, px + crop.width - 1, py + crop.height - 1), radius=radius, outline=ink, width=3)
        else:
            pad_bottom = 130 if caption else 72
            crop.thumbnail((w - 84, h - pad_bottom), Image.Resampling.LANCZOS)
            im.paste(crop, ((w - crop.width) // 2 - 4, 42), crop)
    if caption:
        d.rounded_rectangle((36, h - 76, w - 46, h - 36), radius=8, fill=ink)
        d.text((w // 2 - 4, h - 56), caption, font=fit_text(d, caption, w - 100, 21, "monob"), fill=acc, anchor="mm")


def _render_evidence_board(d: ImageDraw.ImageDraw, w: int, h: int, p: dict[str, Any], pal: dict[str, str]) -> None:
    ink, acc, paper, warm, muted = pal["ink"], pal["accent"], DEFAULT_COLORS["paper"], DEFAULT_COLORS["warm"], pal["muted"]
    draw_box(d, (16, 16, w - 26, h - 24), fill=DEFAULT_COLORS["dark_panel"], outline=ink)
    header = str(p.get("header", "EVIDENCE BOARD"))
    d.rounded_rectangle((20, 20, w - 30, 84), radius=10, fill=ink)
    d.text((48, 52), header, font=fit_text(d, header, w - 100, 25, "monob"), fill=acc, anchor="lm")
    cards = p.get("cards", [])[:4]
    positions = [(48, 114), (w // 2 + 12, 114), (48, 304), (w // 2 + 12, 304)]
    cw = w // 2 - 78
    ch = 160
    pins = []
    for idx, card in enumerate(cards):
        cx, cy = positions[idx]
        cfill = resolve_color(card.get("fill"), pal, "accent" if card.get("accent") else "paper")
        draw_box(d, (cx, cy, cx + cw, cy + ch), fill=cfill, outline=ink, radius=10, shadow=False)
        px, py = cx + cw // 2, cy + 16
        pins.append((px, py))
        d.ellipse((px - 10, py - 10, px + 10, py + 10), fill=ink, outline=acc, width=3)
        tag = str(card.get("tag", f"CLUE 0{idx + 1}"))
        d.text((cx + 20, cy + 38), tag, font=fit_text(d, tag, cw - 40, 21, "monob"), fill=muted if cfill != acc else ink)
        title = str(card.get("title", ""))
        d.text((cx + 20, cy + 72), title, font=fit_text(d, title, cw - 40, 27, "sans"), fill=ink)
        sub = str(card.get("sub", ""))
        if sub:
            d.text((cx + 20, cy + 114), sub, font=fit_text(d, sub, cw - 40, 20, "mono"), fill=ink if cfill == acc else muted)
    # Connect pinned cards with acid-green evidence strings
    for i in range(len(pins) - 1):
        d.line((pins[i], pins[i + 1]), fill=acc, width=4)
    footer = str(p.get("footer", ""))
    if footer:
        d.text((w // 2 - 4, h - 46), footer, font=fit_text(d, footer, w - 100, 21, "monob"), fill=paper, anchor="mm")


RENDERERS = {
    "dossier_card": _render_dossier_card,
    "split_compare": _render_split_compare,
    "flow_diagram": _render_flow_diagram,
    "grid_matrix": _render_grid_matrix,
    "concentric_diagram": _render_concentric_diagram,
    "timeline_strip": _render_timeline_strip,
    "bar_chart": _render_bar_chart,
    "torn_cutout": _render_torn_cutout,
    "tech_device": _render_tech_device,
    "map_panel": _render_map_panel,
    "checklist_card": _render_checklist_card,
    "evidence_board": _render_evidence_board,
}


def render_sprite(spec: SpriteSpec, palette: dict[str, str], out_path: Path, ep_dir: Path) -> None:
    w, h = spec.size
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if spec.kind == "media_frame":
        _render_media_frame(im, d, w, h, spec.params, palette, ep_dir)
    else:
        RENDERERS[spec.kind](d, w, h, spec.params, palette)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path)


def render_thumbnail(bp: EpisodeBlueprint, assets_dir: Path, out_path: Path) -> None:
    w, h = bp.resolution
    pal = bp.palette
    tb = bp.thumbnail
    im = apply_paper_grain(w, h, pal["paper"], seed=tb.seed)
    d = ImageDraw.Draw(im)
    d.rectangle((55, 55, 1025, 1865), outline="#b8b29a", width=2)
    d.text((88, 124), "  ".join(bp.brand_label.upper()) if bp.brand_label == "BEYOND DEFAULT" else bp.brand_label.upper(), fill=pal["ink"], font=get_font(26, "mono"))
    d.line((88, 184, 992, 184), fill=pal["ink"], width=2)
    d.text((88, 240), tb.kicker, fill=pal["muted"], font=get_font(30, "mono"))

    f_top = fit_text(d, tb.headline_top, 904, 118, "serif")
    f_bot = fit_text(d, tb.headline_bottom, 904, 118, "serif")
    d.text((88, 305), tb.headline_top, fill=pal["ink"], font=f_top)
    d.polygon([(88, 512), (88 + tb.highlight_width, 507), (88 + tb.highlight_width, 553), (88, 558)], fill=pal["accent"])
    d.text((88, 422), tb.headline_bottom, fill=pal["ink"], font=f_bot)

    for hs in tb.hero_sprites:
        sp_path = assets_dir / f"{hs['asset']}.png"
        with Image.open(sp_path) as sp_raw:
            sp = sp_raw.convert("RGBA")
            if "size" in hs:
                sp.thumbnail(tuple(hs["size"]), Image.Resampling.LANCZOS)
            im.paste(sp, tuple(hs["position"]), sp)

    d = ImageDraw.Draw(im)
    d.rounded_rectangle((88, 1390, 992, 1520), radius=14, fill=pal["ink"])
    d.text((540, 1455), tb.pill_text, fill=pal["accent"], font=fit_text(d, tb.pill_text, 860, 50, "sans"), anchor="mm")
    d.text((88, 1745), bp.footer, fill=pal["muted"], font=get_font(24, "mono"))
    im.convert("RGB").save(out_path)
