"""Manifest-only portrait compositor, using original NEXUS pilot primitives."""
import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
import unicodedata
import wave
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.doc_factory.narration_engine import synthesize_batch

PYTHON = ROOT / ".venv/Scripts/python.exe"
MODELS = ROOT / "data/phase4-models"
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Time = Annotated[float, Field(ge=0, le=60, allow_inf_nan=False)]
Point = tuple[int, int]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Asset(Record):
    kind: Literal["image", "footage"]
    path: str
    rights: str


class Element(Record):
    type: Literal["text", "highlight", "arrow", "sprite", "footage"]
    position: Point
    size: tuple[Annotated[int, Field(gt=0, le=2048)], Annotated[int, Field(gt=0, le=2048)]]
    animation: Literal[
        "static",
        "rise",
        "reveal",
        "float",
        "travel",
        "pop",
        "slide_left",
        "slide_right",
        "wipe_x",
        "wipe_y",
        "zoom_in",
        "pulse",
        "typewriter",
    ] = "static"
    destination: Point | None = None
    travel_seconds: Annotated[float, Field(gt=0, le=60)] = 1
    delay: Time = 0
    asset: str | None = None
    text: str = Field(default="", max_length=120)
    color: Literal["ink", "muted", "accent", "paper"] = "ink"
    face: Literal["serif", "sans", "mono"] = "sans"
    halftone: bool = False
    depth: Annotated[float, Field(ge=0.0, le=2.0)] = 1.0
    ease_seconds: Annotated[float, Field(gt=0.05, le=10.0)] = 0.45
    easing: Literal["smooth", "ease_out", "back_out", "expo_out"] = "smooth"
    opacity: Annotated[float, Field(ge=0.0, le=1.0)] = 1.0
    shadow: bool = False
    rotation: Annotated[float, Field(ge=-25.0, le=25.0)] = 0.0
    fade_in: bool = False

    @model_validator(mode="after")
    def travel_destination(self):
        if (self.animation == "travel") != (self.destination is not None):
            raise ValueError("Travel requires exactly one destination")
        return self


class Scene(Record):
    start: Time
    duration: Annotated[float, Field(gt=0, le=60)]
    elements: list[Element] = Field(min_length=1, max_length=24)
    camera: Annotated[float, Field(ge=0, le=0.18)] = 0
    transition: Literal["cut", "wipe", "dissolve", "push_left", "push_up", "curtain", "zoom_through"] = "cut"
    theme: Literal["paper", "dark_editorial", "warm_slate", "spotlight"] = "paper"
    chrome: Literal["full", "minimal", "none"] = "full"
    chapter: str | None = Field(default=None, max_length=48)
    camera_pan: tuple[int, int] = (0, 0)
    camera_focus: tuple[float, float] = (0.5, 0.5)
    camera_ease: Literal["smooth", "ease_out", "ease_in_out", "breathe"] = "smooth"
    vignette: Annotated[float, Field(ge=0.0, le=0.7)] = 0.0


class Narration(Record):
    start: Time
    text: str = Field(min_length=1, max_length=260)


class NarrationSettings(Record):
    engine: Literal["piper", "kokoro", "chatterbox_turbo"] = "piper"
    voice: str | None = Field(default=None, max_length=64)
    speed: Annotated[float, Field(ge=0.75, le=1.35)] = 1.0
    lang_code: Literal["a", "p"] = "a"
    asr_language: Literal["en", "pt"] = "en"
    caption_style: Literal["pill", "kinetic"] = "pill"


class Cue(Record):
    at: Time
    effect: Literal["tick", "swipe", "stamp", "whoosh", "thump", "shutter", "chime", "riser"]


class Manifest(Record):
    project_id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,64}$")]
    duration: Annotated[int, Field(gt=0, le=60)]
    fps: Literal[24, 30]
    resolution: tuple[Literal[1080], Literal[1920]]
    palette: dict[Literal["paper", "ink", "muted", "accent"], Color]
    scenes: list[Scene] = Field(min_length=1, max_length=12)
    assets: dict[str, Asset] = Field(max_length=12)
    narration: list[Narration] = Field(max_length=15)
    narration_config: NarrationSettings = Field(default_factory=NarrationSettings)
    audio: list[Cue] = Field(max_length=50)
    evidence_ids: list[str] = Field(min_length=1)
    footer: str = Field(default="FIELD NOTES  /  IMAGE WORKFLOW", max_length=60)
    brand_label: str = Field(default="BEYOND DEFAULT", max_length=40)
    progress_bar: bool = False
    grain_animated: bool = False

    @model_validator(mode="after")
    def consistency(self):
        if set(self.palette) != {"paper", "ink", "muted", "accent"}:
            raise ValueError("All palette colors are required")
        end = 0
        for scene in self.scenes:
            if not math.isclose(scene.start, end, abs_tol=1e-6):
                raise ValueError("Scenes must be contiguous")
            end += scene.duration
            for element in scene.elements:
                expected = {"sprite": "image", "footage": "footage"}.get(element.type)
                if expected and (element.asset not in self.assets or self.assets[element.asset].kind != expected):
                    raise ValueError("Element requires a matching local asset")
                if not expected and element.asset is not None:
                    raise ValueError("Unexpected asset")
        if not math.isclose(end, self.duration, abs_tol=1e-6):
            raise ValueError("Scene durations differ from project duration")
        starts = [line.start for line in self.narration]
        if starts != sorted(set(starts)) or any(t >= end for t in starts + [c.at for c in self.audio]):
            raise ValueError("Invalid narration or sound timing")
        return self


