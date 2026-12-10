import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .app import PROJECT, Nexus
from .office_report import executive_report
from .federation_api import router as federation_router
from .core.contracts import Record
from .core.storage import BudgetExceeded, Conflict
from .integrations.muse_api import router as muse_router
from .operations.media_factory.editorial import ChannelProfile, Production
from .operations.media_factory.creative_contracts import Preset
from .operations.media_factory.creative_spend import SpendApproval, SpendRequest
from .operations.media_factory.autonomous_schedule import Schedule
from .operations.media_factory.autonomous import Language


class RunRequest(Record):
    operation: str
    workflow: str
    input: dict
    idempotency: str = Field(min_length=1, max_length=120)
    due_at: AwareDatetime | None = None


class Decision(Record):
    decision: Literal["approved", "rejected"]
    actor: str = Field(min_length=1, max_length=100, pattern=r"\S")
    generation: int = Field(ge=1)
    cursor: int = Field(ge=0)


class Control(Record):
    action: Literal["pause", "resume", "cancel", "rerun"]
    step: str | None = None


class Toggle(Record):
    active: bool

class AutonomousRequest(Record):
    language: Language = "pt-BR"
    key: str = Field(min_length=1, max_length=80)


class Batch(Record):
    items: list[Production] = Field(min_length=1, max_length=12)


class Routine(Record):
    interval_hours: int = Field(ge=8, le=168)
    enabled: bool


