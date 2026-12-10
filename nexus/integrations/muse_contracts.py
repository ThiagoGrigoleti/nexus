from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, HttpUrl, model_validator

from ..core.contracts import Record

Identifier = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Text = Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")]
MediaName = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,119}\.(mp4|png|jpg|jpeg|webp|wav|mp3)$")]
Kind = Literal["image", "video", "audio"]
Version = Literal["1.0"]


class Reference(Record):
    kind: Literal["product", "character", "lighting", "art_direction"]
    description: Text
    name: MediaName | None = None
    sha256: Digest | None = None

    @model_validator(mode="after")
    def file_pair(self):
        if (self.name is None) != (self.sha256 is None):
            raise ValueError("Reference requires both name and checksum")
        return self


class Expected(Record):
    artifact_id: Identifier
    kind: Literal["image", "video"]
    prompt: Text
    purpose: Literal["ambientacao", "narrativa", "explicacao"]
    target_seconds: Literal[10] | None = None

    @model_validator(mode="after")
    def duration(self):
        if (self.kind == "video") != (self.target_seconds == 10):
            raise ValueError("Video targets ten seconds")
        return self


class Limits(Record):
    images_per_request: Literal[4] = 4
    videos_per_message: Literal[6] = 6
    max_paid_cost: Literal[0] = 0
    ingest_attempts: int = Field(default=3, ge=1, le=5)


class JobIdentity(Record):
    schema_version: Version
    job_id: Identifier
    operation_id: Identifier
    campaign_id: Identifier


class Brief(JobIdentity):
    status: Literal["pending"] = "pending"
    prompt: Text
    requirements: list[Text] = Field(min_length=1, max_length=16)
    references: list[Reference] = Field(min_length=1, max_length=16)
    artifacts_expected: list[Expected] = Field(min_length=1, max_length=10)
    licensing: Literal["commercial_confirmation_required"] = "commercial_confirmation_required"
    limits: Limits = Field(default_factory=Limits)
    deadline: AwareDatetime
    revision_of: Identifier | None = None

    @model_validator(mode="after")
    def batch(self):
        videos = sum(asset.kind == "video" for asset in self.artifacts_expected)
        images = len(self.artifacts_expected) - videos
        ids = {asset.artifact_id for asset in self.artifacts_expected}
        if videos > self.limits.videos_per_message or images > self.limits.images_per_request:
            raise ValueError("Muse batch exceeds generation limits")
        if len(ids) != len(self.artifacts_expected):
            raise ValueError("Duplicate artifact IDs")
        if not {"product", "lighting", "art_direction"} <= {ref.kind for ref in self.references}:
            raise ValueError("Product, lighting and art direction references are required")
        if any(ref.name and not ref.name.endswith((".png", ".jpg", ".jpeg", ".webp")) for ref in self.references):
            raise ValueError("Shared file references must be images")
        names = [ref.name.casefold() for ref in self.references if ref.name]
        if len(names) != len(set(names)):
            raise ValueError("Shared reference filenames must be distinct")
        return self


class Returned(Record):
    artifact_id: Identifier
    kind: Literal["image", "video"]
    name: MediaName
    sha256: Digest
    licensing: Literal["pending", "internal_only"] = "pending"


class ExternalResult(JobIdentity):
    status: Literal["completed", "failed"]
    artifacts: list[Returned] = Field(default_factory=list, max_length=10)
    notes: Text | None = None

    @model_validator(mode="after")
    def outcome(self):
        if (self.status == "completed") != bool(self.artifacts):
            raise ValueError("Completed results require artifacts")
        if len({a.artifact_id for a in self.artifacts}) != len(self.artifacts):
            raise ValueError("Duplicate artifact IDs")
        return self


class Feedback(JobIdentity):
    decision: Literal["evaluation", "revision_requested"]
    actor: Text
    notes: Text
    rating: int | None = Field(default=None, ge=1, le=5)
    revision_job_id: Identifier | None = None

    @model_validator(mode="after")
    def revision(self):
        if (self.decision == "revision_requested") != bool(self.revision_job_id):
            raise ValueError("A revision request requires a new job ID")
        return self


class LicenseEvidence(Record):
    sha256: Digest
    evidence: Text


class Review(Record):
    actor: Text
    licenses: list[LicenseEvidence] = Field(min_length=1, max_length=12)
    product_fidelity: Literal[True]
    no_fake_testimonials: Literal[True]
    no_misleading_demonstrations: Literal[True]
    advertising_allowed: Literal[True]


class Quota(Record):
    actor: Text
    source: Text
    checked_at: AwareDatetime
    remaining_tokens: int | None = Field(default=None, ge=0)
    percent_used: float | None = Field(default=None, ge=0, le=100)


class CajuMetadata(Record):
    schema_version: Version
    assistant: Literal["Caju"]
    project: Text
    created_at: Text
    language: Text
    owner: Text
    status: Text
    timezone: Text


class CajuImport(Record):
    nexus_import: CajuMetadata
    oportunidades: list[dict] = Field(max_length=200)
    fontes: list[dict] = Field(max_length=200)
    conceitos: list[dict] = Field(max_length=100)
    metodologia: dict = Field(default_factory=dict)
    melhor_oportunidade_detalhe: dict = Field(default_factory=dict)
    demo_gerada_nesta_entrega: dict = Field(default_factory=dict)
    ferramentas_verificadas_disponiveis: dict = Field(default_factory=dict)
    verificacao_conta: dict = Field(default_factory=dict)
    conformidade: dict = Field(default_factory=dict)


class Claim(Record):
    text: Annotated[str, Field(min_length=3, max_length=100)]
    source: HttpUrl
    excerpt: Text
    classification: Literal["official"]
    verified_by: Text


class Composition(Record):
    job_id: Identifier
    product_name: Annotated[str, Field(min_length=3, max_length=75, pattern=r"\S")]
    product_image: Digest
    soundtrack: Digest
    clips: list[Identifier] = Field(min_length=2, max_length=6)
    claims: list[Claim] = Field(default_factory=list, max_length=4)
    preview: bool = True

    @model_validator(mode="after")
    def order(self):
        if len(set(self.clips)) != len(self.clips):
            raise ValueError("Each clip can be selected once")
        return self


class EditorialScene(Record):
    clip: Identifier
    heading: Annotated[str, Field(min_length=3, max_length=45, pattern=r"\S")]
    voice: Annotated[str, Field(min_length=3, max_length=160, pattern=r"\S")]


class EditorialComposition(Record):
    job_id: Identifier
    title: Annotated[str, Field(min_length=3, max_length=75, pattern=r"\S")]
    scenes: list[EditorialScene] = Field(min_length=2, max_length=2)
    sources: list[HttpUrl] = Field(min_length=1, max_length=8)
    visual_origin: Literal["synthetic_ai", "synthetic_fixture"] = "synthetic_ai"

    @model_validator(mode="after")
    def order(self):
        if len({scene.clip for scene in self.scenes}) != len(self.scenes):
            raise ValueError("Each clip can be selected once")
        return self
