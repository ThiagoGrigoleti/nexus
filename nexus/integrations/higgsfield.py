"""Open Higgsfield REST transport for manually approved production requests."""
import os
import re
from urllib.parse import urlsplit

from .http import request, request_json

BASE = "https://api.higgsfield.ai"
JOB = re.compile(r"^[a-zA-Z0-9-]{10,100}$")


class HiggsfieldProvider:
    def __init__(self):
        self.key = os.environ.get("NEXUS_HIGGSFIELD_API_KEY", "")
        self.download_hosts = {host.strip() for host in os.getenv("NEXUS_HIGGSFIELD_OUTPUT_HOSTS", "").split(",") if host.strip()}

    def _headers(self):
        if not self.key:
            raise ValueError("Open Higgsfield API credentials are unavailable")
        return {"Authorization": "Key " + self.key}

    def submit(self, path, payload):
        if not re.fullmatch(r"(?:[a-zA-Z0-9_.-]+/)+[a-zA-Z0-9_.-]+", path) or ".." in path:
            raise ValueError("Invalid documented model path")
        res = request_json(f"{BASE}/{path}", payload, headers=self._headers(), timeout=15)
        value = res["request_id"]
        if not isinstance(value, str) or not JOB.fullmatch(value):
            raise ValueError("The provider did not supply a usable job ID")
        return value

    def status(self, job_id):
        if not JOB.fullmatch(job_id):
            raise ValueError("Invalid request ID")
        return request_json(f"{BASE}/requests/{job_id}/status", headers=self._headers(), timeout=12)

    def download(self, status):
        url = status["video"]["url"]
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in self.download_hosts or not parts.path.startswith("/"):
            raise ValueError("Output CDN must be explicitly approved")
        data, _ = request(url, timeout=35, response_limit=100_000_000)
        if data[4:8] != b"ftyp":
            raise ValueError("Provider output is not an MP4")
        return data

