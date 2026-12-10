import json
import time
from pathlib import Path

from .muse_contracts import Brief, CajuImport, Composition, EditorialComposition, ExternalResult, Feedback, Quota, Review
from .muse_transport import read_json
from ..operations.media_factory.commerce import Hunt, ProductHunter

DOCUMENTS = {
    "export": Brief, "result": ExternalResult, "feedback": Feedback, "review": Review,
    "quota": Quota, "import-caju": CajuImport, "render": Composition, "render-editorial": EditorialComposition,
    "hunt": Hunt,
}


def configure(commands):
    group = commands.add_parser("muse").add_subparsers(dest="muse_command", required=True)
    group.add_parser("status")
    group.add_parser("prepare")
    poll = group.add_parser("poll")
    poll.add_argument("--job")
    poll.add_argument("--watch", type=int, metavar="SECONDS")
    for command in DOCUMENTS:
        sub = group.add_parser(command)
        if command == "review":
            sub.add_argument("job")
        sub.add_argument("file", type=Path)
    group.add_parser("stage").add_argument("file", type=Path)
    attach = group.add_parser("attach")
    attach.add_argument("import_id")
    attach.add_argument("reference")
    attach.add_argument("sha256")


def run(provider, args):
    command = args.muse_command
    if command == "status":
        return provider.status()
    if command == "prepare":
        provider.transport.prepare()
        return {"type": provider.transport.kind, "root": str(provider.transport.root)}
    if command == "poll":
        if args.watch is None:
            return provider.poll(args.job)
        if not 5 <= args.watch <= 300:
            raise ValueError("--watch must be between 5 and 300 seconds")
        last = None
        try:
            while True:
                jobs = provider.poll(args.job)
                states = [{key: row[key] for key in ("id", "state", "error", "attempts")} for row in jobs]
                if states != last:
                    print(json.dumps(states, ensure_ascii=False), flush=True)
                    last = states
                if args.job and jobs[0]["state"] in {"completed", "failed", "expired"}:
                    return jobs[0]
                time.sleep(args.watch)
        except KeyboardInterrupt:
            return {"stopped": True}
    if command == "stage":
        return provider.stage(args.file, args.file.name)
    if command == "attach":
        return provider.attach(args.import_id, args.reference, args.sha256)
    body = DOCUMENTS[command].model_validate(read_json(args.file))
    if command == "review":
        provider.review(args.job, body)
        return {"id": args.job}
    if command == "hunt":
        return ProductHunter().rank(body.opportunities)
    handlers = {"export": provider.export, "result": provider.submit_result, "feedback": provider.feedback,
                "quota": provider.quota, "import-caju": provider.import_caju, "render": provider.enqueue,
                "render-editorial": provider.enqueue_editorial}
    return handlers[command](body)
