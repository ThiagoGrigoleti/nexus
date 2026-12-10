from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

from pydantic import BaseModel, ConfigDict, Field


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Artifact(Record):
    id: str
    run_id: str
    step: str
    version: int
    data: dict[str, Any]
    files: dict[str, str]


class Execution(Record):
    id: str
    operation: str
    workflow: str
    state: str
    cursor: int
    attempt: int
    generation: int
    deadline: float


class Evaluation(Record):
    passed: bool
    checks: dict[str, bool]


class Budget(Record):
    limit_micro_usd: int = Field(ge=0)
    spent_micro_usd: int = Field(ge=0)
    reserved_micro_usd: int = Field(ge=0)


class Approval(Record):
    run_id: str
    generation: int
    decision: str
    actor: str
    destination: str = "mock"


class Memory(Protocol):
    def remember(self, operation: str, kind: str, key: str, value: dict): ...
    def recall(self, operation: str, kind: str) -> list[dict]: ...


class ModelProvider(Protocol):
    def complete(self, model: dict, messages: list[dict], schema: dict,
                 tools: list[dict]) -> dict: ...


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: type[Record]
    invoke: Callable[[Record], dict]
    model_safe: bool = False


@dataclass(frozen=True)
class Agent:
    name: str
    role: str
    tools: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Result:
    record: Record
    files: dict[str, Path] = field(default_factory=dict)
    retry_from: str | None = None


@dataclass(frozen=True)
class Task:
    name: str
    agent: str
    schema: type[Record]
    handler: Callable[[Any], Record | Result] | None
    attempts: int = 3
    timeout: int = 30


@dataclass(frozen=True)
class Workflow:
    name: str
    input_schema: type[Record]
    tasks: tuple[Task, ...]


@dataclass(frozen=True)
class Operation:
    name: str
    agents: tuple[Agent, ...]
    workflows: tuple[Workflow, ...]
    tools: tuple[Tool, ...] = ()
    monthly_micro_usd: int = 15_000_000


class Registry:
    def __init__(self, *operations: Operation):
        self.operations = {}
        for operation in operations:
            if operation.name in self.operations or operation.monthly_micro_usd < 0:
                raise ValueError("Invalid operation registration")
            agents = {agent.name for agent in operation.agents}
            tool_names = {tool.name for tool in operation.tools}
            workflows = {workflow.name for workflow in operation.workflows}
            if len(agents) != len(operation.agents) or len(tool_names) != len(operation.tools) or len(workflows) != len(operation.workflows):
                raise ValueError("Duplicate agent, tool or workflow")
            if any(agent.tools - tool_names for agent in operation.agents):
                raise ValueError("Unknown tool permission")
            for workflow in operation.workflows:
                names = {task.name for task in workflow.tasks}
                if not names or len(names) != len(workflow.tasks):
                    raise ValueError("Workflow requires unique tasks")
                if any(task.agent not in agents or task.attempts < 1 or task.timeout < 1
                       for task in workflow.tasks):
                    raise ValueError("Invalid workflow task")
            self.operations[operation.name] = operation

    def workflow(self, operation: str, name: str) -> Workflow:
        for workflow in self.operations[operation].workflows:
            if workflow.name == name:
                return workflow
        raise KeyError(name)

