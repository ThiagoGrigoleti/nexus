import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from ..core.contracts import Record
from ..operations.media_factory.commerce import Hunt, ProductHunter
from .muse_contracts import (
    Brief, CajuImport, Composition, Digest, EditorialComposition, ExternalResult, Feedback, Quota, Review, Text,
)
from .muse_transport import MAX_MEDIA


class Attachment(Record):
    reference: Text
    sha256: Digest


def router(provider):
    routes = APIRouter(prefix="/api/muse")

    @routes.get("")
    def status():
        return provider.status()

    @routes.post("/jobs", status_code=201)
    def export(body: Brief):
        return {"id": provider.export(body)}

    @routes.get("/jobs/{job_id}/brief")
    def brief(job_id: str):
        return provider.job(job_id)["brief"]

    @routes.post("/jobs/{job_id}/poll")
    def poll_job(job_id: str):
        return provider.poll(job_id)[0]

    @routes.post("/poll")
    def poll():
        return provider.poll()

    @routes.post("/results")
    def result(body: ExternalResult):
        return provider.submit_result(body)

    @routes.post("/feedback")
    def feedback(body: Feedback):
        return provider.feedback(body)

    @routes.post("/jobs/{job_id}/review")
    def review(job_id: str, body: Review):
        provider.review(job_id, body)
        return {"id": job_id}

    @routes.post("/quota")
    def quota(body: Quota):
        provider.quota(body)
        return {"recorded": True}

    @routes.post("/imports")
    def intake(body: CajuImport):
        return provider.import_caju(body)

    @routes.post("/imports/{digest}/assets")
    def attach(digest: Digest, body: Attachment):
        return provider.attach(digest, body.reference, body.sha256)

    @routes.post("/hunt")
    def hunt(body: Hunt):
        return ProductHunter().rank(body.opportunities)

    @routes.post("/render", status_code=202)
    def render(body: Composition):
        return {"id": provider.enqueue(body)}

    @routes.post("/render-editorial", status_code=202)
    def render_editorial(body: EditorialComposition):
        return {"id": provider.enqueue_editorial(body)}

    @routes.post("/media/{name}", status_code=201)
    async def upload(name: str, request: Request):
        with tempfile.TemporaryDirectory(prefix="nexus-muse-upload-") as directory:
            path = Path(directory) / "upload"
            size = 0
            with path.open("wb") as handle:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_MEDIA:
                        raise HTTPException(status_code=413, detail="Mídia excede 100 MiB")
                    handle.write(chunk)
            return await run_in_threadpool(provider.stage, path, name)

    @routes.get("/media/{digest}")
    def media(digest: Digest):
        path, _ = provider.asset(digest)
        return FileResponse(path)

    return routes
