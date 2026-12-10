import json
from types import SimpleNamespace

import pytest

from nexus.core.contracts import Agent, Operation, Record, Tool
from nexus.core.gateway import Gateway
from nexus.core.storage import BudgetExceeded
from nexus.integrations.http import RateLimited


class Answer(Record):
    text: str


def config(tmp_path, *targets):
    path = tmp_path / "models.json"
    path.write_text(json.dumps({"routes": {"standard": list(targets)}}), encoding="utf-8")
    return path


def context(app, operation=None, agent=None):
    return SimpleNamespace(operation=operation or app.registry.operations["media_factory"],
                           agent=agent or Agent("writer", "Writer"), check=lambda: None, remaining=lambda: 20,
                           execution=SimpleNamespace(id=None))


def target(provider="openrouter", **attrs):
    return {"provider": provider, "model": "fixture", "context_tokens": 16_000, "max_output_tokens": 128,
            "input_micro_usd_per_million": 1_000_000, "output_micro_usd_per_million": 2_000_000, **attrs}


def test_routing_disabled_remote_uses_mock(app, tmp_path):
    gateway = Gateway(app.store, config(tmp_path, target(), target("mock")))
    result = gateway.complete(context(app), "standard", "Use the editorial data", {"topic": "local"}, Answer, {"text": "mock"})
    assert result.data.text == result.provider == "mock"
    deterministic = gateway.complete(context(app), "deterministic", "", {}, Answer, {"text": "local"})
    assert deterministic.provider == "deterministic"
    assert app.store.overview()["usage"] == []


def test_free_local_allowlist_and_rate_limit_fallback(app, tmp_path, monkeypatch):
    def local(name, price=0):
        return target("ollama", model=name, input_micro_usd_per_million=price,
                      output_micro_usd_per_million=0)

    path = config(tmp_path, target(), local("unknown"), local("first", 1), local("first"), local("second"))
    routes = json.loads(path.read_text())
    routes["free_local_allowlist"] = ["first", "second"]
    path.write_text(json.dumps(routes))
    calls = []

    def respond(url, payload, headers, timeout):
        assert url == "http://127.0.0.1:11434/api/chat"
        model = payload["model"]
        calls.append(model)
        if model == "first":
            raise RateLimited("429")
        return {"model": model, "message": {"content": '{"text":"real-shaped"}'},
                "prompt_eval_count": 10, "eval_count": 5}

    monkeypatch.setattr("nexus.core.gateway.request_json", respond)
    gateway = Gateway(app.store, path, allow_remote=True, allow_local=True)
    for prompt in ("one", "two"):
        output = gateway.complete(context(app), "standard", prompt, {}, Answer, None)
        assert output.model == output.served_model == "second" and output.micro_usd == 0
    assert calls == ["first", "second", "second"]


def test_gateway_rejects_over_budget_before_provider_contact(app, tmp_path, monkeypatch):
    gateway = Gateway(app.store, config(tmp_path, target(input_micro_usd_per_million=10**12)), allow_remote=True)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    def unexpected(*args, **kwargs):
        pytest.fail("Provider contacted despite budget exhaustion")
    monkeypatch.setattr("nexus.core.gateway.request_json", unexpected)
    with pytest.raises(BudgetExceeded):
        gateway.complete(context(app), "standard", "", {}, Answer, {"text": "mock"})


def test_structured_completion_cache_and_usage(app, tmp_path, monkeypatch):
    gateway = Gateway(app.store, config(tmp_path, target()), allow_remote=True)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    calls = []
    def respond(url, payload, headers, timeout):
        calls.append(payload)
        return {"choices": [{"message": {"content": '{"text":"remote fixture"}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    monkeypatch.setattr("nexus.core.gateway.request_json", respond)
    args = (context(app), "standard", "Write", {"topic": "data"}, Answer, {"text": "mock"})
    assert gateway.complete(*args).micro_usd == 20
    assert gateway.complete(*args).micro_usd == 0
    assert calls[0]["response_format"]["type"] == "json_schema"
    assert len(calls) == 1
    assert app.store.overview()["budget"]["spent_micro_usd"] == 20


def test_model_tools_require_permission_and_validate_arguments(app, tmp_path, monkeypatch):
    gateway = Gateway(app.store, config(tmp_path, target(tool_calling=True)), allow_remote=True)
    tool = Tool("normalize", "Normalize supplied text", Answer, lambda value: {"text": value.text.upper()}, model_safe=True)
    operation = Operation("media_factory", (), (), tools=(tool,))
    agent = Agent("writer", "Writer", frozenset({"normalize"}))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    responses = iter([
        {"choices": [{"message": {"tool_calls": [{"id": "call-1", "function": {"name": "normalize", "arguments": '{"text":"data"}'}}]}}]},
        {"choices": [{"message": {"content": '{"text":"DATA"}'}}]},
    ])
    def respond(url, payload, headers, timeout):
        if payload["messages"][-1]["role"] == "tool":
            assert payload["messages"][-1]["content"] == '{"text": "DATA"}'
            assert "tools" not in payload
        return next(responses)
    monkeypatch.setattr("nexus.core.gateway.request_json", respond)
    args = ("standard", "Write", {}, Answer, {"text": "mock"}, ("normalize",))
    with pytest.raises(PermissionError):
        gateway.complete(context(app, operation), *args)
    assert gateway.complete(context(app, operation, agent), *args).data.text == "DATA"