def local_asset(directory, asset):
    relative = Path(asset.path)
    if relative.is_absolute() or relative.drive or ".." in relative.parts or ":" in asset.path:
        raise ValueError("Assets must use relative paths inside the manifest directory")
    path = (directory / relative).resolve(strict=True)
    allowed = {"image": {".png", ".jpg", ".jpeg", ".webp"}, "footage": {".mp4", ".mov"}}
    if not path.is_relative_to(directory) or not path.is_file() or path.suffix.lower() not in allowed[asset.kind]:
        raise ValueError("Asset escaped the project or has an unsupported format")
    if path.stat().st_size > 100 * 1024 * 1024:
        raise ValueError("Asset too large")
    return path


def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


def apply_easing(x: float, kind: str) -> float:
    x = min(max(x, 0.0), 1.0)
    if kind == "ease_out":
        return 1.0 - (1.0 - x) ** 3
    if kind == "expo_out":
        return 1.0 if x >= 1.0 else 1.0 - (2.0 ** (-10.0 * x))
    if kind == "back_out":
        c1 = 1.35
        c3 = c1 + 1.0
        return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)
    return smooth(x)


def camera_progress(u: float, kind: str) -> float:
    u = min(max(u, 0.0), 1.0)
    if kind == "ease_out":
        return 1.0 - (1.0 - u) ** 2.4
    if kind == "ease_in_out":
        return 0.5 - 0.5 * math.cos(math.pi * u)
    if kind == "breathe":
        return 0.55 * u + 0.25 * math.sin(math.pi * u)
    return smooth(u)


def _hex_rgb(code: str) -> tuple[int, int, int]:
    return tuple(bytes.fromhex(code[1:]))  # type: ignore[return-value]


def _make_backdrop(w: int, h: int, theme: str, palette: dict[str, str], seed: int = 21) -> Image.Image:
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.44) / (h * 0.56)
    rad = np.sqrt(nx * nx + ny * ny)
    if theme == "dark_editorial":
        base = np.array([21.0, 27.0, 29.0], dtype=np.float32)
        glow = np.clip(1.0 - rad * 0.85, 0.0, 1.0)[..., None] * np.array([18.0, 24.0, 22.0], dtype=np.float32)
        noise = rng.normal(0.0, 3.2, (h, w, 1)).astype(np.float32)
        arr = np.clip(base + glow + noise, 0, 255).astype("uint8")
        img = Image.fromarray(arr)
        d = ImageDraw.Draw(img)
        for gx in range(72, w, 90):
            d.line((gx, 0, gx, h), fill=(32, 40, 42), width=1)
        for gy in range(72, h, 90):
            d.line((0, gy, w, gy), fill=(32, 40, 42), width=1)
        return img
    if theme == "warm_slate":
        base = np.array([34.0, 46.0, 49.0], dtype=np.float32)
        glow = np.clip(1.0 - rad * 0.78, 0.0, 1.0)[..., None] * np.array([22.0, 26.0, 24.0], dtype=np.float32)
        noise = rng.normal(0.0, 3.0, (h, w, 1)).astype(np.float32)
        arr = np.clip(base + glow + noise, 0, 255).astype("uint8")
        return Image.fromarray(arr)
    if theme == "spotlight":
        paper = np.array(_hex_rgb(palette["paper"]), dtype=np.float32)
        falloff = np.clip((rad - 0.35) * 0.42, 0.0, 0.34)[..., None]
        noise = rng.normal(0.0, 3.0, (h, w, 1)).astype(np.float32)
        arr = np.clip(paper * (1.0 - falloff) + noise, 0, 255).astype("uint8")
        return Image.fromarray(arr)
    paper = np.array(_hex_rgb(palette["paper"]), dtype=np.float32)
    noise = rng.normal(0.0, 2.7, (h, w, 1)).astype(np.float32)
    return Image.fromarray(np.clip(paper + noise, 0, 255).astype("uint8"))


