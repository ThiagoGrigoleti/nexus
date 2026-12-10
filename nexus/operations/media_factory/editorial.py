from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from ...core.contracts import Record
from .schemas import Quality, Script


class ChannelProfile(Record):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{2,47}$")
    name: str = Field(min_length=3, max_length=80)
    niche: str = Field(min_length=3, max_length=100)
    audience: str = Field(min_length=3, max_length=180)
    language: Literal["pt-BR"] = "pt-BR"
    tone: str = Field(min_length=3, max_length=180)
    voice: str = Field(default="auto", max_length=100)
    width: Literal[720, 1080] = 1080
    duration: tuple[int, int] = (14, 55)
    cadence_per_week: int = Field(ge=1, le=21)
    palette: tuple[str, str, str]
    font: Literal["Arial", "Georgia", "Trebuchet MS"] = "Arial"
    layout: Literal["orbit", "archive"]
    restrictions: list[str] = Field(max_length=10)
    experiment: str = Field(min_length=8, max_length=240)
    monthly_micro_usd: int = Field(ge=0, le=15_000_000)
    min_score: int = Field(ge=60, le=100)
    feeds: list[Literal["nasa", "archives", "smithsonian"]] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def validate_values(self):
        import re

        if not 8 <= self.duration[0] < self.duration[1] <= 60:
            raise ValueError("Duração deve ficar entre 8 e 60 segundos")
        if not all(re.fullmatch(r"[A-Fa-f0-9]{6}", color) for color in self.palette):
            raise ValueError("A paleta exige três cores HEX sem prefixo")
        if len(set(self.feeds)) != len(self.feeds):
            raise ValueError("Feeds duplicados não são permitidos")
        return self


class Production(Record):
    channel: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{2,47}$")
    topic: str = Field(default="", max_length=160)
    due_at: AwareDatetime | None = None
    idempotency: str = Field(min_length=1, max_length=100)
    preset: Literal["economy", "balanced", "cinematic"] | None = None


class IntelligenceInput(Record):
    profile: ChannelProfile
    topic: str = Field(default="", max_length=160)


class Evidence(Record):
    id: str
    url: str
    feed_url: str
    publisher: str
    title: str
    excerpt: str
    published_at: str | None
    retrieved_at: str
    score: int = 0
    article_excerpt: str = ""


class Discovery(Record):
    evidence: list[Evidence]
    retrieval_errors: list[str]


class Plan(Record):
    topic: str
    evidence_id: str
    audience: str
    angle: str
    experiment: str
    variant: Literal["question", "statement"]
    channel: str


class NarratedDraft(Record):
    title: str = Field(min_length=5, max_length=75)
    hook: str = Field(min_length=15, max_length=100)
    explanation: str = Field(min_length=60, max_length=200)
    ending: str = Field(min_length=22, max_length=135)
    explanation_heading: str = Field(default="O que a fonte registra", min_length=5, max_length=45)
    visual_beats: list[str] = Field(default_factory=list, max_length=3)


class EditorialScript(Script):
    evidence_id: str
    unverified: list[str] = Field(default_factory=list)


class Critique(Record):
    supported: bool
    natural_portuguese: bool
    narrative: bool
    note: str = Field(max_length=260)


class Gate(Quality):
    score: int
    reasons: list[str]
    assessor: str
    unverified: list[str] = Field(default_factory=list)


class DiagnosisInput(Record):
    symptoms: str = Field(min_length=5, max_length=1000)


class Diagnosis(Record):
    category: Literal["render","research","allocation","general"]
    next_checks: list[str]
    approval_required: Literal[True] = True

