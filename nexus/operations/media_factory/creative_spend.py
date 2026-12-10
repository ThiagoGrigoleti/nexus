"""Audiovisual authorizations and reconciliation stay separate from text charges."""
from decimal import Decimal
import hashlib
import json
import os
import time
from pathlib import Path

from pydantic import Field

from ...core.contracts import Record
from ...core.storage import BudgetExceeded, Conflict, dump, period, uid
from ...integrations.higgsfield import HiggsfieldProvider


class ModelQuote(Record):
    id: str
    path: str
    resolution: str
    durations: list[int] = Field(min_length=1)
    ceiling_per_second_micro_usd: int = Field(gt=0)
    pricing_source: str
    scene_ceiling_micro_usd: int = Field(gt=0)
    rights_url: str = ""
    rights_credit: str = ""


class SpendRequest(Record):
    run_id: str
    scene: int = Field(ge=0, le=2)
    model: str
    prompt: str = Field(min_length=15, max_length=1000)
    seconds: int = Field(ge=1, le=30)


class SpendApproval(Record):
    actor: str = Field(min_length=2, max_length=100, pattern=r"\S")
    ceiling_micro_usd: int = Field(gt=0)


class CreativeSpend:
    def __init__(self, app):
        self.app = app
        self.db = app.store
        config = os.getenv("NEXUS_HIGGSFIELD_CATALOG")
        self.catalog = {}
        if config:
            for row in json.loads(Path(config).read_text(encoding="utf-8")):
                model = ModelQuote.model_validate(row)
                self.catalog[model.id] = model
        self.month_limit = self._cap("NEXUS_AV_MONTHLY_USD")
        self.run_limit = self._cap("NEXUS_AV_VIDEO_USD")

    @staticmethod
    def _cap(name):
        value = Decimal(os.getenv(name, "0"))
        if not value.is_finite() or not 0 <= value <= 1000:
            raise ValueError("Invalid audiovisual ceiling")
        return int(value * 1_000_000)

    def summary(self):
        with self.db.connect() as db:
            rows = [dict(row) for row in db.execute(
                """SELECT id,run_id,scene,model,ceiling,state,approver,request_id,sha256
                   FROM creative_spend ORDER BY created DESC LIMIT 100""")]
        return {"models": [model.model_dump() for model in self.catalog.values()], "orders": rows,
                "monthly_micro_usd": self.month_limit, "video_micro_usd": self.run_limit,
                "credentials_configured": bool(os.getenv("NEXUS_HIGGSFIELD_API_KEY"))}

    def quote(self, request):
        model = self.catalog[request.model]
        if request.seconds not in model.durations:
            raise Conflict("Duration outside the reviewed model configuration")
        ceiling = model.ceiling_per_second_micro_usd * request.seconds
        if ceiling > model.scene_ceiling_micro_usd:
            raise BudgetExceeded("Scene ceiling exceeded")
        identifier = uid()
        payload = {"prompt": request.prompt, "duration": request.seconds, "resolution": model.resolution,
                   "aspect_ratio": "9:16", "generate_audio": False}
        with self.db.connect(True) as db:
            run = self.db._run(db, request.run_id)
            if run["workflow"] != "creative_short" or json.loads(run["input"])["preset"] == "economy":
                raise Conflict("Paid assets require Balanced or Cinematic")
            if db.execute("SELECT 1 FROM creative_spend WHERE run_id=? AND scene=?", (request.run_id, request.scene)).fetchone():
                raise Conflict("This scene already has a tracked premium quote")
            db.execute("""INSERT INTO creative_spend(id,run_id,scene,model,payload,ceiling,created,state)
                          VALUES (?,?,?,?,?,?,?,'quoted')""",
                       (identifier, request.run_id, request.scene, request.model,
                        dump({"path": model.path, "body": payload}), ceiling, time.time()))
        return {"id": identifier, "ceiling_micro_usd": ceiling, "pricing_source": model.pricing_source}

    def approve(self, identifier, approval):
        with self.db.connect(True) as db:
            row = self._record(db, identifier)
            if row["state"] != "quoted" or row["ceiling"] != approval.ceiling_micro_usd:
                raise Conflict("The authorization must match the current quote")
            if time.time() - row["created"] > 3600:
                raise Conflict("Quote expired")
            limits = [("period", period(), self.month_limit), ("run_id", row["run_id"], self.run_limit)]
            for scope, value, limit in limits:
                committed = db.execute(f"""SELECT COALESCE(SUM(ceiling),0) FROM creative_spend WHERE {scope}=?
                                AND state IN ('approved','submitting','submitted','completed','remote_failed')""", (value,)).fetchone()[0]
                if committed + row["ceiling"] > limit:
                    raise BudgetExceeded("Audiovisual ceiling exceeded")
            db.execute("UPDATE creative_spend SET state='approved',period=?,approver=? WHERE id=?",
                       (period(), approval.actor.strip(), identifier))

    def ready_media(self, run_id):
        from .creative_contracts import Candidate, MediaUse

        with self.db.connect() as db:
            rows = db.execute("SELECT * FROM creative_spend WHERE run_id=? AND state='completed'", (run_id,)).fetchall()
        for row in rows:
            model = self.catalog.get(row["model"])
            if not model or not model.rights_url.startswith("https://") or not model.rights_credit.strip():
                continue
            path = self.app.safe_path(row["artifact"])
            if not path.is_file():
                continue
            with path.open("rb") as media:
                if hashlib.file_digest(media, "sha256").hexdigest() != row["sha256"]:
                    continue
            candidate = Candidate(id=row["id"], provider="higgsfield", title=model.id, terms=[], kind="video",
                                  origin="https://open.higgsfield.ai/", author="NEXUS / Open Higgsfield",
                                  license="Uso revisado para o projeto", rights_url=model.rights_url,
                                  attribution=model.rights_credit, reviewed=True, caption="ILUSTRAÇÃO SINTÉTICA",
                                  context="Plano aprovado como ilustração; não é registro documental.",
                                  cost_micro_usd=row["ceiling"])
            yield MediaUse(scene=row["scene"], candidate=candidate, artifact=f"premium_{row['scene']}",
                           sha256=row["sha256"], match_terms=["direção aprovada por cena"]), path

    @staticmethod
    def _record(db, identifier):
        row = db.execute("SELECT * FROM creative_spend WHERE id=?", (identifier,)).fetchone()
        if not row:
            raise KeyError(identifier)
        return row

    def execute(self, identifier, provider=None, timeout=120):
        provider = provider or HiggsfieldProvider()
        with self.db.connect(True) as db:
            row = self._record(db, identifier)
            if row["state"] == "completed":
                return row["artifact"]
            if row["state"] not in {"approved", "submitted"}:
                raise Conflict("Pending submissions without a job ID require operator reconciliation")
            if row["state"] == "approved":
                if row["period"] != period() or time.time() - row["created"] > 3600:
                    raise Conflict("Quote expired")
                kill = db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0]
                if kill:
                    raise Conflict("The emergency stop is active")
                if not provider.key or not provider.download_hosts or os.getenv("NEXUS_ENABLE_PAID_VIDEO") != "1":
                    raise Conflict("Paid dispatch needs explicit enablement, credentials and approved output CDN")
                payload = json.loads(row["payload"])
                model = self.catalog.get(row["model"])
                if not model or model.path != payload["path"] or model.resolution != payload["body"]["resolution"] or (
                        model.ceiling_per_second_micro_usd * payload["body"]["duration"] != row["ceiling"]
                        or row["ceiling"] > min(model.scene_ceiling_micro_usd, self.month_limit, self.run_limit)):
                    raise Conflict("Approved quote no longer matches the current catalog or limits")
                db.execute("UPDATE creative_spend SET state='submitting' WHERE id=?", (identifier,))
        job = row["request_id"]
        if job is None:
            job = provider.submit(payload["path"], payload["body"])
            with self.db.connect(True) as db:
                db.execute("UPDATE creative_spend SET request_id=?,state='submitted' WHERE id=?", (job, identifier))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = provider.status(job)
            if response["status"] == "completed":
                data = provider.download(response)
                directory = self.app.safe_path(f"premium/{identifier}")
                directory.mkdir(parents=True, exist_ok=True)
                output = directory / "synthetic-video.mp4"
                temporary = directory / (uid() + ".tmp")
                temporary.write_bytes(data)
                temporary.replace(output)
                local = output.relative_to(self.db.root).as_posix()
                with self.db.connect(True) as db:
                    db.execute("""UPDATE creative_spend SET artifact=?,sha256=?,state='completed'
                                  WHERE id=?""", (local, hashlib.sha256(data).hexdigest(), identifier))
                return local
            if response["status"] in {"failed", "nsfw", "canceled"}:
                with self.db.connect(True) as db:
                    db.execute("UPDATE creative_spend SET state='remote_failed' WHERE id=?", (identifier,))
                raise Conflict("Remote generation reached a terminal failure")
            time.sleep(2)
        raise TimeoutError("Resume the same submitted request later")

