import hashlib
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from nexus.integrations.muse import MuseProvider
from nexus.integrations.muse_contracts import Brief, JobIdentity
from nexus.integrations.muse_transport import FilesystemTransport, GoogleDriveTransport


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/exchange-bridge-01/brief.json"
FIXTURE = ROOT / "data/muse-demo/fixtures/produto.png"
JOB = "bd-pilot-001"


@pytest.fixture
def brief():
    manifest = Brief.model_validate_json(MANIFEST.read_bytes())
    return manifest.model_copy(update={"deadline": datetime.now(timezone.utc) + timedelta(minutes=10)})


@pytest.mark.parametrize("scenario", ["valid", "wrong_hash", "unsafe_path", "unexpected_artifact"])
def test_exchange_bridge_import(app, brief, scenario):
    transport = FilesystemTransport(app.store.root / "bridge-test")
    muse = MuseProvider(app.store, transport)
    assert muse.export(brief) == JOB
    assert Brief.model_validate_json(transport.path("inbox", JOB, "brief.json").read_bytes()) == brief

    fixture = transport.path("outbox", JOB, "fixture.png")
    fixture.parent.mkdir()
    shutil.copyfile(FIXTURE, fixture)
    digest = hashlib.sha256(fixture.read_bytes()).hexdigest()
    artifact = {"artifact_id": "clipboard-reference", "kind": "image", "name": fixture.name,
                "sha256": digest, "licensing": "internal_only"}
    overrides = {
        "valid": {},
        "wrong_hash": {"sha256": "0" * 64},
        "unsafe_path": {"name": "../fixture.png"},
        "unexpected_artifact": {"artifact_id": "unrequested"},
    }
    identity = brief.model_dump(mode="json", include=set(JobIdentity.model_fields))
    transport.write("outbox", JOB, "result.json", identity | {
        "status": "completed", "artifacts": [artifact | overrides[scenario]],
    })
    result = muse.poll(JOB)[0]
    if scenario == "valid":
        assert result["state"] == "completed"
        assert muse.poll(JOB)[0] == result
        assert hashlib.sha256(muse.asset(digest)[0].read_bytes()).hexdigest() == digest
    else:
        assert (result["state"], result["attempts"], result["result"]) == ("processing", 1, None)
        with pytest.raises(KeyError):
            muse.asset(digest)
    with app.store.connect() as db:
        assert db.execute("SELECT count(*) FROM muse_assets").fetchone()[0] == (scenario == "valid")
        assert db.execute("SELECT count(*) FROM publications").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM runs").fetchone()[0] == 0


def test_exchange_bridge_recovers_interrupted_export(app, brief):
    transport = FilesystemTransport(app.store.root / "bridge-test")
    muse = MuseProvider(app.store, transport)
    with patch.object(muse, "_project", side_effect=OSError("interrupted projection")):
        with pytest.raises(OSError, match="interrupted projection"):
            muse.export(brief)
    assert not transport.path("inbox", JOB, "brief.json").exists()
    restarted = MuseProvider(app.store, transport)
    result = restarted.poll(JOB)[0]
    assert (result["state"], result["attempts"]) == ("pending", 0)
    assert transport.path("inbox", JOB, "brief.json").is_file()


def test_drive_uses_caju_inbox_and_outbox(app, brief, tmp_path):
    root = tmp_path / "exchange"
    root.mkdir()
    transport = GoogleDriveTransport(root)
    muse = MuseProvider(app.store, transport)
    assert muse.export(brief) == JOB
    assert (root / "inbox" / "caju" / JOB / "brief.json").is_file()
    assert transport.path("archive", JOB, "result.json") == root / "archive" / JOB / "result.json"
    assert transport.path("feedback", JOB, "feedback.json") == root / "feedback" / JOB / "feedback.json"
    identity = brief.model_dump(mode="json", include=set(JobIdentity.model_fields))
    transport.write("outbox", JOB, "result.json", identity | {"status": "failed", "notes": "Blocked"})
    assert (root / "outbox" / "caju" / JOB / "result.json").is_file()
    assert muse.poll(JOB)[0]["state"] == "failed"
    assert (root / "archive" / JOB / "result.json").is_file()
