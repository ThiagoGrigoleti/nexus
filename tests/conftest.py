import socket

import pytest

from nexus.app import Nexus


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for key in ("NEXUS_DATA", "NEXUS_MODEL_CONFIG", "NEXUS_TRUSTED_HOSTS"):
        monkeypatch.delenv(key, raising=False)
    for key, value in {"NEXUS_PUBLISH_MODE": "dry_run", "NEXUS_YOUTUBE_ENABLED": "0",
                       "NEXUS_LOCAL_MODELS": "0", "NEXUS_REMOTE_MODELS": "0",
                       "NEXUS_MONTHLY_USD": "15", "NEXUS_WORKERS": "1"}.items():
        monkeypatch.setenv(key, value)

    def guard(connect):
        def checked(sock, address):
            # The Windows asyncio event loop creates its internal socketpair on loopback.
            if isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"}:
                return connect(sock, address)
            raise AssertionError("External sockets are disabled for this suite")
        return checked

    monkeypatch.setattr(socket.socket, "connect", guard(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guard(socket.socket.connect_ex))


@pytest.fixture
def app(tmp_path):
    platform = Nexus(data=tmp_path / "confirmed-local")
    with platform.store.connect() as db:
        filename = db.execute("PRAGMA database_list").fetchone()["file"]
        assert platform.store.path.samefile(filename)
        assert platform.store.path.is_relative_to(tmp_path)
    return platform

