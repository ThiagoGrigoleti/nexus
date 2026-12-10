from typing import Annotated, Literal, Protocol

from pydantic import Field, StringConstraints, model_validator

from .core.contracts import Record


Key = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_.-]{0,79}$")]
Id = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
LeaseToken = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Capability = Literal[
    "coordination", "operations", "market_research", "product_research", "creative_direction",
    "research", "copywriting", "production_brief", "growth_analysis", "engineering_review",
    "quality_review", "financial_analysis",
]
ROLES = {
    "Chief of Staff": "coordination",
    "Operations Director": "operations",
    "Market Intelligence": "market_research",
    "Product Hunter": "product_research",
    "Creative Director": "creative_direction",
    "Researcher": "research",
    "Copywriter": "copywriting",
    "Producer": "production_brief",
    "Growth Analyst": "growth_analysis",
    "Engineer": "engineering_review",
    "QA Auditor": "quality_review",
    "Financial Controller": "financial_analysis",
}


class AgentCapability(Record):
    name: Capability
    operations: list[Key] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def unique_operations(self):
        if len(set(self.operations)) != len(self.operations):
            raise ValueError("Repeated operation grant")
        return self


class AgentIdentity(Record):
    id: Key
    name: Label
    mission: Text
    provider: Key
    capabilities: list[AgentCapability] = Field(min_length=1, max_length=12)
    tools: list[Literal["editorial_handoff"]] = Field(default_factory=list, max_length=1)
    permissions: list[Literal["editorial_work"]] = Field(default_factory=lambda: ["editorial_work"], max_length=1)
    concurrency: int = Field(default=1, ge=1, le=4)
    simulated: bool = False
    marginal_cost_micro_usd: int | None = Field(default=None, ge=0)
    observed_quota: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def unique_capabilities(self):
        if len({item.name for item in self.capabilities}) != len(self.capabilities):
            raise ValueError("Repeated capability grant")
        return self


class Objective(Record):
    title: Label
    summary: Text
    operation: Key
    idempotency: Label


class SubtaskProposal(Record):
    title: Label
    instructions: Text
    capability: Capability
    deliverables: list[Label] = Field(min_length=1, max_length=8)
    acceptance_criteria: list[Label] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def unique_deliverables(self):
        if len(set(self.deliverables)) != len(self.deliverables):
            raise ValueError("Repeated deliverable")
        return self


class AgentTask(SubtaskProposal):
    objective_id: Id
    idempotency: Label
    dependencies: list[Id] = Field(default_factory=list, max_length=16)
    max_attempts: int = Field(default=3, ge=1, le=5)
    timeout_seconds: int = Field(default=300, ge=10, le=3600)
    deadline: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    budget_micro_usd: Literal[0] = 0
    simulated: bool = False


class TaskLease(Record):
    token: LeaseToken
    attempt: int
    expires_at: float


class ArtifactManifest(Record):
    deliverable: Label
    title: Label
    text: Text
    muse_asset: Digest | None = None


class UsageRecord(Record):
    units: int | None = Field(default=None, ge=0, le=2_147_483_647)
    cost_micro_usd: Literal[0] | None = None


class TaskResult(Record):
    summary: Text
    artifacts: list[ArtifactManifest] = Field(min_length=1, max_length=8)
    proposals: list[SubtaskProposal] = Field(default_factory=list, max_length=3)
    usage: UsageRecord = Field(default_factory=UsageRecord)


class Handoff(Record):
    task_id: Id
    task: SubtaskProposal
    objective: Label
    operation: Key
    upstream: list[TaskResult]
    revision_note: Text | None = None
    lease: TaskLease
    budget_micro_usd: Literal[0] = 0


class AgentProvider(Protocol):
    def heartbeat(self, credential: str) -> dict: ...
    def claim(self, credential: str) -> Handoff | None: ...
    def start(self, credential: str, task_id: str, token: str) -> None: ...
    def submit(self, credential: str, task_id: str, token: str, result: TaskResult) -> None: ...
    def fail(self, credential: str, task_id: str, token: str, reason: str, retryable: bool) -> None: ...


class ApprovalRequest(Record):
    action: Literal["begin", "accept", "revise", "reject"]
    actor: Label
    attempt: int = Field(ge=1, le=5)
    note: Text | None = None
    score: int | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def validate_decision(self):
        if self.action == "revise" and not self.note:
            raise ValueError("A revision requires feedback")
        if self.action == "begin" and self.score is not None:
            raise ValueError("A score requires a completed review decision")
        return self
