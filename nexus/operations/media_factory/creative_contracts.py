from typing import Literal

from pydantic import Field

from ...core.contracts import Record
from .editorial import IntelligenceInput

Preset = Literal["economy", "balanced", "cinematic"]


class CreativeInput(IntelligenceInput):
    preset: Preset = "economy"


class VoiceProfile(Record):
    engine: Literal["system"] = "system"
    voice: str = "auto"
    rate: int = Field(default=0, ge=-4, le=4)
    pause_ms: int = Field(default=180, ge=50, le=450)
    neural_length_scale: float = Field(default=1.10, ge=0.8, le=1.35)
    neural_sentence_pause_ms: int = Field(default=240, ge=50, le=450)


class StyleBible(Record):
    version: str
    composition: str
    lighting: str
    lens: str
    rhythm: str
    sound: str
    voice: VoiceProfile


class Shot(Record):
    scene: int
    kind: Literal["hook", "evidence", "resolution"]
    narrative: str
    composition: str
    camera: str
    lighting: str
    sound: str
    reference: str
    target_seconds: float
    media_query: str


class Direction(Record):
    concept: str
    narrative: str
    palette: tuple[str, str, str]
    style: StyleBible
    shot_list: list[Shot]


class Candidate(Record):
    id: str
    provider: Literal["nasa", "wikimedia", "pexels", "local", "comfyui", "procedural", "higgsfield"]
    catalog_id: str = ""
    title: str
    terms: list[str]
    kind: Literal["image", "video"]
    origin: str
    author: str
    license: str
    rights_url: str
    attribution: str
    reviewed: bool = False
    caption: str = ""
    context: str = ""
    cost_micro_usd: int = Field(default=0, ge=0)
    sha256: str = ""
    locator: str = ""
    in_seconds: float = Field(default=0, ge=0, le=3600)


class MediaUse(Record):
    scene: int
    candidate: Candidate
    artifact: str
    sha256: str
    match_terms: list[str]


class RoutedAssets(Record):
    engine: str
    colors: list[str]
    backgrounds: dict[int, str] = Field(default_factory=dict)
    provenance: str | None = None
    license: str | None = None
    media: list[MediaUse] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class Estimate(Record):
    preset: Preset
    textual_ceiling_micro_usd: int
    audiovisual_micro_usd: int
    premium_requires_approval: bool
    providers: list[str]

