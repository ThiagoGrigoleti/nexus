"""Run one real structured completion per installed, allowlisted model."""
import json
import argparse
import tempfile
import time
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from pydantic import Field

from nexus.app import Nexus, PROJECT
from nexus.core.contracts import Agent, Record
from nexus.core.gateway import Gateway, RouteUnavailable
from nexus.integrations.http import request_json


def openrouter_routes():
    import os

    headers = {"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"]}
    base = "https://openrouter.ai/api/v1"
    request_json(base + "/key", headers=headers)
    models = {model["id"]: model for model in request_json(base + "/models", headers=headers)["data"]}
    selected = {}
    for model in ("meta/muse-ember-1.1:free", "nvidia/nemotron-3.5-super-vl:free"):
        entry = models.get(model)
        if not entry or "structured_outputs" not in entry.get("supported_parameters", []):
            continue
        prices = entry.get("pricing") or {}
        if {"prompt", "completion"} <= prices.keys() and all(Decimal(str(value)) == 0 for value in prices.values()):
            selected[model] = prices
    return selected


class Brief(Record):
    hook: str = Field(pattern=r"\S")
    angle: str = Field(pattern=r"\S")
    narration: str = Field(pattern=r"\S")
    shot_list: list[str] = Field(min_length=1)
    visual_hook: str = Field(pattern=r"\S")
    cta: str = Field(pattern=r"\S")
    factual_claims_to_verify: list[str] = Field(min_length=1)


def main():
    import os

    parser = argparse.ArgumentParser()
    parser.add_argument("--additional-4b", action="store_true")
    parser.add_argument("--openrouter-free", action="store_true")
    parser.add_argument("--retry-openrouter", action="store_true")
    args = parser.parse_args()
    endpoint = "http://127.0.0.1:11440" if args.additional_4b else "http://127.0.0.1:11439"
    os.environ["NEXUS_FREE_OLLAMA_LARGE_URL" if args.additional_4b else "NEXUS_FREE_OLLAMA_URL"] = endpoint
    os.environ["NEXUS_MONTHLY_USD"] = "0"
    os.environ["NEXUS_PUBLISH_MODE"] = "dry_run"
    os.environ["NEXUS_REMOTE_MODELS"] = "0"
    config = PROJECT / "configs/free_gateway_local.json"
    prices = openrouter_routes() if args.openrouter_free else {}
    if args.openrouter_free and not prices:
        raise SystemExit("No approved zero-price OpenRouter model available")
    installed = set(prices) if args.openrouter_free else {
        item["name"] for item in request_json(endpoint + "/api/tags")["models"]}
    data = {"product": "Squoosh", "audience": "young American professionals",
            "goal": "Make a 25-second faceless video demonstrating image compression."}
    instruction = ("Write in US English. Fill all seven JSON fields in the schema. Narration should fit "
                   "25 seconds. Give timestamped visual steps and list claims to verify. Do not invent measurements.")
    destination = PROJECT / "data/free-gateway-01/benchmark.json"
    report = json.loads(destination.read_text(encoding="utf-8")) if args.additional_4b or args.openrouter_free else {}
    results = report.get("results", [])
    with tempfile.TemporaryDirectory(prefix="nexus-free-gateway-") as workspace:
        if args.openrouter_free:
            config = Path(workspace) / "openrouter-free.json"
            config.write_text(json.dumps({"routes": {}, "roles": {
                f"benchmark-openrouter-{i}": [{"model": model, "provider": "openrouter", "context_tokens": 12000,
                                             "max_output_tokens": 2400 if args.retry_openrouter else 900, "timeout": 40,
                                             "input_micro_usd_per_million": 0, "output_micro_usd_per_million": 0}]
                for i, model in enumerate(prices)}}), encoding="utf-8")
        app = Nexus(data=Path(workspace), model_config=config)
        gateway = Gateway(app.store, config, allow_local=not args.openrouter_free, allow_remote=args.openrouter_free)
        for name, targets in gateway.config.roles.items():
            if (name == "benchmark-4b") != args.additional_4b:
                continue
            model = targets[0].model
            if args.openrouter_free:
                prior = [item for item in results if item["requested_model"] == model]
                if prior and (not args.retry_openrouter or len(prior) >= 2 or prior[-1]["json_valid"]):
                    continue
            if model not in installed:
                results.append({"requested_model": model, "error": "Model not installed", "calls": 0})
                continue
            context = SimpleNamespace(operation=app.registry.operations["media_factory"],
                                      agent=Agent(name, name), execution=SimpleNamespace(id=None),
                                      check=lambda: None, remaining=lambda: 60)
            started = time.monotonic()
            try:
                output = gateway.complete(context, "standard", instruction, data, Brief, None)
            except RouteUnavailable as error:
                result = {"error": str(error), "json_valid": None, "completeness": None, "served_model": None}
            else:
                result = {"json_valid": True, "completeness": "7/7", "served_model": output.served_model,
                          "response": output.data.model_dump(mode="json"), "error": None}
            elapsed = round(time.monotonic() - started, 3)
            with app.store.connect() as db:
                usage = [dict(row) for row in db.execute(
                    "SELECT provider,model,status,amount,cost_basis,input_tokens,output_tokens FROM charges WHERE model=?",
                    (model,))]
            results.append(result | {"requested_model": model, "provider": targets[0].provider,
                                     "latency_seconds": elapsed, "usage": usage, "catalog_pricing": prices.get(model),
                                     "cost_usd": sum(item["amount"] for item in usage) / 1_000_000,
                                     "calls": len(usage)})
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report | {"input": data, "instruction": instruction, "results": results,
                                      "external_calls": sum(row["calls"] for row in results if row["provider"] == "openrouter"),
                                      "limitations": report.get("limitations", [
                                          "Cold/warm state and quality are not controlled.",
                                          "Schema validation does not verify factual claims or narration timing."])},
                                     indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(destination)


if __name__ == "__main__":
    main()
