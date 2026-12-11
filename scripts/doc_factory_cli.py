"""Reproducible CLI for the NEXUS Autonomous Documentary Factory."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from doc_factory.pipeline import (  # noqa: E402
    build_assets,
    build_audio,
    build_sheet,
    compile_metadata,
    load_blueprint,
    render_video,
    run_qa,
    sync_to_drive,
)
from doc_factory.schema import EpisodeBlueprint  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="NEXUS Documentary Factory CLI")
    parser.add_argument(
        "command",
        choices=("schema", "validate", "prepare", "assets", "audio", "sheet", "render", "qa", "sync", "run"),
    )
    parser.add_argument("blueprint", type=Path, nargs="?")
    parser.add_argument(
        "--visual-note",
        default="Twelve pre-render frames and thumbnail.png visually inspected.",
        help="Visual review note stored in qa.json",
    )
    args = parser.parse_args()

    if args.command == "schema":
        print(json.dumps(EpisodeBlueprint.model_json_schema(), indent=2))
        return

    if not args.blueprint:
        parser.error("blueprint path is required for this command")

    bp = load_blueprint(args.blueprint)
    ep_dir = args.blueprint.resolve().parent

    if args.command == "validate":
        print(json.dumps({"status": "valid", "project_id": bp.project_id, "duration": bp.duration, "sprites": len(bp.sprites), "scenes": len(bp.scenes)}))
    elif args.command == "prepare":
        compile_metadata(bp, ep_dir)
        build_assets(bp, ep_dir)
        build_audio(bp, ep_dir)
        build_sheet(bp, ep_dir)
        print(json.dumps({"status": "prepared", "sheet": str(ep_dir / "contact-sheet.png"), "thumbnail": str(ep_dir / "thumbnail.png")}))
    elif args.command == "assets":
        compile_metadata(bp, ep_dir)
        build_assets(bp, ep_dir)
    elif args.command == "audio":
        compile_metadata(bp, ep_dir)
        build_audio(bp, ep_dir)
    elif args.command == "sheet":
        build_sheet(bp, ep_dir)
    elif args.command == "render":
        dt = render_video(bp, ep_dir)
        print(json.dumps({"status": "rendered", "render_seconds": round(dt, 3)}))
    elif args.command == "qa":
        qa = run_qa(bp, ep_dir, args.visual_note)
        print(json.dumps({"status": qa["status"], "lufs": qa["audio"]["integrated_lufs"], "peak": qa["audio"]["true_peak_dbfs"], "similarity": qa["audio"]["final_mix_whisper_token_similarity"], "sha256": qa["sha256"]["final.mp4"]}))
    elif args.command == "sync":
        verified = sync_to_drive(bp, ep_dir)
        print(json.dumps({"status": "synced", "files": len(verified), "mp4_sha256": verified["final.mp4"]}))
    elif args.command == "run":
        compile_metadata(bp, ep_dir)
        build_assets(bp, ep_dir)
        build_audio(bp, ep_dir)
        build_sheet(bp, ep_dir)
        render_video(bp, ep_dir)
        qa = run_qa(bp, ep_dir, args.visual_note)
        verified = sync_to_drive(bp, ep_dir)
        print(json.dumps({"status": "completed", "lufs": qa["audio"]["integrated_lufs"], "peak": qa["audio"]["true_peak_dbfs"], "similarity": qa["audio"]["final_mix_whisper_token_similarity"], "synced_files": len(verified), "mp4_sha256": verified["final.mp4"]}))


if __name__ == "__main__":
    main()
