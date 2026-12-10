import json
import os
import re
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Protocol
from urllib.parse import urlencode, urlsplit

from pydantic import AwareDatetime, TypeAdapter

from .http import request, request_json
from ..core.runtime import PermanentFailure


class Publisher(Protocol):
    channel: str

    def publish(self, file: Path, title: str, description: str, publish_at: str | None, digest: str) -> str: ...


class MockPublisher:
    channel = "mock"

    def publish(self, file, title, description, publish_at, digest):
        return "mock-" + digest[:16]


class GoogleOAuth:
    def __init__(self, prefix):
        self.variables = {name: os.getenv(f"{prefix}_{name.upper()}", "")
                          for name in ("client_id", "client_secret", "refresh_token")}

    def token(self):
        if not all(self.variables.values()):
            raise PermanentFailure("Google OAuth credentials required")
        data = urlencode({**self.variables, "grant_type": "refresh_token"}).encode("ascii")
        raw, _ = request("https://oauth2.googleapis.com/token", data,
                         {"Content-Type": "application/x-www-form-urlencoded"})
        return json.loads(raw)["access_token"]


class YouTubePublisher:
    channel = "youtube"

    def __init__(self, allow_schedule=False):
        self.allow_schedule = allow_schedule
        self.oauth = GoogleOAuth("NEXUS_YOUTUBE")

    def validate(self, publish_at):
        if not all(self.oauth.variables.values()):
            raise PermanentFailure("Google OAuth credentials required")
        if publish_at:
            if not self.allow_schedule:
                raise PermanentFailure("YouTube scheduling is disabled")
            if TypeAdapter(AwareDatetime).validate_python(publish_at) <= datetime.now(timezone.utc):
                raise PermanentFailure("Publication date must be in the future")

    def publish(self, file, title, description, publish_at, digest):
        self.validate_upload(file, title, description, publish_at)
        status = {"privacyStatus": "private"}
        if publish_at:
            status["publishAt"] = publish_at
        size = file.stat().st_size
        auth = {"Authorization": f"Bearer {self.oauth.token()}"}
        metadata = {"snippet": {"title": title, "description": description, "categoryId": "27"},
                    "status": status}
        _, response = request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet%2Cstatus",
                              json.dumps(metadata).encode(), {**auth, "Content-Type": "application/json",
                              "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
        location = urlsplit(response["Location"])
        if location.scheme != "https" or location.netloc not in {"www.googleapis.com", "youtube.googleapis.com"}:
            raise PermanentFailure("Invalid Google upload session")
        with file.open("rb") as video:
            result, _ = request(location.geturl(), video, {**auth, "Content-Type": "video/mp4",
                                "Content-Length": str(size), "Content-Range": f"bytes 0-{size-1}/{size}"},
                                timeout=45, method="PUT")
        return json.loads(result)["id"]

    def validate_upload(self, file, title, description, publish_at):
        self.validate(publish_at)
        if not 1 <= len(title.strip()) <= 100 or any(ch in title + description for ch in "<>"):
            raise PermanentFailure("Invalid YouTube title or description")
        if len(description.encode("utf-8")) > 5000:
            raise PermanentFailure("YouTube description exceeds 5,000 bytes")
        if file.suffix.lower() != ".mp4" or not 0 < file.stat().st_size <= 100 * 1024 * 1024:
            raise PermanentFailure("Invalid local MP4 size")


class YouTubeAnalytics:
    def __init__(self):
        self.oauth = GoogleOAuth("NEXUS_YOUTUBE_ANALYTICS")

    def first_seven_complete_days(self, video_id, published_date):
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise ValueError("Invalid YouTube video identifier")
        start = published_date + timedelta(days=1)
        end = start + timedelta(days=6)
        latest_pacific_close = datetime.combine(end + timedelta(days=1), time(8), tzinfo=timezone.utc)
        if latest_pacific_close > datetime.now(timezone.utc):
            raise ValueError("Window must be complete")
        query = urlencode({"ids": "channel==MINE", "startDate": start.isoformat(), "endDate": end.isoformat(),
                           "dimensions": "day", "metrics": "views,averageViewDuration", "filters": f"video=={video_id}"})
        report = request_json("https://youtubeanalytics.googleapis.com/v2/reports?" + query,
                              headers={"Authorization": f"Bearer {self.oauth.token()}"})
        rows = report.get("rows", [])
        expected = {(start + timedelta(days=index)).isoformat() for index in range(7)}
        names = [column["name"] for column in report.get("columnHeaders", [])]
        if names != ["day", "views", "averageViewDuration"] or len(rows) != 7 or {row[0] for row in rows} != expected:
            raise ValueError("Complete Analytics report unavailable")
        views = sum(row[1] for row in rows)
        duration = sum(row[1] * row[2] for row in rows) / views if views else 0
        return {"views": views, "average_view_seconds": round(duration, 2)}

