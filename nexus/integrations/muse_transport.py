import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Protocol

from ..core.storage import dump

MAX_JSON = 1_000_000
MAX_MEDIA = 100 * 1024 * 1024
FOLDERS = ("inbox", "processing", "outbox", "feedback", "archive")


class ExternalJobProvider(Protocol):
    def export(self, brief): ...
    def poll(self, job_id=None): ...
    def feedback(self, feedback): ...


def read_json(path):
    with path.open("rb") as handle:
        data = handle.read(MAX_JSON + 1)
    if len(data) > MAX_JSON:
        raise ValueError("JSON exceeds exchange limit")
    return json.loads(data.decode("utf-8-sig"))


def atomic_copy(destination, source=None, data=None, limit=MAX_MEDIA):
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".nexus-", suffix=".tmp", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            if source is None:
                output.write(data)
            else:
                with source.open("rb") as incoming:
                    if os.fstat(incoming.fileno()).st_size > limit:
                        raise ValueError("Exchange file exceeds size limit")
                    shutil.copyfileobj(incoming, output, 1024 * 1024)
                    if output.tell() > limit:
                        raise ValueError("Exchange file exceeds size limit")
        os.replace(name, destination)
    finally:
        Path(name).unlink(missing_ok=True)


class FilesystemTransport:
    kind = "filesystem"
    caju_folders = ()

    def __init__(self, root):
        if not root.is_absolute():
            raise ValueError("Exchange directory must be absolute")
        self.root = root.resolve()

    def path(self, folder, job_id, *parts):
        if folder not in FOLDERS:
            raise ValueError("Unknown exchange folder")
        for part in (job_id, *parts):
            if not part or part in {".", ".."} or any(ch in part for ch in "/\\:"):
                raise ValueError("Unsafe exchange path")
        base = self.root / folder
        if folder in self.caju_folders:
            base /= "caju"
        path = base.joinpath(job_id, *parts)
        if path.is_reserved() or path.resolve() != path:
            raise ValueError("Unsafe exchange path")
        return path

    def write(self, folder, job_id, name, payload):
        atomic_copy(self.path(folder, job_id, name), data=(dump(payload) + "\n").encode())

    def prepare(self):
        for folder in FOLDERS:
            self.path(folder, "nexus").parent.mkdir(parents=True, exist_ok=True)


class GoogleDriveTransport(FilesystemTransport):
    """Use the locally mirrored directory maintained by Google's OAuth desktop client."""

    kind = "google_drive_desktop"
    caju_folders = ("inbox", "outbox")

    def prepare(self):
        if not self.root.is_dir():
            raise ValueError("Configure an existing mirrored Google Drive folder")
        super().prepare()
