import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pydantic import TypeAdapter

from ..core.storage import Conflict, dump
from ..operations.media_factory.commerce import ProductHunter, from_caju
from ..operations.media_factory.workflow import fingerprint
from .muse_contracts import (
    Brief, CajuImport, Composition, Digest, ExternalResult, Feedback, Identifier, JobIdentity,
    MediaName, Quota, Review,
)
from .muse_transport import MAX_MEDIA, FilesystemTransport, GoogleDriveTransport, atomic_copy, read_json

FORMATS = {
    ".mp4": ("video", "mov", {"h264", "hevc", "av1", "mpeg4"}),
    ".png": ("image", "png_pipe", {"png"}),
    ".jpg": ("image", "jpeg_pipe", {"mjpeg"}),
    ".jpeg": ("image", "jpeg_pipe", {"mjpeg"}),
    ".webp": ("image", "webp_pipe", {"webp"}),
    ".wav": ("audio", "wav", {"pcm_s16le", "pcm_s24le", "pcm_f32le"}),
    ".mp3": ("audio", "mp3", {"mp3"}),
}
ID = TypeAdapter(Identifier)
SHA = TypeAdapter(Digest)
NAME = TypeAdapter(MediaName)
TERMINAL = {"completed", "failed", "expired"}


class MissingMedia(ValueError):
    pass


def media_input(path):
    extension = path.suffix.lower()
    options = ["-protocol_whitelist", "file", "-f", FORMATS[extension][1]]
    if extension == ".mp4":
        options += ["-enable_drefs", "0"]
    return [*options, "-i", str(path)]


def inspect_media(path):
    if not 0 < path.stat().st_size <= MAX_MEDIA:
        raise ValueError("Invalid media size")
    kind, _, codecs = FORMATS[path.suffix.lower()]
    command = ["ffprobe", "-v", "error", "-max_alloc", "134217728", *media_input(path),
               "-show_entries", "stream=codec_type,codec_name,width,height:format=duration", "-of", "json"]
    try:
        process = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=12, check=True)
        metadata = json.loads(process.stdout)
        streams = metadata["streams"]
        target = "audio" if kind == "audio" else "video"
        stream, = [item for item in streams if item.get("codec_type") == target]
        if stream.get("codec_name") not in codecs:
            raise ValueError("Unexpected codec")
        if target == "video" and not all(16 <= stream.get(axis, 0) <= 4096 for axis in ("width", "height")):
            raise ValueError("Unsupported image dimensions")
        duration = None if kind == "image" else float(metadata["format"]["duration"])
        if (kind == "video" and not 7 <= duration <= 13) or (kind == "audio" and not 1 <= duration <= 600):
            raise ValueError("Unexpected media duration")
        if kind in {"image", "video"}:
            frames = ["-frames:v", "1"] if kind == "image" else ["-t", "13"]
            decode = ["ffmpeg", "-v", "error", "-xerror", "-max_alloc", "134217728",
                      *media_input(path), "-map", "0:v:0", "-an", *frames, "-f", "null", "-"]
            subprocess.run(decode, stdin=subprocess.DEVNULL, capture_output=True, timeout=25, check=True)
        return kind, duration
    except (subprocess.SubprocessError, KeyError, ValueError, TypeError) as error:
        raise ValueError("Invalid media format, dimensions or duration") from error


