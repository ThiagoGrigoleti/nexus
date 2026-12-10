import argparse
import json
import platform
import shutil
from datetime import date

from .app import Nexus
from .core.runtime import Worker
from .integrations import muse_cli
from .operations.media_factory import trend_radar


def doctor():
    print(json.dumps({"os": platform.platform(), "cpu": platform.processor(),
                      "python": platform.python_version(),
                      "tools": {tool: shutil.which(tool) for tool in
                                ("ffmpeg", "ffprobe", "espeak-ng", "powershell.exe", "node", "docker",
                                 "wsl", "ollama", "nvidia-smi", "codex")}}, indent=2))


def main():
    parser = argparse.ArgumentParser(prog="python -m nexus")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    commands.add_parser("worker")
    commands.add_parser("init")
    serve = commands.add_parser("api")
    serve.add_argument("--port", type=int, default=8765)
    connector = commands.add_parser("mcp")
    connector.add_argument("--port", type=int, default=8767)
    demo = commands.add_parser("demo")
    demo.add_argument("--key", default="demo-ciclo-agua-v1")
    pilot = commands.add_parser("creative-probe")
    pilot.add_argument("--channel", default="tech-science")
    pilot.add_argument("--topic", default="NASA Hybrid Jet Engine")
    pilot.add_argument("--key", required=True)
    premium = commands.add_parser("higgsfield-run")
    premium.add_argument("quote_id")
    analytics = commands.add_parser("import-youtube-analytics")
    analytics.add_argument("run_id")
    analytics.add_argument("published_date", type=date.fromisoformat)
    muse_cli.configure(commands)
    radar = commands.add_parser("trend-radar").add_subparsers(dest="radar_command", required=True)
    intake = radar.add_parser("import")
    intake.add_argument("file")
    intake.add_argument("--source", required=True, choices=("drive", "muse", "grok", "vidiq", "youtube-fixture"))
    rank = radar.add_parser("rank")
    rank.add_argument("--fixtures", action="store_true")
    inspect_monid = radar.add_parser("monid-inspect")
    inspect_monid.add_argument("endpoint", nargs="?")
    inspect_monid.add_argument("--refresh", action="store_true")
    reconcile_monid = radar.add_parser("monid-reconcile")
    reconcile_monid.add_argument("run_id")
    radar.add_parser("monid-smoke")
    args = parser.parse_args()
    if args.command == "doctor":
        doctor()
        return
    app = Nexus()
    if args.command == "api":
        import uvicorn
        from .api import create_api

        uvicorn.run(create_api(app), host="127.0.0.1", port=args.port, access_log=False)
    elif args.command == "mcp":
        import uvicorn
        from .integrations.editorial_mcp import create_mcp

        uvicorn.run(create_mcp(app), host="127.0.0.1", port=args.port, access_log=False)
    elif args.command == "worker":
        Worker(app).serve()
    elif args.command == "init":
        print(app.store.path)
    elif args.command == "demo":
        run = app.store.enqueue("media_factory", "short", {
            "topic": "Como funciona o ciclo da água?",
            "summary": "O calor do Sol evapora a água da superfície. O vapor esfria e se condensa em pequenas gotas, formando nuvens. Quando as gotas ficam pesadas o bastante, caem como chuva e voltam ao solo.",
        }, args.key)
        print(run)
    elif args.command == "creative-probe":
        profile = app.editorial.channel(args.channel)
        run = app.store.enqueue("media_factory", "creative_probe",
              {"profile": profile.model_dump(mode="json"), "topic": args.topic}, args.key)
        print(run)
    elif args.command == "higgsfield-run":
        print(app.creative_spend.execute(args.quote_id))
    elif args.command == "muse":
        from .core.storage import Conflict

        try:
            print(json.dumps(muse_cli.run(app.muse, args), ensure_ascii=False, indent=2))
        except (ValueError, KeyError, OSError, Conflict) as error:
            parser.error(str(error))
    elif args.command == "trend-radar":
        from pathlib import Path
        from .integrations.muse_transport import read_json

        try:
            if args.radar_command == "import":
                result = trend_radar.import_document(app.store, args.source, read_json(Path(args.file)))
            elif args.radar_command in {"monid-inspect", "monid-smoke", "monid-reconcile"}:
                from .integrations.monid import CONFIG, Monid, purge_expired

                monid = Monid(app.store)
                config = read_json(CONFIG)
                if args.radar_command == "monid-inspect":
                    endpoints = [args.endpoint] if args.endpoint else config["endpoints"]
                    result = [monid.inspect(endpoint, refresh=args.refresh) for endpoint in endpoints]
                elif args.radar_command == "monid-reconcile":
                    result = monid.reconcile(args.run_id)
                else:
                    purge_expired(app.store)
                    calls = []
                    for endpoint, query in config["smoke"][:6]:
                        if endpoint == "/free/x/search":
                            parser.error("Project rules prohibit live X tests")
                        try:
                            items, cached = monid.collect(endpoint, {"query": query, "limit": 5})
                            imported = trend_radar.import_document(app.store, "monid", {"items": items})
                        except (ValueError, OSError) as error:
                            calls.append({"endpoint": endpoint, "query": query, "error": str(error)})
                            break
                        calls.append({"endpoint": endpoint, "query": query, "cached": cached, **imported})
                    result = {"calls": calls, "ranking": trend_radar.ranking(app.store)}
            else:
                result = trend_radar.ranking(app.store, fixtures=args.fixtures)
            print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
        except (ValueError, KeyError, TypeError, OSError) as error:
            parser.error(str(error))
    else:
        if app.publisher.channel != "youtube":
            parser.error("Configure explicit YouTube activation before importing")
        from .integrations.youtube import YouTubeAnalytics
        from .operations.media_factory.schemas import Analytics, Publication

        detail = app.store.detail(args.run_id)
        if detail["operation"] != "media_factory":
            parser.error("Execution must belong to Media Factory")
        publications = [item for item in detail["artifacts"] if item["step"] == "publishing_queue"]
        if not publications:
            parser.error("Execution has no published video")
        publication = Publication.model_validate(publications[-1]["data"])
        if publication.mode != "youtube":
            parser.error("Execution contains a simulated publication")
        values = YouTubeAnalytics().first_seven_complete_days(publication.video_id, args.published_date)
        metrics = Analytics(source="youtube", format=publication.format, **values)
        app.store.remember("media_factory", "semantic", f"analytics:{publication.video_id}",
                           metrics.model_dump(exclude={"source", "format"}))
        print(metrics.model_dump_json())


if __name__ == "__main__":
    main()