def _add_soft_shadow(rgba: Image.Image, offset: tuple[int, int] = (0, 16), blur: int = 18, alpha_scale: float = 0.34) -> Image.Image:
    pad = blur * 2 + max(abs(offset[0]), abs(offset[1]))
    canvas = Image.new("RGBA", (rgba.width + pad * 2, rgba.height + pad * 2), (0, 0, 0, 0))
    a = rgba.getchannel("A")
    shadow_a = a.point(lambda v: int(v * alpha_scale))
    shadow = Image.new("RGBA", rgba.size, (10, 14, 15, 255))
    shadow.putalpha(shadow_a)
    canvas.paste(shadow, (pad + offset[0], pad + offset[1]), shadow)
    canvas = canvas.filter(ImageFilter.GaussianBlur(blur))
    canvas.paste(rgba, (pad, pad), rgba)
    return canvas


def _build_vignette_mask(w: int, h: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.5) / (h * 0.5)
    r2 = np.clip(nx * nx + ny * ny, 0.0, 2.0)
    return np.clip((r2 - 0.38) / 1.15, 0.0, 1.0)[..., None]


@lru_cache(maxsize=32)
def font(face, size):
    name = {"serif": "georgiab.ttf", "sans": "arialbd.ttf", "mono": "consola.ttf"}[face]
    return ImageFont.truetype(str(Path("C:/Windows/Fonts") / name), size)


