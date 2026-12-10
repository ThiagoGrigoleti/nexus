from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, HttpUrl, field_validator

from ...core.contracts import Evaluation, Record

Text = Annotated[str, Field(min_length=1, max_length=900)]
ShortText = Annotated[str, Field(min_length=1, max_length=100)]


class Source(Record):
    url: HttpUrl
    excerpt: Text


class MediaInput(Record):
    topic: ShortText
    summary: Annotated[str, Field(min_length=3, max_length=800)]
    sources: list[Source] = Field(default_factory=list, max_length=8)
    publish_at: AwareDatetime | None = None

    @field_validator("topic", "summary")
    @classmethod
    def require_text(cls, text):
        if not text.strip():
            raise ValueError("Editorial text is empty")
        return text.strip()


class Research(Record):
    topic: ShortText
    notes: Text
    sources: list[Source]


class Brief(Record):
    topic: ShortText
    angle: Text
    audience: ShortText
    format: Literal["educational_short"] = "educational_short"


class Scene(Record):
    heading: ShortText
    voice: Annotated[str, Field(min_length=3, max_length=420)]
    color: str = Field(pattern=r"^[0-9A-Fa-f]{6}$")
    kind: Literal["hook", "explain", "close"] | None = None
    beats: list[Annotated[str, Field(min_length=2, max_length=23)]] = Field(default_factory=list, max_length=3)


class ScriptDraft(Record):
    title: ShortText
    description: Annotated[str, Field(min_length=1, max_length=1000)]
    hook: ShortText
    scenes: list[Scene] = Field(min_length=2, max_length=4)


class Script(ScriptDraft):
    provider: str
    model: str
    prompt_version: Literal["writer-1", "writer-2", "writer-4"] = "writer-1"
    cost_micro_usd: int = Field(ge=0)


class VideoSpec(Record):
    width: Literal[720, 1080] = 720
    height: Literal[1280, 1920] = 1280
    fps: Literal[30] = 30
    language: Literal["pt-BR", "en-US"] = "pt-BR"
    title: ShortText
    scenes: list[Scene] = Field(min_length=2, max_length=6)
    visual_profile: dict | None = None
    creative: dict | None = None


class Assets(Record):
    engine: str
    colors: list[str]
    backgrounds: dict[int, str] = Field(default_factory=dict)
    provenance: str | None = None
    license: str | None = None


class Audio(Record):
    engine: str
    durations: list[Annotated[float, Field(gt=0, le=42)]]


class Cue(Record):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: Text


class Subtitles(Record):
    engine: Literal["script-aligned-v1", "faster-whisper-local"] = "script-aligned-v1"
    cues: list[Cue]


class Render(Record):
    engine: str
    duration: float
    sha256: str


class Quality(Evaluation):
    sha256: str


class Publication(Record):
    mode: Literal["dry_run", "youtube"]
    video_id: str
    exports: list[Literal["tiktok", "instagram"]]
    topic: ShortText
    format: str
    hook: ShortText
    duration: float
    versions: dict[str, str]
    cost_micro_usd: int


class Analytics(Record):
    source: Literal["synthetic", "youtube"] = "synthetic"
    window_days: Literal[7] = 7
    views: int = Field(ge=0)
    average_view_seconds: float = Field(ge=0)
    format: str
    synthetic_scenario: str | None = None


class Strategy(Record):
    cohort: int
    window_days: Literal[7] = 7
    mean_views: float
    mean_watch_seconds: float
    next_experiment: str

