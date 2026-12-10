import json
from datetime import datetime, timedelta, timezone

import pytest

from nexus.core.runtime import PermanentFailure
from nexus.integrations.youtube import YouTubePublisher


def test_youtube_upload_private_with_google_oauth_transport_mock(tmp_path, monkeypatch):
    for name in ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN"):
        monkeypatch.setenv("NEXUS_YOUTUBE_" + name, "fixture-" + name.lower())
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fixture")
    future = (datetime.now(timezone.utc) + timedelta(days=6)).isoformat()
    with pytest.raises(PermanentFailure):
        YouTubePublisher().validate(future)
    requests = []

    def transport(url, body, headers, timeout=12, method=None):
        requests.append((url, method))
        if url.endswith("/token"):
            assert b"grant_type=refresh_token" in body
            return b'{"access_token":"fixture-token"}', {}
        assert headers["Authorization"] == "Bearer fixture-token"
        if "uploadType=resumable" in url:
            payload = json.loads(body)
            assert payload["status"] == {"privacyStatus": "private", "publishAt": future}
            assert payload["snippet"]["title"] == "Fixture title"
            return b"", {"Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=fixture"}
        assert method == "PUT"
        assert headers["Content-Range"] == "bytes 0-6/7"
        assert body.read() == b"fixture"
        return b'{"id":"fixture-id"}', {}

    monkeypatch.setattr("nexus.integrations.youtube.request", transport)
    assert YouTubePublisher(allow_schedule=True).publish(video, "Fixture title", "Fixture", future, "digest") == "fixture-id"
    assert len(requests) == 3

