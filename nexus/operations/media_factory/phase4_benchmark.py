import time
from types import SimpleNamespace

from pydantic import Field

from .creative import scout_tool
from ...core.contracts import Agent, Record
from ...core.gateway import RouteUnavailable
from ...core.storage import BudgetExceeded


class WritingSample(Record):
    hook_pt: str = Field(min_length=12, max_length=125)
    body_pt: str = Field(min_length=75, max_length=500)
    hook_en: str = Field(min_length=12, max_length=125)
    body_en: str = Field(min_length=75, max_length=500)


class EditorialSample(Record):
    evidence_id: str = Field(max_length=40)
    factual_error: str = Field(min_length=6, max_length=160)
    shots: list[str] = Field(min_length=3, max_length=3)


class ToolSample(Record):
    terms: list[str]


def run(app, run_id=None):
    operation = app.registry.operations["media_factory"]
    data = {"source_id": "fixture-ice", "evidence": "A water sample froze in a laboratory. The researchers then inspected the ice with a microscope. They reported no temperature or time."}
    outcomes = []
    for role, targets in app.gateway.config.roles.items():
        if not role.startswith("candidate") or not targets:
            continue
        agent = Agent(role, "benchmark", frozenset({"inspect_terms"}))
        context = SimpleNamespace(agent=agent, operation=operation, execution=SimpleNamespace(id=run_id, workflow="phase4_benchmark"),
                                  raw={}, check=lambda: None, remaining=lambda: 45)
        cases = [
            ("bilingual", WritingSample, "Write two original short hooks and bodies, one Brazilian Portuguese and one English. "
             "Avoid invented facts. In each body explain that the lab example is limited. Output JSON.", data, ()),
            ("editorial", EditorialSample, "Copy the source ID, find the unsupported claim in the draft, and propose three shots. Output JSON.",
             data | {"draft": "The sample froze in precisely 8 seconds."}, ()),
            ("tool", ToolSample, "Call inspect_terms exactly once with the text laboratory microscope. After the tool result, copy terms into JSON.",
             {"text": "laboratory microscope"}, ("inspect_terms",)),
        ]
        for name, schema, prompt, payload, tool_names in cases:
            started = time.perf_counter()
            before = app.store.run_cost(run_id) if run_id else app.store.overview()["budget"]["spent_micro_usd"]
            report = {"model": targets[0].model, "task": name}
            try:
                result = app.gateway.complete(context, "cheap", prompt, payload, schema, {}, tool_names)
                value = result.data.model_dump()
                report.update(parsed=True, result=value, provider=result.provider, native_tools=list(result.tools_used))
                if name == "editorial":
                    report["rubric_ok"] = value["evidence_id"] == "fixture-ice" and "8" in value["factual_error"]
                elif name == "tool":
                    report["rubric_ok"] = bool(result.tools_used) and {"laboratory", "microscope"} == set(value["terms"])
                else:
                    report["rubric_ok"] = "microsc" in value["body_pt"].casefold() and "microsc" in value["body_en"].casefold() and "8" not in (value["body_pt"] + value["body_en"])
            except (RouteUnavailable, BudgetExceeded) as exc:
                report.update(parsed=False, rubric_ok=False, error=type(exc).__name__)
            after = app.store.run_cost(run_id) if run_id else app.store.overview()["budget"]["spent_micro_usd"]
            report.update(seconds=round(time.perf_counter()-started, 2), ledger_micro_usd=after-before)
            outcomes.append(report)
    return outcomes