class MuseProvider:
    def __init__(self, store, transport=None):
        self.store = store
        self.media = store.root / "muse-local" / "media"
        drive = os.getenv("NEXUS_MUSE_DRIVE_DIR")
        self.transport = transport or (GoogleDriveTransport(Path(drive)) if drive
                                       else FilesystemTransport(store.root / "muse-exchange"))

    def _asset_path(self, digest, extension):
        path = self.media / f"{digest}{extension}"
        if path.resolve() != path:
            raise ValueError("Unsafe local media path")
        return path

    def asset(self, digest):
        with self.store.connect() as db:
            row = db.execute("SELECT * FROM muse_assets WHERE digest=?", (SHA.validate_python(digest),)).fetchone()
        if row is None:
            raise KeyError(digest)
        path = self._asset_path(digest, row["extension"])
        if not path.is_file() or path.stat().st_size > MAX_MEDIA or fingerprint(path) != digest:
            raise ValueError("Local media is missing or has changed")
        return path, dict(row)

    def stage(self, source, name, expected=None):
        name = NAME.validate_python(name)
        suffix = Path(name).suffix
        if source.is_symlink() or not source.is_file() or source.stat().st_size > MAX_MEDIA:
            raise ValueError("Media must be a bounded regular file")
        if self.media.resolve() != self.media:
            raise ValueError("Unsafe media directory")
        self.media.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="ingest-", dir=self.media) as folder:
            copy = Path(folder) / ("candidate" + suffix)
            atomic_copy(copy, source=source)
            digest = fingerprint(copy)
            if expected and digest != expected:
                raise ValueError("Media checksum mismatch")
            try:
                _, existing = self.asset(digest)
            except (KeyError, ValueError):
                existing = None
            if existing:
                if FORMATS[existing["extension"]][1] != FORMATS[suffix][1]:
                    raise ValueError("Media format conflicts with existing asset")
                return existing
            kind, duration = inspect_media(copy)
            with self.store.connect(True) as db:
                row = db.execute("SELECT * FROM muse_assets WHERE digest=?", (digest,)).fetchone()
                extension = row["extension"] if row else suffix
                if FORMATS[extension][0] != kind:
                    raise ValueError("Media kind conflicts with existing asset")
                os.replace(copy, self._asset_path(digest, extension))
                db.execute("INSERT OR IGNORE INTO muse_assets VALUES (?,?,?,?)",
                           (digest, extension, kind, duration))
            return {"digest": digest, "extension": extension, "kind": kind, "duration": duration}

    def _raw(self, job_id):
        with self.store.connect() as db:
            row = db.execute("SELECT * FROM muse_jobs WHERE id=?", (ID.validate_python(job_id),)).fetchone()
        if row is None:
            raise KeyError(job_id)
        return dict(row)

    def job(self, job_id):
        row = self._raw(job_id)
        for key in ("brief", "result", "review"):
            row[key] = json.loads(row[key]) if row[key] else None
        if row["run_id"]:
            run = self.store.detail(row["run_id"])
            row["creative"] = {"state": run["state"], "artifacts": run["artifacts"]}
        return row

    def status(self):
        with self.store.connect() as db:
            jobs = db.execute("SELECT id FROM muse_jobs ORDER BY rowid DESC").fetchall()
            imports = db.execute("SELECT digest FROM muse_imports ORDER BY rowid DESC").fetchall()
        quota = self.store.recall("media_factory", "semantic")
        quota = next((row["value"] for row in quota if row["key"] == "muse:quota"), None)
        root = self.transport.root
        return {"transport": self.transport.kind, "directory_ready": root.is_dir(),
                "sync_verified": None, "quota": quota, "reported_allowance": 1_000_000_000,
                "jobs": [self.job(row["id"]) for row in jobs],
                "imports": [self.imported(row["digest"]) for row in imports]}

    def _project(self, brief):
        self.transport.prepare()
        job_id = brief.job_id
        for reference in brief.references:
            if reference.sha256:
                path, media = self.asset(reference.sha256)
                destination = self.transport.path("inbox", job_id, "references", reference.name)
                if media["kind"] != "image" or FORMATS[destination.suffix][1] != FORMATS[path.suffix][1]:
                    raise ValueError("Reference type differs from the imported image")
                atomic_copy(destination, source=path)
        self.transport.write("inbox", job_id, "brief.json", brief.model_dump(mode="json"))

    def export(self, brief):
        raw = dump(brief.model_dump(mode="json"))
        if brief.revision_of:
            parent = self.job(brief.revision_of)
            if any(parent["brief"][key] != getattr(brief, key) for key in ("operation_id", "campaign_id")):
                raise Conflict("Revision must belong to the same operation and campaign")
            if brief.job_id == brief.revision_of:
                raise ValueError("Revision requires a new job ID")
        with self.store.connect(True) as db:
            row = db.execute("SELECT brief,state FROM muse_jobs WHERE id=?", (brief.job_id,)).fetchone()
            if row and row["brief"] != raw:
                raise Conflict("Job ID already belongs to another brief")
            if row and row["state"] != "pending":
                return brief.job_id
            if brief.deadline.timestamp() <= time.time():
                raise ValueError("Brief deadline must be in the future")
            db.execute("INSERT OR IGNORE INTO muse_jobs(id,brief) VALUES (?,?)", (brief.job_id, raw))
        # If transport fails, the next poll can project the same immutable brief again.
        if not self.transport.path("inbox", brief.job_id, "brief.json").is_file():
            self._project(brief)
        return brief.job_id

    def _receive(self, brief, path):
        result = ExternalResult.model_validate(read_json(path))
        for key in JobIdentity.model_fields:
            if getattr(brief, key) != getattr(result, key):
                raise ValueError("Result identity differs from brief")
        if result.status == "completed":
            expected = {item.artifact_id: item.kind for item in brief.artifacts_expected}
            actual = {item.artifact_id: item.kind for item in result.artifacts}
            if actual != expected or len({item.name.casefold() for item in result.artifacts}) != len(actual):
                raise ValueError("Result artifacts differ from requested IDs, types or unique names")
            missing = []
            for item in result.artifacts:
                media_path = self.transport.path("outbox", brief.job_id, item.name)
                if media_path.is_file():
                    media = self.stage(media_path, item.name, item.sha256)
                else:
                    try:
                        _, media = self.asset(item.sha256)
                    except KeyError:
                        missing.append(item.name)
                        continue
                if (media["kind"] != item.kind
                    or FORMATS[Path(item.name).suffix][1] != FORMATS[media["extension"]][1]):
                    raise ValueError("Result media kind mismatch")
            if missing:
                raise MissingMedia("Importe os arquivos: " + ", ".join(missing))
        return result

    def _archive(self, row):
        self.transport.write("archive", row["id"], "brief.json", row["brief"])
        if row["result"]:
            self.transport.write("archive", row["id"], "result.json", row["result"])
        self.transport.path("inbox", row["id"], "brief.json").unlink(missing_ok=True)
        self.transport.path("processing", row["id"], "brief.json").unlink(missing_ok=True)
        self.transport.write("archive", row["id"], "status.json", {"status": row["state"], "error": row["error"]})

    def _poll_job(self, row):
        if row["state"] in TERMINAL:
            if not self.transport.path("archive", row["id"], "status.json").is_file():
                self._archive(row)
            return
        brief = Brief.model_validate(row["brief"])
        now = time.time()
        state, result, error, attempts, retry_at = row["state"], None, row["error"], row["attempts"], row["retry_at"]
        path = self.transport.path("outbox", brief.job_id, "result.json")
        if brief.deadline.timestamp() <= now:
            state, error = "expired", "Prazo encerrado"
        elif now < retry_at:
            return
        elif path.is_file():
            try:
                result = self._receive(brief, path)
                state, error = result.status, None
            except MissingMedia as exc:
                state, error = "processing", str(exc)[:300]
            except (ValueError, OSError):
                attempts += 1
                error = "Resultado ou mídia inválida"
                state = "failed" if attempts >= brief.limits.ingest_attempts else "processing"
                retry_at = now + min(60, 5 * 2 ** (attempts - 1))
        elif self.transport.path("processing", brief.job_id, "brief.json").is_file():
            state = "processing"
        elif state == "pending" and not self.transport.path("inbox", brief.job_id, "brief.json").is_file():
            try:
                self._project(brief)
            except (ValueError, KeyError, OSError):
                attempts += 1
                error = "Falha ao exportar referências ou gravar o brief"
                state = "failed" if attempts >= brief.limits.ingest_attempts else "pending"
                retry_at = now + min(60, 5 * 2 ** (attempts - 1))
        if (state, attempts, error) == (row["state"], row["attempts"], row["error"]):
            return
        with self.store.connect(True) as db:
            changed = db.execute("""UPDATE muse_jobs SET state=?,result=?,attempts=?,retry_at=?,error=?
                                  WHERE id=? AND attempts=? AND state=? AND retry_at=?""",
                                 (state, dump(result.model_dump(mode="json")) if result else None, attempts,
                                  retry_at, error, row["id"], row["attempts"], row["state"], row["retry_at"])).rowcount
        if changed and state in TERMINAL:
            self._archive(self.job(brief.job_id))

    def poll(self, job_id=None):
        self.transport.prepare()
        if job_id:
            ids = [job_id]
        else:
            with self.store.connect() as db:
                ids = [row["id"] for row in db.execute("SELECT id FROM muse_jobs ORDER BY rowid")]
        jobs = []
        for identifier in ids:
            row = self.job(identifier)
            try:
                self._poll_job(row)
            except (OSError, ValueError):
                jobs.append(row | {"transport_error": "Falha ao ler ou gravar no transporte"})
            else:
                jobs.append(self.job(identifier))
        return jobs

    def submit_result(self, result):
        row = self.job(result.job_id)
        payload = result.model_dump(mode="json")
        if row["result"] == payload:
            return row
        if row["state"] in TERMINAL:
            raise Conflict("Job is already closed")
        if any(getattr(result, key) != row["brief"][key] for key in JobIdentity.model_fields):
            raise ValueError("Result identity differs from brief")
        for item in result.artifacts:
            self.asset(item.sha256)
        self.transport.write("outbox", result.job_id, "result.json", payload)
        return self.poll(result.job_id)[0]

    def feedback(self, feedback):
        row = self.job(feedback.job_id)
        if row["state"] not in TERMINAL or any(
            row["brief"][key] != getattr(feedback, key) for key in JobIdentity.model_fields
        ):
            raise Conflict("Feedback requires a closed job with matching identity")
        if feedback.decision == "revision_requested":
            revision = feedback.revision_job_id
            brief = Brief.model_validate(row["brief"])
            try:
                existing = self.job(revision)
            except KeyError:
                existing = None
            deadline = (Brief.model_validate(existing["brief"]).deadline if existing
                        else datetime.now(timezone.utc) + timedelta(days=2))
            updated = brief.model_copy(update={"job_id": revision, "revision_of": brief.job_id, "deadline": deadline,
                                               "requirements": [*brief.requirements, feedback.notes]})
            self.export(Brief.model_validate(updated.model_dump()))
        payload = feedback.model_dump(mode="json")
        digest = hashlib.sha256(dump(payload).encode()).hexdigest()
        self.transport.write("feedback", feedback.job_id, f"{digest}.json", payload)
        return payload

    def review(self, job_id, review):
        for license in review.licenses:
            self.asset(license.sha256)
        with self.store.connect(True) as db:
            row = db.execute("SELECT state,run_id,review FROM muse_jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(job_id)
            if row["state"] != "completed":
                raise Conflict("Review requires a completed job")
            data = dump(review.model_dump(mode="json"))
            if row["run_id"] and row["review"] not in (None, data):
                raise Conflict("Review is already bound to a render")
            db.execute("UPDATE muse_jobs SET review=? WHERE id=?", (data, job_id))

    def quota(self, quota: Quota):
        if quota.checked_at.timestamp() > time.time() or not any(
            value is not None for value in (quota.remaining_tokens, quota.percent_used)
        ):
            raise ValueError("Quota requires a dated account observation")
        self.store.remember("media_factory", "semantic", "muse:quota", quota.model_dump(mode="json"))

    def import_caju(self, document: CajuImport):
        raw = document.model_dump(mode="json")
        if any(not isinstance(row.get("produto"), str) for row in raw["oportunidades"]):
            raise ValueError("Cada oportunidade Caju requer o nome do produto")
        ranking = ProductHunter().rank([from_caju(row) for row in raw["oportunidades"]])
        data = dump({"original": raw, "ranking": ranking})
        paths = raw["demo_gerada_nesta_entrega"].get("arquivos", [])
        if not isinstance(paths, list) or len(paths) > 50 or any(not isinstance(p, str) or len(p) > 500 for p in paths):
            raise ValueError("Invalid Caju asset references")
        digest = hashlib.sha256(dump(raw).encode()).hexdigest()
        with self.store.connect(True) as db:
            db.execute("INSERT OR IGNORE INTO muse_imports(digest,document) VALUES (?,?)", (digest, data))
        return self.imported(digest)

    def imported(self, digest):
        with self.store.connect() as db:
            row = db.execute("SELECT * FROM muse_imports WHERE digest=?", (SHA.validate_python(digest),)).fetchone()
        if row is None:
            raise KeyError(digest)
        data = json.loads(row["document"])
        original = data["original"]
        for source in original["fontes"]:
            note = str(source.get("nota", "")).lower()
            source["classification"] = ("fixture" if source.get("fixture") is True else "estimate"
                                        if "estimativ" in note else "unverified")
        attached = json.loads(row["attachments"])
        assets = []
        for reference in original["demo_gerada_nesta_entrega"].get("arquivos", []):
            checksum = attached.get(reference)
            available = False
            if checksum:
                try:
                    self.asset(checksum)
                    available = True
                except (ValueError, KeyError, OSError):
                    pass
            assets.append({"reference": reference, "sha256": checksum, "available": available,
                           "request": None if available else "Importe a mídia local e associe o SHA-256",
                           "licensing": "internal_only", "classification": "fixture"})
        return {"digest": digest, "assets": assets, **data}

    def attach(self, import_id, reference, digest):
        path, _ = self.asset(digest)
        if FORMATS.get(Path(reference).suffix.lower()) != FORMATS[path.suffix]:
            raise ValueError("Attachment format differs from Caju reference")
        document = self.imported(import_id)
        if reference not in {item["reference"] for item in document["assets"]}:
            raise KeyError(reference)
        with self.store.connect(True) as db:
            row = db.execute("SELECT attachments FROM muse_imports WHERE digest=?", (import_id,)).fetchone()
            items = json.loads(row["attachments"])
            if reference in items and items[reference] != digest:
                raise Conflict("Reference already associated with another checksum")
            items[reference] = digest
            db.execute("UPDATE muse_imports SET attachments=? WHERE digest=?", (dump(items), import_id))
        return self.imported(import_id)

    def _composition_clips(self, row, ids):
        if row["state"] != "completed":
            raise Conflict("Composition requires a completed Muse job")
        result = {media["artifact_id"]: media for media in row["result"]["artifacts"]}
        if any(clip not in result or result[clip]["kind"] != "video" for clip in ids):
            raise ValueError("Composition requires video artifacts from this job")
        clips = [result[clip] for clip in ids]
        if len({item["sha256"] for item in clips}) != len(clips):
            raise ValueError("Composition requires distinct clips")
        return clips

    def composition(self, plan: Composition):
        row = self.job(plan.job_id)
        clips = self._composition_clips(row, plan.clips)
        if len(plan.claims) > len(plan.clips) - 2:
            raise ValueError("Each verified claim needs a separate middle clip")
        photo, photo_info = self.asset(plan.product_image)
        track, track_info = self.asset(plan.soundtrack)
        if photo_info["kind"] != "image" or track_info["kind"] != "audio":
            raise ValueError("Composition requires a product image and soundtrack")
        if plan.product_image not in {ref["sha256"] for ref in row["brief"]["references"] if ref["kind"] == "product"}:
            raise ValueError("Product image must match the shared brief reference")
        hashes = {plan.product_image, plan.soundtrack, *(item["sha256"] for item in clips)}
        review = row["review"]
        licensed = {item["sha256"] for item in review["licenses"]} if review else set()
        if plan.soundtrack not in licensed:
            raise Conflict("Soundtrack requires a license record, including for previews")
        with self.store.connect() as db:
            imports = db.execute("SELECT attachments FROM muse_imports").fetchall()
        internal = {checksum for item in imports for checksum in json.loads(item["attachments"]).values()}
        if not plan.preview and (
            not hashes <= licensed or any(item["licensing"] == "internal_only" for item in clips)
            or bool(hashes & internal)
        ):
            raise Conflict("Commercial render blocked by pending or internal-only media rights")
        for claim in plan.claims:
            if not review or claim.verified_by != review["actor"] or claim.text.casefold() not in claim.excerpt.casefold():
                raise Conflict("Claims require an official excerpt and accountable editor approval")
            if re.search(r"comiss[aã]o|depoimento|antes\s*[/e]\s*depois", claim.text, re.I):
                raise ValueError("Commission, testimonials and before-and-after claims are excluded")
        return [self.asset(item["sha256"]) for item in clips], photo, track

    def enqueue(self, plan):
        self.composition(plan)
        return self._enqueue(plan, "muse_commercial")

    def editorial_composition(self, plan):
        row = self.job(plan.job_id)
        clips = self._composition_clips(row, [scene.clip for scene in plan.scenes])
        resolved = [(item, *self.asset(item["sha256"])) for item in clips]
        if not 15 <= sum(metadata["duration"] for _, _, metadata in resolved) <= 30:
            raise ValueError("Editorial preview must last 15–30 seconds")
        return resolved

    def enqueue_editorial(self, plan):
        self.editorial_composition(plan)
        return self._enqueue(plan, "muse_editorial")

    def _enqueue(self, plan, workflow):
        payload = plan.model_dump(mode="json")
        key = "muse:" + hashlib.sha256(dump(payload).encode()).hexdigest()
        with self.store.connect(True) as db:
            run = self.store.insert_run(db, "media_factory", workflow, payload, key)
            db.execute("UPDATE muse_jobs SET run_id=? WHERE id=?", (run, plan.job_id))
        return run
