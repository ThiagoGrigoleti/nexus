import json
import time
from pathlib import Path

from .editorial import ChannelProfile
from ...core.storage import dump


class EditorialStore:
    def __init__(self, store, seeds: Path):
        self.store = store
        self.curated = json.loads(seeds.with_name("curated_demonstrations.json").read_text(encoding="utf-8"))
        profiles = [ChannelProfile.model_validate(data) for data in json.loads(seeds.read_text(encoding="utf-8"))]
        with store.connect(True) as db:
            db.executemany("INSERT OR IGNORE INTO channels VALUES (?,?,?)",
                           [(p.id, p.model_dump_json(), time.time()) for p in profiles])

    def channels(self):
        with self.store.connect() as db:
            return [json.loads(row["profile"]) for row in db.execute("SELECT profile FROM channels ORDER BY id")]

    def channel(self, channel_id):
        with self.store.connect() as db:
            row = db.execute("SELECT profile FROM channels WHERE id=?", (channel_id,)).fetchone()
        if not row:
            raise KeyError(channel_id)
        return ChannelProfile.model_validate_json(row["profile"])

    def save(self, profile):
        with self.store.connect(True) as db:
            db.execute("""INSERT INTO channels VALUES (?,?,?) ON CONFLICT(id)
                          DO UPDATE SET profile=excluded.profile,updated=excluded.updated""",
                       (profile.id, profile.model_dump_json(), time.time()))

    def enqueue(self, production):
        return self.enqueue_batch([production])[0]

    def enqueue_batch(self, items):
        with self.store.connect(True) as db:
            results = []
            for item in items:
                row = db.execute("SELECT profile FROM channels WHERE id=?", (item.channel,)).fetchone()
                if not row:
                    raise KeyError(item.channel)
                data = {"profile": json.loads(row["profile"]), "topic": item.topic.strip()}
                workflow = "creative_short" if item.preset is not None else "intelligent_short"
                if item.preset is not None:
                    data["preset"] = item.preset
                results.append(self.store.insert_run(db, "media_factory", workflow, data,
                               f"channel:{item.channel}:{item.idempotency}",
                               item.due_at.timestamp() if item.due_at else None))
            return results

    def routines(self):
        with self.store.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM routines ORDER BY id")]

    def set_routine(self, channel, interval, enabled):
        self.channel(channel)
        with self.store.connect(True) as db:
            db.execute("""INSERT INTO routines VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                          interval_seconds=excluded.interval_seconds, enabled=excluded.enabled,
                          next_due=excluded.next_due""", (channel, channel, interval, time.time() + interval, enabled))

    def schedule(self):
        with self.store.connect() as db:
            if db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0]:
                return
            ready = db.execute("SELECT 1 FROM routines WHERE enabled=1 AND next_due<=? LIMIT 1", (time.time(),)).fetchone()
        if not ready:
            return
        with self.store.connect(True) as db:
            if db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0]:
                return
            rows = db.execute("""SELECT r.*, c.profile FROM routines r JOIN channels c ON c.id=r.channel
                                 WHERE r.enabled=1 AND r.next_due<=?
                                 AND (SELECT paused FROM operations WHERE name='media_factory')=0""",
                              (time.time(),)).fetchall()
            for row in rows:
                due = row["next_due"]
                self.store.insert_run(db, "media_factory", "intelligent_short",
                                      {"profile": json.loads(row["profile"]), "topic": ""},
                                      f"channel:{row['channel']}:routine:{due}", due)
                db.execute("UPDATE routines SET next_due=? WHERE id=?",
                           (max(time.time(), due) + row["interval_seconds"], row["id"]))

    def record(self, run_id, channel_id, result):
        with self.store.connect(True) as db:
            db.execute("INSERT OR REPLACE INTO experiments VALUES (?,?,?,?)",
                       (run_id, channel_id, dump(result), time.time()))

    def experiments(self, channel_id=None):
        with self.store.connect() as db:
            rows = db.execute("""SELECT e.run_id,e.channel,e.result FROM experiments e JOIN runs r ON r.id=e.run_id
                                 WHERE r.state='completed' AND (? IS NULL OR e.channel=?)
                                 ORDER BY e.updated DESC LIMIT 100""",
                              (channel_id, channel_id))
            return [{"run_id": row["run_id"], "channel": row["channel"], **json.loads(row["result"])} for row in rows]