def create_api(platform=None, dashboard=None):
    nexus = platform or Nexus()
    db = nexus.store
    api = FastAPI(title="NEXUS", version="0.1.0", redoc_url=None)
    allowed = [name.strip() for name in os.getenv("NEXUS_TRUSTED_HOSTS", "127.0.0.1,localhost").split(",")]
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed)

    @api.middleware("http")
    async def browser_boundary(request: Request, call_next):
        if request.headers.get("authorization") and not request.url.path.startswith("/api/federation"):
            return JSONResponse({"detail": "Credential outside of scope"}, status_code=403)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            current = [f"{scheme}://{request.headers.get('host')}" for scheme in ("http", "https")]
            if origin and origin not in current:
                return JSONResponse({"detail": "Cross-origin mutation denied"}, status_code=403)
            content_type = request.headers.get("content-type", "").split(";")[0].lower()
            media_upload = request.method == "POST" and request.url.path.startswith("/api/muse/media/")
            if content_type != ("application/octet-stream" if media_upload else "application/json"):
                return JSONResponse({"detail": "JSON payload required"}, status_code=415)
        result = await call_next(request)
        result.headers["X-Content-Type-Options"] = "nosniff"
        return result

    @api.exception_handler(KeyError)
    async def missing(request, error):
        return JSONResponse({"detail": "Resource not found"}, status_code=404)

    @api.exception_handler(Conflict)
    @api.exception_handler(BudgetExceeded)
    async def conflict(request, error):
        return JSONResponse({"detail": str(error)}, status_code=409)

    @api.exception_handler(ValidationError)
    async def invalid(request, error):
        return JSONResponse({"detail": error.errors(include_context=False, include_input=False, include_url=False)},
                            status_code=422)

    @api.exception_handler(ValueError)
    async def invalid_value(request, error):
        return JSONResponse({"detail": str(error)}, status_code=422)

    api.include_router(federation_router(db))
    if nexus.muse:
        api.include_router(muse_router(nexus.muse))

    @api.get("/api/health")
    def health():
        with db.connect() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
        return {"status": "ok", "sqlite_schema": version}

    @api.get("/api/overview")
    def overview():
        return db.overview() | {"publisher": nexus.publisher.channel, "editorial_enabled": nexus.editorial is not None,
                                "autonomy_enabled": nexus.scheduler is not None}

    @api.get("/api/office/report")
    def office_report():
        return executive_report(db)

    @api.post("/api/runs", status_code=202)
    def enqueue(body: RunRequest):
        if body.workflow == "muse_commercial":
            raise HTTPException(status_code=422, detail="Use /api/muse/render")
        if body.workflow == "muse_editorial":
            raise HTTPException(status_code=422, detail="Use /api/muse/render-editorial")
        if body.workflow in {"intelligent_short", "creative_short", "creative_probe", "autonomous_short"}:
            raise HTTPException(status_code=422, detail="Use /api/production para selecionar um perfil cadastrado")
        return {"id": db.enqueue(body.operation, body.workflow, body.input, body.idempotency,
                                 body.due_at.timestamp() if body.due_at else None)}

    if nexus.editorial:
        @api.get("/api/autonomous")
        def autonomy_status():
            path = nexus.store.root / "model-benchmark.json"
            import json
            benchmark = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
            with db.connect() as connection:
                charged = connection.execute("""SELECT COUNT(*) FROM charges WHERE cost_basis='provider'
                                                AND provider='openrouter'""").fetchone()[0]
                warnings = [dict(row) for row in connection.execute(
                    "SELECT id,state,created FROM runs WHERE workflow='autonomous_short' AND state='failed' ORDER BY created DESC LIMIT 12")]
            return {"schedules": nexus.scheduler.overview(), "benchmark": benchmark, "alerts": warnings,
                    "remote_enabled": nexus.gateway.allow_remote,
                    "roles": {name: [target.model for target in targets] for name, targets in nexus.gateway.config.roles.items()},
                    "providers": {"openrouter_configured": bool(os.getenv("OPENROUTER_API_KEY")),
                                  "openrouter_verified_calls": charged,
                                  "voice_pt_configured": bool(os.getenv("NEXUS_PIPER_PT")),
                                  "voice_en_configured": bool(os.getenv("NEXUS_PIPER_EN")),
                                  "forced_alignment_configured": hasattr(nexus.transcriber, "model")},
                    "limit": 3}

        @api.post("/api/autonomous/{channel_id}")
        def set_schedule(channel_id: str, body: Schedule):
            nexus.scheduler.save(channel_id, body)
            return {"ok": True}

        @api.post("/api/autonomous/{channel_id}/enqueue", status_code=202)
        def enqueue_autonomous(channel_id: str, body: AutonomousRequest):
            return {"id": nexus.scheduler.enqueue(channel_id, body.language, body.key)}

        @api.get("/api/creative/{channel_id}")
        def creative(channel_id: str, preset: Preset = "economy"):
            profile = nexus.editorial.channel(channel_id)
            return {"style": nexus.creative.style(profile), "estimate": nexus.creative.estimate(preset)}

        @api.get("/api/audiovisual-spend")
        def audiovisual_spend():
            return nexus.creative_spend.summary()

        @api.post("/api/audiovisual-spend")
        def audiovisual_quote(body: SpendRequest):
            return nexus.creative_spend.quote(body)

        @api.post("/api/audiovisual-spend/{quote_id}/approval")
        def audiovisual_approval(quote_id: str, body: SpendApproval):
            nexus.creative_spend.approve(quote_id, body)
            return {"ok": True}

        @api.get("/api/channels")
        def channels():
            return nexus.editorial.channels()

        @api.post("/api/channels")
        def save_channel(body: ChannelProfile):
            nexus.editorial.save(body)
            return body

        @api.post("/api/production", status_code=202)
        def produce(body: Batch):
            return {"ids": nexus.editorial.enqueue_batch(body.items)}

        @api.get("/api/routines")
        def routines():
            return nexus.editorial.routines()

        @api.post("/api/routines/{channel_id}")
        def routine(channel_id: str, body: Routine):
            nexus.editorial.set_routine(channel_id, body.interval_hours * 3600, body.enabled)
            return {"ok": True}

        @api.get("/api/experiments")
        def experiments():
            return nexus.editorial.experiments()

    @api.get("/api/runs/{run_id}")
    def detail(run_id: str):
        return db.detail(run_id)

    @api.post("/api/runs/{run_id}/control")
    def control(run_id: str, body: Control):
        db.control(run_id, body.action, body.step)
        return {"ok": True}

    @api.post("/api/runs/{run_id}/approval")
    def approve(run_id: str, body: Decision):
        workflow = db.detail(run_id)["workflow"]
        db.approve(run_id, body.decision, body.actor.strip(), body.generation, body.cursor, nexus.publisher_for(workflow).channel)
        return {"ok": True}

    @api.post("/api/operations/{operation}/pause")
    def pause(operation: str, body: Toggle):
        db.set_paused(operation, body.active)
        return {"ok": True}

    @api.post("/api/kill-switch")
    def kill_switch(body: Toggle):
        db.set_kill_switch(body.active)
        return {"ok": True}

    @api.get("/api/runs/{run_id}/artifacts/{artifact_id}/{name}")
    def artifact(run_id: str, artifact_id: str, name: str):
        record = db.artifact(run_id, artifact_id)
        path = nexus.safe_path(record.files[name])
        if not path.is_file():
            raise HTTPException(status_code=404)
        media = {".mp4": "video/mp4", ".wav": "audio/wav", ".json": "application/json", ".jpg": "image/jpeg"}
        return FileResponse(path, media_type=media.get(path.suffix, "application/octet-stream"), filename=path.name,
                            content_disposition_type="inline" if path.suffix in media else "attachment")

    @api.get("/api/analytics")
    def analytics():
        if "media_factory" not in nexus.registry.operations:
            return []
        return [{"run_id": item["key"], **item["value"]["result"]}
                for item in db.recall("media_factory", "episodic")
                if "observation" in item["value"]["result"]]

    dist = Path(dashboard or PROJECT / "dashboard" / "dist")
    if (dist / "index.html").is_file():
        api.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @api.get("/", include_in_schema=False)
        def index():
            return FileResponse(dist / "index.html")

    return api

