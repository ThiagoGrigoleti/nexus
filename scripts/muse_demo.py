"""Repeatable local Muse handoff and render demonstration with original fixtures."""

import argparse
import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from nexus.app import Nexus
from nexus.core.runtime import Worker
from nexus.integrations.muse_contracts import Brief, Composition, ExternalResult, Review
from nexus.operations.media_factory.workflow import fingerprint


def generate(path, source, options):
    if not path.exists():
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", source,
                        *options, str(path)], check=True)


def exchange(app):
    provider = app.muse
    folder = app.store.root / "fixtures"
    folder.mkdir(exist_ok=True)
    photo = folder / "produto.png"
    track = folder / "trilha.wav"
    generate(photo, "color=0xf9f5e7:s=432x432,drawbox=x=123:y=73:w=188:h=282:"
                   "color=0x236768:t=fill,drawbox=x=157:y=95:w=120:h=236:color=0x459091:t=fill",
             ["-frames:v", "1", "-threads", "1"])
    generate(track, "sine=frequency=174:sample_rate=48000:duration=20",
             ["-af", "volume=0.14,tremolo=f=2:d=0.7,afade=t=in:d=1,afade=t=out:st=19:d=1"])
    photo_hash = provider.stage(photo, photo.name)["digest"]
    track_hash = provider.stage(track, track.name)["digest"]
    job_id = "demo-muse"
    try:
        identity = provider.job(job_id)["brief"]
    except KeyError:
        identity = {"schema_version": "1.0", "job_id": job_id, "operation_id": "media_factory",
                    "campaign_id": "demo-organizador",
                    "deadline": datetime.now(timezone.utc) + timedelta(days=2)}
    expected = [{"artifact_id": key, "kind": "video", "purpose": "ambientacao", "target_seconds": 10,
                 "prompt": f"Cenário abstrato {key}. Sem produto sintético, texto ou pessoas."}
                for key in ("abertura", "encerramento")]
    brief = Brief.model_validate(identity | {
        "prompt": "Comercial demonstrativo de um organizador fictício, com fundo sintético.",
        "requirements": ["Vertical 9:16", "Preservar a referência real", "Sem cobrança"],
        "references": [{"kind": "product", "description": "Arte original de um produto fictício",
                        "name": photo.name, "sha256": photo_hash},
                       {"kind": "lighting", "description": "Luz difusa e tons claros"},
                       {"kind": "art_direction", "description": "Composição abstrata verde e creme"}],
        "artifacts_expected": expected,
    })
    provider.export(brief)
    files = []
    for key, color in [("abertura", "0x183639"), ("encerramento", "0x294c48")]:
        clip = folder / f"{key}.mp4"
        generate(clip, f"color={color}:s=360x640:r=30,"
                       "drawgrid=w=45:h=50:t=1:c=white@0.09,"
                       "drawbox=x=26:y=160:w=308:h=196:color=0x80b79d@0.2:t=2",
                 ["-t", "10", "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p"])
        target = provider.transport.path("outbox", job_id, clip.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copyfile(clip, target)
        files.append({"artifact_id": key, "name": clip.name, "kind": "video",
                      "sha256": fingerprint(clip), "licensing": "internal_only"})
    result = ExternalResult.model_validate({key: getattr(brief, key) for key in
                                             ("schema_version", "job_id", "operation_id", "campaign_id")} |
                                            {"status": "completed", "artifacts": files})
    provider.transport.write("outbox", job_id, "result.json", result.model_dump(mode="json"))
    job = provider.poll(job_id)[0]
    if job["state"] != "completed":
        raise RuntimeError(job)
    provider.review(job_id, Review.model_validate({
        "actor": "Operador da demonstração", "product_fidelity": True, "no_fake_testimonials": True,
        "no_misleading_demonstrations": True, "advertising_allowed": True,
        "licenses": [{"sha256": digest, "evidence": "Fixture original criada por scripts/muse_demo.py para QA local"}
                     for digest in (photo_hash, track_hash)],
    }))
    plan = Composition(job_id=job_id, product_name="Organizador Modular", product_image=photo_hash,
                       soundtrack=track_hash, clips=["abertura", "encerramento"])
    return brief, result, plan


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args()
    if not args.data.is_absolute():
        parser.error("--data exige diretório absoluto e local")
    os.environ.pop("NEXUS_MUSE_DRIVE_DIR", None)
    os.environ.update(NEXUS_PUBLISH_MODE="dry_run", NEXUS_YOUTUBE_ENABLED="0",
                      NEXUS_LOCAL_MODELS="0", NEXUS_REMOTE_MODELS="0", NEXUS_PUBLIC_FEEDS="0")
    app = Nexus(data=args.data)
    with app.store.connect() as db:
        if not app.store.path.samefile(db.execute("PRAGMA database_list").fetchone()["file"]):
            raise RuntimeError("SQLite local não confirmado")
    brief, _, plan = exchange(app)
    run = app.muse.enqueue(plan)
    worker = Worker(app)
    while worker.tick():
        pass
    detail = app.store.detail(run)
    if detail["state"] != "completed":
        raise RuntimeError(detail["events"])
    artifact = detail["artifacts"][-1]
    video = app.safe_path(app.store.artifact(run, artifact["id"]).files["video"])
    print(json.dumps({"job_id": brief.job_id, "run_id": run, "video": str(video), **artifact["data"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
