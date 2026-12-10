"""Generate creative directions and assemble a traceable local script."""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

from nexus.app import Nexus, PROJECT
from nexus.core.contracts import Agent
from nexus.core.gateway import Gateway, RouteUnavailable
from nexus.operations.media_factory.script_factory import CreativeBrief, Direction, FactPack, assemble, validate_script


class CaptureGateway(Gateway):
    raw = None

    def _call(self, *args, **kwargs):
        answer, cost, served = super()._call(*args, **kwargs)
        self.raw = answer.get("content")
        return answer, cost, served


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("fact_pack", type=Path)
    parser.add_argument("creative_brief", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--resume-from", type=Path, help="Resume a rejected run with exactly one recorded model call")
    args = parser.parse_args()
    pack = FactPack.model_validate_json(args.fact_pack.read_bytes())
    brief = CreativeBrief.model_validate_json(args.creative_brief.read_bytes())
    args.output.mkdir(parents=True, exist_ok=True)
    if (args.output / "manifest.json").exists():
        raise SystemExit("Output already contains a run; choose a new directory")

    def write(name, payload):
        path = args.output / name
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return hashlib.sha256(path.read_bytes()).hexdigest()

    config = PROJECT / "configs/free_gateway_local.json"
    role = "benchmark-4b"
    model = "huihui_ai/qwen3.5-abliterated:4B"
    os.environ["NEXUS_FREE_OLLAMA_LARGE_URL"] = "http://127.0.0.1:11440"
    os.environ["NEXUS_REMOTE_MODELS"] = "0"
    os.environ["NEXUS_MONTHLY_USD"] = "0"
    os.environ["NEXUS_PUBLISH_MODE"] = "dry_run"
    instruction = (
        "Plan a short product demo. Return only the JSON schema. Write three or four short imperative shots, "
        "plus visual and sound direction. No numerals, prices, memberships, platforms, testimonials or performance "
        "claims in directions. Choose existing evidence IDs and copy one allowed CTA verbatim. "
        "Do not write spoken copy; the system will assemble it from evidence."
    )
    data = {"fact_pack": pack.model_dump(mode="json"), "brief": brief.model_dump(mode="json")}
    attempts = []
    usage_before = []
    inputs = {"fact_pack": hashlib.sha256(args.fact_pack.read_bytes()).hexdigest(),
              "creative_brief": hashlib.sha256(args.creative_brief.read_bytes()).hexdigest()}
    correction = ("Start over. Use Load or Open for the local image, never upload. "
                  "Describe music without a tempo or numerals. Avoid claims in directions.")
    if args.resume_from:
        previous = json.loads((args.resume_from / "manifest.json").read_text(encoding="utf-8"))
        original = json.loads((args.resume_from / "attempts.json").read_text(encoding="utf-8"))
        usage_before = previous["usage"]
        if (previous["status"] != "REJECTED" or previous["inputs_sha256"] != inputs
                or len(usage_before) != 1 or previous["model"] != model or not original[0].get("raw")):
            raise SystemExit("Checkpoint cannot be resumed within the one-correction limit")
        attempts = original[:1]
        data["correction"] = correction
    outputs = {}
    result = None
    with tempfile.TemporaryDirectory(prefix="nexus-script-factory-") as workspace:
        app = Nexus(data=Path(workspace), model_config=config)
        gateway = CaptureGateway(app.store, config, allow_local=True)
        targets = gateway.config.roles[role]
        if [(target.provider, target.model) for target in targets] != [("ollama", model)]:
            raise RuntimeError("Expected exactly one homologated local model")
        context = SimpleNamespace(operation=app.registry.operations["media_factory"],
                                  agent=Agent(role, "Script Factory"), execution=SimpleNamespace(id=None),
                                  check=lambda: None, remaining=lambda: 60)
        for index in range(len(attempts) + 1, 3):
            gateway.raw = None
            try:
                answer = gateway.complete(context, "standard", instruction, data, Direction, None)
                candidate = assemble(pack, brief, answer.data)
                validate_script(pack, brief, candidate)
            except (RouteUnavailable, ValueError) as error:
                attempts.append({"attempt": index, "error": str(error), "raw": gateway.raw})
                data["correction"] = correction
            else:
                result = candidate
                attempts.append({"attempt": index, "error": None, "served_model": answer.served_model,
                                 "raw": gateway.raw})
                break
        with app.store.connect() as db:
            usage = [dict(row) for row in db.execute(
                "SELECT provider,model,status,amount,input_tokens,output_tokens FROM charges ORDER BY created")]
    outputs["attempts.json"] = write("attempts.json", attempts)
    if result:
        outputs["script.json"] = write("script.json", result.model_dump(mode="json"))
        outputs["shot-list.json"] = write("shot-list.json", {"duration": brief.duration, "shots": result.shot_list})
    write("manifest.json", {
        "status": "READY_FOR_HUMAN_REVIEW" if result else "REJECTED", "model": model,
        "editorial_approved": False, "publish_authorized": False, "usage": usage_before + usage,
        "facts_validation": "Exact assembly from approved text and references; no semantic verification of directions.",
        "inputs_sha256": inputs,
        "outputs_sha256": outputs,
    })


if __name__ == "__main__":
    main()
