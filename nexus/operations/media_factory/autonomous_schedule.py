"""Daily wall-clock scheduling with transactional slot deduplication."""
from datetime import datetime, timedelta, timezone
import json
from typing import Literal

from pydantic import Field, model_validator

from ...core.contracts import Record
from ...core.storage import Conflict, dump

LOCAL = timezone(timedelta(hours=-3), "America/Sao_Paulo")


class Schedule(Record):
    enabled: bool = False
    times: list[str] = Field(default_factory=lambda: ["09:00","13:00","17:00"], min_length=1, max_length=3)
    language: Literal["pt-BR","en-US"] = "pt-BR"

    @model_validator(mode="after")
    def valid_slots(self):
        import re
        if len(set(self.times)) != len(self.times) or any(not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", x) for x in self.times):
            raise ValueError("Use unique 24-hour HH:MM slots")
        self.times.sort()
        return self


class Scheduler:
    def __init__(self, store):
        self.store = store

    def save(self, channel, config):
        with self.store.connect(True) as db:
            if not db.execute("SELECT 1 FROM channels WHERE id=?", (channel,)).fetchone():
                raise KeyError(channel)
            db.execute("""INSERT INTO autonomous_schedule VALUES (?,?) ON CONFLICT(channel)
                          DO UPDATE SET config=excluded.config""",(channel, config.model_dump_json()))

    def overview(self):
        with self.store.connect() as db:
            return [{**json.loads(row["config"]), "channel":row["channel"]} for row in
                    db.execute("SELECT * FROM autonomous_schedule ORDER BY channel")]

    def _count(self, db, now):
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return db.execute("""SELECT COUNT(*) FROM runs WHERE workflow='autonomous_short'
                          AND COALESCE(json_extract(input,'$.local_day'),date(created,'unixepoch','-3 hours'))=?""",
                          (midnight.date().isoformat(),)).fetchone()[0]

    def enqueue(self, channel, language, key, now=None):
        now = now or datetime.now(LOCAL)
        with self.store.connect(True) as db:
            lookup = f"autonomous:{channel}:{key}"
            existing = db.execute("SELECT id,input FROM runs WHERE workflow='autonomous_short' AND idempotency=?", (lookup,)).fetchone()
            if existing:
                if json.loads(existing["input"])["language"] != language:
                    raise Conflict("Autonomy key is already bound to another language")
                return existing["id"]
            if self._count(db, now) >= 3:
                raise Conflict("The local daily production limit is three shorts")
            return self._insert(db, channel, language, lookup, now)

    def _insert(self, db, channel, language, lookup, now):
        row = db.execute("SELECT profile FROM channels WHERE id=?", (channel,)).fetchone()
        if not row:
            raise KeyError(channel)
        return self.store.insert_run(db, "media_factory", "autonomous_short",
            {"profile":json.loads(row["profile"]), "topic":"", "language":language,
             "preset":"economy", "local_day":now.date().isoformat()}, lookup, now.timestamp())

    def tick(self, now=None):
        now = now or datetime.now(LOCAL)
        with self.store.connect() as db:
            if not db.execute("SELECT 1 FROM autonomous_schedule WHERE json_extract(config,'$.enabled')=1 LIMIT 1").fetchone():
                return
        with self.store.connect(True) as db:
            stopped = db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0]
            paused = db.execute("SELECT paused FROM operations WHERE name='media_factory'").fetchone()
            if stopped or not paused or paused["paused"]:
                return
            count = self._count(db, now)
            day, clock = now.date().isoformat(), now.strftime("%H:%M")
            for row in db.execute("SELECT * FROM autonomous_schedule ORDER BY channel").fetchall():
                schedule = Schedule.model_validate_json(row["config"])
                if not schedule.enabled:
                    continue
                for slot in schedule.times:
                    if count >= 3 or slot > clock:
                        break
                    channel = row["channel"]
                    if db.execute("SELECT 1 FROM autonomous_slots WHERE channel=? AND local_day=? AND local_time=?",
                                  (channel,day,slot)).fetchone():
                        continue
                    run = self._insert(db, channel, schedule.language, f"scheduled:{channel}:{day}:{slot}",now)
                    db.execute("INSERT INTO autonomous_slots VALUES (?,?,?,?)",(channel,day,slot,run))
                    count += 1

