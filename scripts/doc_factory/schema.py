"""Strict declarative Pydantic schema for Beyond Default episodes. No arbitrary code execution."""
from __future__ import annotations

import math
from typing import Annotated, Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Time = Annotated[float, Field(ge=0, le=60, allow_inf_nan=False)]
Point = tuple[int, int]
Size = tuple[Annotated[int, Field(gt=0, le=2048)], Annotated[int, Field(gt=0, le=2048)]]

SpriteKind = Literal[
    "dossier_card",
    "split_compare",
    "flow_diagram",
    "grid_matrix",
    "concentric_diagram",
    "timeline_strip",
    "bar_chart",
    "torn_cutout",
    "tech_device",
    "map_panel",
    "checklist_card",
    "media_frame",
    "evidence_board",
]

SoundtrackPreset = Literal[
    "marimba",
    "oceanic",
    "investigative",
    "retro_pulse",
    "cipher_pulse",
    "minimal_grid",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceItem(StrictModel):
    id: Annotated[str, Field(min_length=2, max_length=48)]
    url: Annotated[str, Field(pattern=r"^https?://")]
    supports: Annotated[str, Field(min_length=5, max_length=320)]


class SpriteSpec(StrictModel):
    kind: SpriteKind
    size: Size
    params: dict[str, Any] = Field(default_factory=dict)


class FootageSpec(StrictModel):
    path: Annotated[str, Field(min_length=3, max_length=200)]
    rights: Annotated[str, Field(min_length=3, max_length=120)] = "original_capture"

    @model_validator(mode="after")
    def validate_relative(self):
        if self.path.startswith(("/", "\\")) or ".." in self.path or ":" in self.path:
            raise ValueError("footage path must be relative inside episode directory")
        return self


class ThumbnailSpec(StrictModel):
    kicker: Annotated[str, Field(min_length=2, max_length=48)]
    headline_top: Annotated[str, Field(min_length=1, max_length=32)]
    headline_bottom: Annotated[str, Field(min_length=1, max_length=32)]
    highlight_width: Annotated[int, Field(ge=120, le=920)] = 740
    hero_sprites: list[dict[str, Any]] = Field(min_length=1, max_length=4)
    pill_text: Annotated[str, Field(min_length=2, max_length=40)]
    seed: int = 30


class SceneElement(StrictModel):
    type: Literal["text", "highlight", "arrow", "sprite", "footage"]
    position: Point
    size: Size
    animation: Literal["static", "rise", "reveal", "float", "travel"] = "static"
    destination: Point | None = None
    travel_seconds: Annotated[float, Field(gt=0, le=60)] = 1.0
    delay: Time = 0
    asset: str | None = None
    text: str = Field(default="", max_length=120)
    color: Literal["ink", "muted", "accent", "paper"] = "ink"
    face: Literal["serif", "sans", "mono"] = "sans"
    halftone: bool = False

    @model_validator(mode="after")
    def validate_travel(self):
        if (self.animation == "travel") != (self.destination is not None):
            raise ValueError("travel animation requires exactly one destination")
        return self


class SceneSpec(StrictModel):
    start: Time
    duration: Annotated[float, Field(gt=0, le=60)]
    camera: Annotated[float, Field(ge=0, le=0.10)] = 0.035
    transition: Literal["cut", "wipe"] = "cut"
    elements: list[SceneElement] = Field(min_length=1, max_length=24)


class NarrationLine(StrictModel):
    start: Time
    text: Annotated[str, Field(min_length=1, max_length=260)]


class AudioCue(StrictModel):
    at: Time
    effect: Literal["tick", "swipe", "stamp"]


class SoundtrackSpec(StrictModel):
    preset: SoundtrackPreset = "retro_pulse"
    bed_gain: Annotated[float, Field(ge=0.0, le=0.04)] = 0.011
    target_lufs: Annotated[float, Field(ge=-22.0, le=-14.0)] = -16.0
    true_peak_db: Annotated[float, Field(ge=-6.0, le=-1.0)] = -1.5


class EpisodeBlueprint(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    episode_num: Annotated[str, Field(pattern=r"^[0-9]{3}$")]
    project_id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,64}$")]
    title: Annotated[str, Field(min_length=4, max_length=120)]
    scope: Annotated[str, Field(min_length=10, max_length=400)]
    footer: Annotated[str, Field(min_length=3, max_length=60)]
    duration: Annotated[int, Field(ge=25, le=45)]
    fps: Literal[24, 30] = 30
    resolution: tuple[Literal[1080], Literal[1920]] = (1080, 1920)
    palette: dict[Literal["paper", "ink", "muted", "accent"], Color] = Field(
        default_factory=lambda: {
            "paper": "#e9e4d5",
            "ink": "#1b2324",
            "muted": "#515b55",
            "accent": "#c8ff00",
        }
    )
    caption_body: Annotated[str, Field(min_length=10, max_length=400)]
    hashtags: list[Annotated[str, Field(pattern=r"^#[A-Za-z0-9]+$")]] = Field(min_length=2, max_length=5)
    sources: list[SourceItem] = Field(min_length=2, max_length=10)
    notes: list[str] = Field(default_factory=list, max_length=8)
    sprites: dict[str, SpriteSpec] = Field(min_length=1, max_length=12)
    footage: dict[str, FootageSpec] = Field(default_factory=dict, max_length=4)
    thumbnail: ThumbnailSpec
    scenes: list[SceneSpec] = Field(min_length=3, max_length=10)
    narration: list[NarrationLine] = Field(min_length=3, max_length=15)
    audio: list[AudioCue] = Field(default_factory=list, max_length=40)
    soundtrack: SoundtrackSpec = Field(default_factory=SoundtrackSpec)
    publication_authorized: Literal[False] = False

    @model_validator(mode="after")
    def validate_timeline(self):
        end = 0.0
        for scene in self.scenes:
            if not math.isclose(scene.start, end, abs_tol=1e-6):
                raise ValueError(f"Scene start {scene.start} is not contiguous with {end}")
            end += scene.duration
            for el in scene.elements:
                if el.type == "sprite" and el.asset not in self.sprites:
                    raise ValueError(f"Unknown sprite asset: {el.asset}")
                if el.type == "footage" and el.asset not in self.footage:
                    raise ValueError(f"Unknown footage asset: {el.asset}")
                if el.type not in ("sprite", "footage") and el.asset is not None:
                    raise ValueError(f"Unexpected asset on {el.type}")
        if len(self.sprites) + len(self.footage) > 12:
            raise ValueError("Combined sprites and footage cannot exceed 12 assets")
        if not math.isclose(end, self.duration, abs_tol=1e-6):
            raise ValueError(f"Scene durations sum to {end}, expected {self.duration}")
        starts = [n.start for n in self.narration]
        if starts != sorted(set(starts)) or any(t >= end for t in starts + [c.at for c in self.audio]):
            raise ValueError("Invalid narration or audio cue timing")
        return self