class Compositor:
    def __init__(self, project, directory, temporary):
        self.m = project
        self.w, self.h = project.resolution
        self.p = project.palette
        self.paper = _make_backdrop(self.w, self.h, "paper", self.p, seed=21)
        self.backdrops = {"paper": self.paper}
        for sc in project.scenes:
            if sc.theme not in self.backdrops:
                self.backdrops[sc.theme] = _make_backdrop(self.w, self.h, sc.theme, self.p, seed=21 + len(self.backdrops) * 7)
        self.vignette_mask = _build_vignette_mask(self.w, self.h)
        self.grain_frames = []
        if project.grain_animated:
            rng = np.random.default_rng(77)
            for _ in range(6):
                g = rng.normal(0.0, 4.0, (self.h // 2, self.w // 2, 1)).astype(np.float32)
                self.grain_frames.append(g)
        self.sprite = {}
        self.sprite_pad = {}
        self.footage = {}
        for scene in project.scenes:
            for element in scene.elements:
                if not element.asset:
                    continue
                asset = project.assets[element.asset]
                path = local_asset(directory, asset)
                key = (element.asset, element.size, element.halftone, element.shadow, round(element.rotation, 1))
                if asset.kind == "image" and key not in self.sprite:
                    with Image.open(path) as image:
                        if image.width * image.height > 16_000_000:
                            raise ValueError("Sprite exceeds pixel budget")
                        cut = self.cutout(image, element.size, element.halftone)
                        pad = 0
                        if abs(element.rotation) > 0.05:
                            ow, oh = cut.size
                            cut = cut.rotate(element.rotation, resample=Image.Resampling.BICUBIC, expand=True)
                            pad_x = (cut.width - ow) // 2
                            pad_y = (cut.height - oh) // 2
                        else:
                            pad_x = pad_y = 0
                        if element.shadow:
                            before_w, before_h = cut.size
                            cut = _add_soft_shadow(cut)
                            pad_x += (cut.width - before_w) // 2
                            pad_y += (cut.height - before_h) // 2
                        self.sprite[key] = cut
                        self.sprite_pad[key] = (pad_x, pad_y)
                elif asset.kind == "footage" and key not in self.footage:
                    target = temporary / f"footage-{len(self.footage)}"
                    target.mkdir()
                    w, h = element.size
                    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file",
                                    "-enable_drefs", "0", "-f", "mov", "-i", str(path), "-map", "0:v:0", "-an",
                                    "-vf", f"fps={project.fps},scale={w}:{h}:force_original_aspect_ratio=decrease",
                                    "-t", str(project.duration), str(target / "%05d.png")], check=True, timeout=120)
                    frames = sorted(target.glob("*.png"))
                    if not frames:
                        raise ValueError("Footage contains no decoded frames")
                    self.footage[key] = frames

    def cutout(self, image, size, halftone):
        out = image.convert("RGBA")
        out.thumbnail(size, Image.Resampling.LANCZOS)
        alpha = out.getchannel("A")
        if halftone:
            gray = out.convert("L")
            out = Image.merge("RGBA", (gray, gray, gray, alpha))
            dots = Image.new("L", out.size)
            d = ImageDraw.Draw(dots)
            for y in range(4, out.height, 8):
                for x in range(4, out.width, 8):
                    radius = (255 - gray.getpixel((x, y))) / 110
                    d.ellipse((x-radius,y-radius,x+radius,y+radius),fill=108)
            out.paste(self.p["ink"], mask=Image.fromarray(
                (np.asarray(dots, dtype=np.uint16)*np.asarray(alpha, dtype=np.uint16)//255).astype("uint8")))
            out.putalpha(alpha)
        return out

    def _draw_chrome(self, d, scene):
        is_dark = scene.theme in ("dark_editorial", "warm_slate")
        fg = self.p["paper"] if is_dark else self.p["ink"]
        sub = "#a6b3ad" if is_dark else self.p["muted"]
        if scene.chrome == "full":
            border = "#39484b" if is_dark else "#b8b29a"
            d.rectangle((55, 55, 1025, 1865), outline=border, width=2)
            d.text((88, 124), "B E Y O N D   D E F A U L T", fill=fg, font=font("mono", 26))
            d.line((88, 184, 992, 184), fill=fg, width=2)
            d.text((88, 1745), self.m.footer, fill=sub, font=font("mono", 24))
        elif scene.chrome == "minimal":
            d.text((78, 106), self.m.brand_label, fill=sub, font=font("mono", 22))
            if scene.chapter:
                chip_f = font("mono", 21)
                tw = int(chip_f.getlength(scene.chapter))
                d.rounded_rectangle((1002 - tw - 34, 98, 1002, 136), radius=8, fill=self.p["accent"] if is_dark else self.p["ink"])
                d.text((1002 - tw - 17, 117), scene.chapter, fill=self.p["ink"] if is_dark else self.p["accent"], font=chip_f, anchor="lm")
            d.line((78, 152, 1002, 152), fill="#334346" if is_dark else "#cfc8b6", width=1)
            d.text((78, 1785), self.m.footer, fill=sub, font=font("mono", 20))

    def _has_parallax(self, scene) -> bool:
        return (
            scene.camera_pan != (0, 0)
            or scene.camera_focus != (0.5, 0.5)
            or any(abs(el.depth - 1.0) > 1e-3 for el in scene.elements)
        )

    def _apply_alpha(self, img: Image.Image, alpha_mult: float) -> Image.Image:
        if alpha_mult >= 0.999:
            return img
        out = img.copy()
        a = out.getchannel("A").point(lambda v: int(v * alpha_mult))
        out.putalpha(a)
        return out

    def scene(self, scene, seconds):
        frame = self.backdrops[scene.theme].copy()
        local = max(0.0, seconds - scene.start)
        cam_p = camera_progress(local / max(0.001, scene.duration), scene.camera_ease)
        use_parallax = self._has_parallax(scene)
        fx, fy = self.w * scene.camera_focus[0], self.h * scene.camera_focus[1]

        d = ImageDraw.Draw(frame)
        self._draw_chrome(d, scene)

        for el in scene.elements:
            if local < el.delay:
                continue
            t = local - el.delay
            raw_u = min(max(t / max(0.05, el.ease_seconds), 0.0), 1.0)
            ease = apply_easing(raw_u, el.easing)
            alpha = el.opacity * (smooth(raw_u * 1.4) if (el.fade_in or el.animation in ("pop", "slide_left", "slide_right")) else 1.0)
            if alpha <= 0.01:
                continue

            x, y = float(el.position[0]), float(el.position[1])
            w, h = el.size
            scale_el = 1.0

            if el.animation == "rise":
                y += 46.0 * (1.0 - ease)
            elif el.animation == "slide_left":
                x += 96.0 * (1.0 - ease)
            elif el.animation == "slide_right":
                x -= 96.0 * (1.0 - ease)
            elif el.animation == "float":
                y += 12.0 * math.sin(t * 1.8)
            elif el.animation == "pop":
                scale_el = max(0.25, 0.72 + 0.28 * apply_easing(raw_u, "back_out"))
            elif el.animation == "zoom_in":
                scale_el = 1.0 + 0.07 * smooth(t / max(0.2, scene.duration - el.delay))
            elif el.animation == "pulse":
                scale_el = 1.0 + 0.035 * math.sin(t * 3.8)
            if el.destination:
                progress = apply_easing(min(max(t / el.travel_seconds, 0.0), 1.0), el.easing)
                x += (el.destination[0] - el.position[0]) * progress
                y += (el.destination[1] - el.position[1]) * progress

            # Parallax camera transform per depth layer
            cam_scale = 1.0
            if use_parallax and el.depth > 0.0:
                cam_scale = 1.0 + scene.camera * el.depth * cam_p
                pan_x = scene.camera_pan[0] * el.depth * cam_p
                pan_y = scene.camera_pan[1] * el.depth * cam_p
                cx, cy = x + w * 0.5, y + h * 0.5
                cx = fx + (cx - fx) * cam_scale + pan_x
                cy = fy + (cy - fy) * cam_scale + pan_y
                x, y = cx - (w * cam_scale) * 0.5, cy - (h * cam_scale) * 0.5

            ix, iy = round(x), round(y)
            color = self.p[el.color]

            if el.type == "text":
                txt = el.text
                if el.animation == "typewriter":
                    n_chars = max(1, int(round(len(txt) * raw_u)))
                    txt = txt[:n_chars]
                size = max(12, round(h * cam_scale * scale_el))
                max_w = round(w * cam_scale)
                while size > 12 and font(el.face, size).getlength(el.text) > max_w:
                    size -= 1
                if alpha >= 0.98 and el.animation not in ("wipe_x", "wipe_y"):
                    d.text((ix, iy), txt, font=font(el.face, size), fill=color, anchor="lt")
                else:
                    layer = Image.new("RGBA", (max_w + 40, size + 40), (0, 0, 0, 0))
                    ld = ImageDraw.Draw(layer)
                    ld.text((0, 0), txt, font=font(el.face, size), fill=_hex_rgb(color) + (int(255 * alpha),), anchor="lt")
                    if el.animation == "wipe_x":
                        cw = max(1, int(layer.width * ease))
                        layer = layer.crop((0, 0, cw, layer.height))
                    elif el.animation == "wipe_y":
                        ch = max(1, int(layer.height * ease))
                        layer = layer.crop((0, 0, layer.width, ch))
                    frame.paste(layer, (ix, iy), layer)
            elif el.type == "highlight":
                ew = round(w * cam_scale * (ease if el.animation in ("reveal", "wipe_x") else 1.0))
                eh = round(h * cam_scale)
                if ew > 2:
                    d.polygon([(ix, iy + 5), (ix + ew, iy), (ix + ew, iy + eh), (ix, iy + eh + 5)], fill=color)
            elif el.type == "arrow":
                length = round(w * cam_scale * (ease if el.animation in ("reveal", "wipe_x") else 1.0))
                if length > 18:
                    d.line((ix, iy, ix + length, iy), fill=color, width=max(2, round(h * cam_scale)))
                    d.polygon([(ix + length, iy), (ix + length - 23, iy - 15), (ix + length - 23, iy + 15)], fill=color)
            else:
                key = (el.asset, el.size, el.halftone, el.shadow, round(el.rotation, 1))
                if el.type == "sprite":
                    picture = self.sprite[key]
                    pad_x, pad_y = self.sprite_pad[key]
                else:
                    frames = self.footage[key]
                    with Image.open(frames[min(int(t * self.m.fps), len(frames) - 1)]) as shot:
                        picture = shot.convert("RGBA")
                    pad_x, pad_y = 0, 0
                total_scale = cam_scale * scale_el
                if abs(total_scale - 1.0) > 0.004:
                    nw = max(2, round(picture.width * total_scale))
                    nh = max(2, round(picture.height * total_scale))
                    pic_scaled = picture.resize((nw, nh), Image.Resampling.BILINEAR)
                    dx_s = (nw - picture.width) // 2
                    dy_s = (nh - picture.height) // 2
                    picture = pic_scaled
                    px, py = ix - round(pad_x * total_scale) - dx_s, iy - round(pad_y * total_scale) - dy_s
                else:
                    px, py = ix - pad_x, iy - pad_y
                if el.animation == "wipe_x":
                    cw = max(1, round(picture.width * ease))
                    picture = picture.crop((0, 0, cw, picture.height))
                elif el.animation == "wipe_y":
                    ch = max(1, round(picture.height * ease))
                    picture = picture.crop((0, 0, picture.width, ch))
                picture = self._apply_alpha(picture, alpha)
                frame.paste(picture, (px, py), picture)

        # Legacy full-frame zoom when not using per-layer parallax
        if not use_parallax:
            zoom = 1.0 + scene.camera * cam_p
            if zoom != 1.0:
                dx, dy = (self.w - self.w / zoom) / 2, (self.h - self.h / zoom) / 2
                frame = frame.transform(frame.size, Image.Transform.EXTENT,
                                        (dx, dy, self.w - dx, self.h - dy), Image.Resampling.BILINEAR)

        # Atmospheric radial vignette
        if scene.vignette > 0.005:
            arr = np.asarray(frame, dtype=np.float32)
            arr *= (1.0 - scene.vignette * self.vignette_mask)
            frame = Image.fromarray(np.clip(arr, 0, 255).astype("uint8"))

        # Optional 12fps subtle tactile grain modulation
        if self.grain_frames:
            g = self.grain_frames[int(seconds * 12) % len(self.grain_frames)]
            g_full = np.repeat(np.repeat(g, 2, axis=0), 2, axis=1)
            arr = np.asarray(frame, dtype=np.float32) + g_full
            frame = Image.fromarray(np.clip(arr, 0, 255).astype("uint8"))

        return frame

    def _draw_captions(self, frame, time, captions):
        active = next((c for c in captions if c["start"] <= time < c["end"]), None)
        if not active:
            return
        style = self.m.narration_config.caption_style
        if style == "kinetic" and active.get("words"):
            words = active["words"]
            f_norm = font("sans", 44)
            f_hi = font("sans", 46)
            space_w = int(f_norm.getlength(" ")) + 4
            widths = [int(f_hi.getlength(w["text"])) for w in words]
            total_w = sum(widths) + space_w * max(0, len(words) - 1)
            # Shrink slightly if needed to keep generous side margins
            scale_size = 44
            while total_w > 860 and scale_size > 28:
                scale_size -= 2
                f_norm = font("sans", scale_size)
                f_hi = font("sans", scale_size + 2)
                space_w = int(f_norm.getlength(" ")) + 3
                widths = [int(f_hi.getlength(w["text"])) for w in words]
                total_w = sum(widths) + space_w * max(0, len(words) - 1)
            # Subtle translucent dark backdrop pill for mobile legibility over any scene
            overlay = Image.new("RGBA", frame.size, (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)
            pad_x, pad_y = 32, 22
            cx, cy = 540, 1595
            bx1 = max(56, cx - total_w // 2 - pad_x)
            bx2 = min(1024, cx + total_w // 2 + pad_x)
            od.rounded_rectangle((bx1, cy - 42 - pad_y // 2, bx2, cy + 42 + pad_y // 2), radius=18, fill=(17, 23, 24, 222))
            cur_x = cx - total_w // 2
            for w_obj, ww in zip(words, widths):
                is_active = w_obj["start"] <= time < w_obj["end"] + 0.05
                is_past = time >= w_obj["end"] + 0.05
                if is_active:
                    od.rounded_rectangle((cur_x - 8, cy - 30, cur_x + ww + 8, cy + 32), radius=10, fill=_hex_rgb(self.p["accent"]) + (255,))
                    od.text((cur_x + ww // 2, cy), w_obj["text"], fill=_hex_rgb(self.p["ink"]) + (255,), font=f_hi, anchor="mm")
                else:
                    col = _hex_rgb(self.p["paper"]) + (255 if is_past else 210,)
                    od.text((cur_x + ww // 2, cy), w_obj["text"], fill=col, font=f_norm, anchor="mm")
                cur_x += ww + space_w
            frame.paste(overlay, (0, 0), overlay)
            return

        caption = active["text"]
        d = ImageDraw.Draw(frame)
        f = font("sans", 42)
        while f.getlength(caption) > 850 and f.size > 26:
            f = font("sans", f.size - 1)
        d.rounded_rectangle((77, 1530, 1003, 1638), radius=12, fill=self.p["ink"])
        d.text((540, 1584), caption, fill=self.p["paper"], font=f, anchor="mm")

    def frame(self, time, captions):
        index = max(i for i, s in enumerate(self.m.scenes) if s.start <= time)
        scene = self.m.scenes[index]
        frame = self.scene(scene, time)
        tr_dur = 0.42 if scene.transition in ("push_left", "push_up", "dissolve", "curtain", "zoom_through") else 0.45
        if index and scene.transition != "cut" and time - scene.start < tr_dur:
            u = (time - scene.start) / tr_dur
            previous = self.scene(self.m.scenes[index - 1], scene.start)
            if scene.transition == "wipe":
                offset = round(self.w * smooth(u))
                previous.paste(frame.crop((0, 0, offset, self.h)), (0, 0))
                ImageDraw.Draw(previous).rectangle((max(0, offset - 9), 0, min(self.w - 1, offset + 9), self.h), fill=self.p["accent"])
                frame = previous
            elif scene.transition == "dissolve":
                frame = Image.blend(previous, frame, smooth(u))
            elif scene.transition == "push_left":
                p = apply_easing(u, "ease_out")
                shift = round(self.w * p)
                canvas = Image.new("RGB", (self.w, self.h))
                canvas.paste(previous, (-shift, 0))
                canvas.paste(frame, (self.w - shift, 0))
                frame = canvas
            elif scene.transition == "push_up":
                p = apply_easing(u, "ease_out")
                shift = round(self.h * p)
                canvas = Image.new("RGB", (self.w, self.h))
                canvas.paste(previous, (0, -shift))
                canvas.paste(frame, (0, self.h - shift))
                frame = canvas
            elif scene.transition == "curtain":
                p = apply_easing(u, "ease_out")
                offset = round(self.h * p)
                previous.paste(frame.crop((0, 0, self.w, offset)), (0, 0))
                ImageDraw.Draw(previous).rectangle((0, max(0, offset - 4), self.w, min(self.h - 1, offset + 4)), fill=self.p["ink"])
                frame = previous
            elif scene.transition == "zoom_through":
                p = smooth(u)
                z = 1.0 + 0.14 * p
                dx, dy = (self.w - self.w / z) / 2, (self.h - self.h / z) / 2
                prev_z = previous.transform(previous.size, Image.Transform.EXTENT, (dx, dy, self.w - dx, self.h - dy), Image.Resampling.BILINEAR)
                frame = Image.blend(prev_z, frame, p)

        if self.m.progress_bar:
            d = ImageDraw.Draw(frame)
            bar_w = round(self.w * min(1.0, max(0.0, time / max(0.1, self.m.duration))))
            d.rectangle((0, 0, self.w, 8), fill="#263133")
            if bar_w > 0:
                d.rectangle((0, 0, bar_w, 8), fill=self.p["accent"])

        self._draw_captions(frame, time, captions)
        return frame


def _chunk_words_smart(authored: list[str], words: list[dict], line_start: float, timing: str, kinetic: bool) -> list[dict]:
    """Chunk captions cleanly on punctuation/clause boundaries when kinetic mode is enabled."""
    if not kinetic:
        chunks = []
        for i in range(0, len(words), 5):
            chunk = words[i:i + 5]
            chunks.append(dict(
                start=line_start + chunk[0]["start"],
                end=line_start + chunk[-1]["end"] + 0.06,
                text=" ".join(authored[i:i + 5]),
                timing=timing,
            ))
        return chunks

    chunks = []
    cur_auth: list[str] = []
    cur_w: list[dict] = []
    for tok, w in zip(authored, words):
        cur_auth.append(tok)
        cur_w.append(dict(text=tok, start=round(line_start + w["start"], 3), end=round(line_start + w["end"], 3)))
        ends_clause = tok[-1] in ".,?!;:" if tok else False
        if len(cur_auth) >= 4 or (ends_clause and len(cur_auth) >= 2):
            chunks.append(dict(
                start=cur_w[0]["start"],
                end=round(cur_w[-1]["end"] + 0.08, 3),
                text=" ".join(cur_auth),
                words=cur_w,
                timing=timing,
            ))
            cur_auth, cur_w = [], []
    if cur_auth:
        chunks.append(dict(
            start=cur_w[0]["start"],
            end=round(cur_w[-1]["end"] + 0.08, 3),
            text=" ".join(cur_auth),
            words=cur_w,
            timing=timing,
        ))
    return chunks


def _synth_sfx(effect: str, rate: int, rng: np.random.Generator) -> np.ndarray:
    if effect == "whoosh":
        dur = 0.36
        t = np.arange(round(dur * rate)) / rate
        env = np.sin(np.pi * t / dur) ** 1.6
        noise = rng.normal(0.0, 1.0, len(t))
        # Soft low-passed noise + subtle airy pitch sweep
        k = np.ones(18) / 18.0
        smooth_n = np.convolve(noise, k, mode="same")
        sweep = np.sin(2 * np.pi * (140.0 * t + 320.0 * (t ** 2)))
        return env * (0.14 * smooth_n + 0.03 * sweep)
    if effect == "thump":
        dur = 0.28
        t = np.arange(round(dur * rate)) / rate
        env = np.exp(-t * 14.0) * np.minimum(1.0, t / 0.008)
        freq_sweep = 115.0 * np.exp(-t * 10.0) + 48.0
        phase = 2 * np.pi * np.cumsum(freq_sweep) / rate
        return env * (0.24 * np.sin(phase) + 0.04 * np.sin(2.0 * phase))
    if effect == "shutter":
        dur = 0.12
        t = np.arange(round(dur * rate)) / rate
        c1 = np.exp(-t * 85.0) * rng.normal(0.0, 1.0, len(t))
        t2 = np.maximum(0.0, t - 0.042)
        c2 = (t >= 0.042) * np.exp(-t2 * 95.0) * rng.normal(0.0, 1.0, len(t))
        body = np.exp(-t * 45.0) * np.sin(2 * np.pi * 620.0 * t)
        return 0.11 * c1 + 0.09 * c2 + 0.05 * body
    if effect == "chime":
        dur = 0.45
        t = np.arange(round(dur * rate)) / rate
        env = np.exp(-t * 6.5) * np.minimum(1.0, t / 0.01)
        return env * (0.075 * np.sin(2 * np.pi * 587.33 * t) + 0.045 * np.sin(2 * np.pi * 880.0 * t) + 0.02 * np.sin(2 * np.pi * 1174.66 * t))
    if effect == "riser":
        dur = 0.65
        t = np.arange(round(dur * rate)) / rate
        u = t / dur
        env = (u ** 2.2) * np.minimum(1.0, (1.0 - u) / 0.08)
        noise = np.convolve(rng.normal(0.0, 1.0, len(t)), np.ones(12) / 12.0, mode="same")
        tone = np.sin(2 * np.pi * (160.0 * t + 260.0 * (t ** 2)))
        return env * (0.09 * noise + 0.05 * tone)
    # Legacy tick / stamp / swipe preserved
    length = {"tick": 0.13, "stamp": 0.23, "swipe": 0.43}[effect]
    t = np.arange(round(length * rate)) / rate
    envelope = np.sin(np.pi * t / length) ** 2
    return envelope * (0.085 * np.sin(2 * np.pi * (190 * t + 650 * t * t)) + 0.018 * rng.normal(size=len(t)))


def prepare_audio(project, directory, temp):
    rate = 48000
    mix = np.zeros(rate * project.duration)
    sources = []
    lengths = []

    nc = project.narration_config
    if project.narration:
        narration_meta = synthesize_batch(
            [line.text for line in project.narration],
            temp,
            engine=nc.engine,
            voice=nc.voice,
            speed=nc.speed,
            lang_code=nc.lang_code,
            allow_fallback=(nc.lang_code == "a"),
        )
        (directory / "narration-meta.json").write_text(json.dumps(narration_meta, indent=2), encoding="utf-8")
    else:
        narration_meta = {"actual_engine": "none_silent", "voice": None, "files": [], "durations": [], "fallback_used": False}
        (directory / "narration-meta.json").write_text(json.dumps(narration_meta, indent=2), encoding="utf-8")

    for index, (line, wav_str) in enumerate(zip(project.narration, narration_meta["files"], strict=True)):
        path = Path(wav_str)
        samples = np.frombuffer(
            subprocess.check_output(
                ["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(rate), "-ac", "1", "-f", "f32le", "-"],
                timeout=15,
            ),
            dtype="<f4",
        )
        start = round(line.start * rate)
        deadline = project.narration[index + 1].start if index + 1 < len(project.narration) else project.duration
        if start + len(samples) > round(deadline * rate):
            raise ValueError(
                f"Narration cue {index + 1} overruns its slot "
                f"({len(samples)/rate:.2f}s > {deadline - line.start:.2f}s)"
            )
        mix[start:start + len(samples)] += 0.66 * samples
        sources.append(str(path))
        lengths.append(len(samples) / rate)

    captions = []
    if sources:
        conf = temp / "asr.json"
        conf.write_text(json.dumps({"model": str(MODELS / "whisper-tiny"), "files": sources, "language": nc.asr_language}))
        alignment = json.loads(
            subprocess.check_output(
                [str(PYTHON), "-B", "-m", "nexus.operations.media_factory.local_asr", str(conf)],
                cwd=ROOT,
                timeout=120,
            )
        )
        kinetic = nc.caption_style == "kinetic"
        for line, words, length in zip(project.narration, alignment, lengths, strict=True):
            authored = line.text.split()
            def normalized(token):
                asc = unicodedata.normalize("NFKD", token.lower()).encode("ascii", "ignore").decode("ascii")
                return re.sub(r"[^a-z0-9]", "", asc)
            timing = "whisper"
            if [normalized(w) for w in authored] != [normalized(w["text"]) for w in words]:
                timing = f"proportional_from_{narration_meta['actual_engine']}"
                words = [
                    {"start": i * length / len(authored), "end": (i + 1) * length / len(authored)}
                    for i in range(len(authored))
                ]
            captions.extend(_chunk_words_smart(authored, words, line.start, timing, kinetic))

    rng = np.random.default_rng(18)
    for cue in project.audio:
        sig = _synth_sfx(cue.effect, rate, rng)
        start = round(cue.at * rate)
        n = min(len(sig), len(mix) - start)
        if n > 0:
            mix[start:start + n] += sig[:n]

    with wave.open(str(directory / "mix.wav"), "wb") as handle:
        handle.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        handle.writeframes((np.clip(mix, -0.95, 0.95) * 32767).astype("<i2").tobytes())
    (directory / "captions.json").write_text(json.dumps(captions, indent=2), encoding="utf-8")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("schema","audio","sheet","render"))
    parser.add_argument("manifest",type=Path,nargs="?")
    args=parser.parse_args()
    if args.mode=="schema":
        print(json.dumps(Manifest.model_json_schema(),indent=2))
        return
    project=Manifest.model_validate_json(args.manifest.read_bytes())
    directory=args.manifest.resolve().parent
    with tempfile.TemporaryDirectory(prefix="nexus-procedural-") as work:
        temp=Path(work)
        if args.mode=="audio":
            prepare_audio(project,directory,temp)
            return
        compositor=Compositor(project,directory,temp)
        captions=json.loads((directory/"captions.json").read_text(encoding="utf-8"))
        if args.mode=="sheet":
            times=[]
            for scene in project.scenes:
                times.extend([scene.start+.22,scene.start+scene.duration*.55])
            sheet=Image.new("RGB",(1080,410*math.ceil(len(times)/5)), "#242724")
            d=ImageDraw.Draw(sheet)
            for i,t in enumerate(times):
                x,y=i%5*216+7,i//5*410+5
                sheet.paste(compositor.frame(t,captions).resize((202,359),Image.Resampling.LANCZOS),(x,y))
                d.text((x,y+365),f"{t:05.2f}s",font=font("mono",20),fill="#eeeecc")
            sheet.save(directory/"contact-sheet.png")
            return
        cmd=["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",
             f"{compositor.w}x{compositor.h}","-r",str(project.fps),"-i","-","-i",str(directory/"mix.wav"),
             "-c:v","libx264","-preset","fast","-crf","20","-pix_fmt","yuv420p",
             "-c:a","aac","-b:a","160k","-movflags","+faststart",str(directory/"pilot.mp4")]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as process:
            for i in range(project.fps*project.duration):
                process.stdin.write(compositor.frame(i/project.fps,captions).tobytes())
            process.stdin.close()
            if process.wait():
                raise RuntimeError("FFmpeg encode failed")


if __name__=="__main__":
    main()
