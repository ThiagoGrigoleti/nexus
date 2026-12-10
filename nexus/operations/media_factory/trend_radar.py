"""Deterministic candidate ingestion and evidence-based ranking."""
import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Annotated, Literal, Protocol
from urllib.parse import parse_qs, urlsplit

from pydantic import Field, HttpUrl

from ...core.contracts import Record
from ...core.storage import dump
from .discovery import clean

WEIGHTS = {"outlier_ratio": 25, "recent_velocity": 20, "niche_fit": 20,
           "commercial_potential": 15, "production_ease": 10, "novelty": 10}
MIN_PEERS = 10
OUTLIER_RATIO = 3
RECENT_WINDOW = timedelta(days=7)


class Candidate(Record):
    url: HttpUrl
    observed_at: str
    published_at: str | None = None
    channel_id: str | None = None
    format: Literal["short", "long"] | None = None
    views: int | None = Field(default=None, ge=0, le=2**63 - 1, strict=True)
    likes: int | None = Field(default=None, ge=0, le=2**63 - 1, strict=True)
    comments: int | None = Field(default=None, ge=0, le=2**63 - 1, strict=True)
    shares: int | None = Field(default=None, ge=0, le=2**63 - 1, strict=True)
    duration_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    creator: str | None = None
    provenance: str | None = None
    source_url: HttpUrl | None = None
    title: str | None = None
    limitations: str | None = None
    quality: Literal["reported", "approximate", "native"] = "reported"
    semantic: dict[Literal["niche_fit", "commercial_potential", "production_ease", "novelty"],
                   Annotated[float, Field(ge=0, le=1)]] = Field(default_factory=dict)
    semantic_evidence: str | None = None


class Collector(Protocol):
    def collect(self) -> list[Candidate]: ...


class YouTubeFixtureCollector:
    def __init__(self, document):
        if document.get("fixture") is not True:
            raise ValueError("YouTube fixture must explicitly declare fixture=true")
        self.document = document

    def collect(self):
        return [Candidate.model_validate(item) for item in self.document["items"]]


def identity(url):
    parts = urlsplit(str(url))
    host = parts.hostname
    path = parts.path.strip("/").split("/")
    if host in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}:
        if host == "youtu.be" and len(path) == 1:
            video = path[0]
        elif path[0] == "watch":
            video = parse_qs(parts.query).get("v", [""])[0]
        else:
            video = path[1] if len(path) == 2 and path[0] in {"shorts", "live", "embed"} else ""
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
            return "youtube", video
    if host in {"www.tiktok.com", "tiktok.com"} and len(path) == 3 and path[1] == "video":
        if path[0].startswith("@") and re.fullmatch(r"[0-9]{5,25}", path[2]):
            return "tiktok", path[2]
    if host in {"www.reddit.com", "reddit.com", "old.reddit.com"}:
        post = re.fullmatch(r"(?:r/[A-Za-z0-9_]+/)?comments/([a-z0-9]+)(?:/[^/]+)?", "/".join(path))
        if post:
            return "reddit", post[1]
    if host in {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}:
        post = re.fullmatch(r"(?:[A-Za-z0-9_]+/status|i/web/status)/([0-9]+)", "/".join(path))
        if post:
            return "x", post[1]
    raise ValueError("Expected a full YouTube, TikTok, Reddit or X content URL")


def timestamp(value):
    result = datetime.fromisoformat(value)
    date_only = len(value) == 10
    if result.tzinfo is None and not date_only:
        raise ValueError("Timestamp must include timezone")
    return (result.replace(tzinfo=timezone.utc) if date_only else result.astimezone(timezone.utc)), date_only


def legacy_candidate(item, collected_on):
    stamp = re.search(r"\b\d{4}-\d{2}-\d{2}\b", item.get("view_precision") or "")
    url = item["url"]
    return Candidate(url=url, observed_at=stamp.group() if stamp else collected_on,
                     published_at=item.get("date"), channel_id=item.get("author"),
                     format="short" if urlsplit(url).path.startswith("/shorts/") else None,
                     views=item.get("observed_views"), source_url=item.get("source"),
                     title=item.get("theme"), quality="approximate" if stamp else "reported",
                     limitations=" ".join(filter(None, (item.get("evidence_limits"), item.get("date_basis"),
                                                       item.get("view_precision"),
                                                       None if stamp else "Observation date is the collection date."))))


def import_document(store, source, document):
    fixture = source == "youtube-fixture"
    if source == "drive":
        candidates = [legacy_candidate(item, document["collected_on"]) for item in document["items"]]
    elif fixture:
        candidates = YouTubeFixtureCollector(document).collect()
    else:
        candidates = [Candidate.model_validate(item) for item in document["items"]]
        fixture = document.get("fixture") is True
    batch = []
    for candidate in candidates:
        platform, content_id = identity(candidate.url)
        if source == "youtube-fixture" and platform != "youtube":
            raise ValueError("YouTube fixture contains another platform")
        observed, day_only = timestamp(candidate.observed_at)
        published = timestamp(candidate.published_at)[0] if candidate.published_at else None
        if published and published > observed:
            raise ValueError("Publication date exceeds observation date")
        payload = candidate.model_dump(mode="json")
        payload.update(fixture=fixture, timestamp_precision="date" if day_only else "timestamp",
                       title=clean(candidate.title) or None,
                       channel_id=clean(candidate.channel_id) or None,
                       observed_at=observed.isoformat(),
                       published_at=published.isoformat() if published else None,
                       publication_precision=("date" if len(candidate.published_at) == 10 else "timestamp")
                       if published else None)
        serialized = dump(payload)
        batch.append((platform, content_id, observed.isoformat(), source,
                      hashlib.sha256(serialized.encode()).hexdigest(), serialized))
    with store.connect(True) as db:
        inserted = db.executemany("INSERT OR IGNORE INTO trend_snapshots VALUES (?,?,?,?,?,?)", batch).rowcount
    return {"received": len(batch), "inserted": inserted, "unique_candidates": len({row[:2] for row in batch})}


def latest(series):
    return max(series, key=lambda row: (
        row["observed_at"], trusted(row), row["views"] is not None, row["source"], row["fingerprint"]))


def trusted(row):
    if (row["fixture"] or row["quality"] != "native" or not row["source_url"]
            or row.get("contradictory") or row["timestamp_precision"] != "timestamp"
            or row["publication_precision"] != "timestamp"):
        return False
    try:
        return identity(row["source_url"]) == (row["platform"], row["content_id"])
    except ValueError:
        return False


def comparison_key(row):
    if not all(row[k] for k in ("channel_id", "format", "published_at")):
        return None
    age = datetime.fromisoformat(row["observed_at"]) - datetime.fromisoformat(row["published_at"])
    return row["platform"], row["channel_id"], row["format"], age.days


def baseline_for(target, indexed):
    key = comparison_key(target)
    comparable = {}
    for row in indexed.get(key, ()):
        if (row["content_id"] != target["content_id"] and row["observed_at"] <= target["observed_at"]
                and row["fixture"] == target["fixture"]):
            comparable.setdefault(row["content_id"], []).append(row)
    peers = [latest(series) for series in comparable.values()]
    native = [row for row in peers if trusted(row)]
    selected = native if trusted(target) and len(native) >= MIN_PEERS else peers
    value = median(row["views"] for row in selected) if len(selected) >= MIN_PEERS else None
    return {"count": len(selected), "trusted_count": len(native), "median_views": value,
            "age_days": key[-1] if key else None,
            "peers": [{"content_id": row["content_id"], "source": row["source"],
                       "observed_at": row["observed_at"], "views": row["views"]} for row in selected]}


def growth_for(target, series):
    empty = {"views_delta": None, "interval_days": None, "recent_views_per_day": None,
             "historical_views_per_day": None}
    if target["views"] is None:
        return empty
    by_time = defaultdict(list)
    for row in series:
        if (row["source"], row["source_url"], row["quality"], row["fixture"], row["timestamp_precision"]) == (
                target["source"], target["source_url"], target["quality"], target["fixture"],
                target["timestamp_precision"]) and row["views"] is not None:
            by_time[row["observed_at"]].append(row)
    if any(len({row["views"] for row in samples}) > 1 for samples in by_time.values()):
        return empty
    samples = [latest(by_time[stamp]) for stamp in sorted(by_time)]
    if len(samples) < 2:
        return empty

    def interval(first, last):
        elapsed = datetime.fromisoformat(last["observed_at"]) - datetime.fromisoformat(first["observed_at"])
        return last["views"] - first["views"], elapsed / timedelta(days=1)

    delta, days = interval(samples[-2], samples[-1])
    old_delta, old_days = interval(samples[0], samples[-2])
    return {"views_delta": delta, "interval_days": days,
            "recent_views_per_day": delta / days if 0 <= delta and days <= RECENT_WINDOW.days else None,
            "historical_views_per_day": old_delta / old_days if old_days and old_delta >= 0 else None}


def classify(target, ratio, baseline, growth):
    if ratio is not None and ratio >= OUTLIER_RATIO:
        if trusted(target) and baseline["trusted_count"] == baseline["count"] >= MIN_PEERS:
            return "VERIFIED_OUTLIER"
        return "OUTLIER_CANDIDATE"
    if (growth["recent_views_per_day"] or 0) > 0:
        return "TREND_CANDIDATE"
    return "UNVERIFIED"


def ranking(store, fixtures=False):
    series = defaultdict(list)
    indexed = defaultdict(list)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    with store.connect() as db:
        rows = db.execute("""SELECT * FROM trend_snapshots WHERE source<>'monid' OR observed_at>?
                          ORDER BY platform, content_id, observed_at""", (cutoff,)).fetchall()
    for row in rows:
        sample = json.loads(row["payload"]) | {key: row[key] for key in
                                               ("platform", "content_id", "source", "fingerprint")}
        if sample["fixture"] != fixtures:
            continue
        series[row["platform"], row["content_id"]].append(sample)
    for samples in series.values():
        counts = defaultdict(set)
        for sample in samples:
            if trusted(sample) and sample["views"] is not None:
                counts[sample["observed_at"]].add(sample["views"])
        for sample in samples:
            if len(counts[sample["observed_at"]]) > 1:
                sample["contradictory"] = True
            key = comparison_key(sample)
            if key and sample["views"] is not None:
                indexed[key].append(sample)
    items = []
    newest = max((stamp["observed_at"] for samples in series.values() for stamp in samples), default=None)
    for samples in series.values():
        target = latest(samples)
        baseline = baseline_for(target, indexed)
        growth = growth_for(target, samples)
        if datetime.fromisoformat(newest) - datetime.fromisoformat(target["observed_at"]) > RECENT_WINDOW:
            growth["recent_views_per_day"] = None
        value = baseline["median_views"]
        ratio = target["views"] / value if value and target["views"] is not None else None
        items.append({"candidate": target, "classification": classify(target, ratio, baseline, growth),
                      "outlier_ratio": ratio, "baseline": baseline, "growth": growth,
                      "snapshots": sorted(samples, key=lambda row: (row["observed_at"], row["source"], row["fingerprint"]))})
    velocities = [item["growth"]["recent_views_per_day"] for item in items
                  if item["growth"]["recent_views_per_day"] is not None]
    max_velocity = max(velocities, default=0)
    for item in items:
        score = dict.fromkeys(WEIGHTS)
        ratio = item["outlier_ratio"]
        velocity = item["growth"]["recent_views_per_day"]
        score["outlier_ratio"] = min(ratio / OUTLIER_RATIO, 1) if ratio is not None else None
        if velocity is not None and len(velocities) >= 2:
            score["recent_velocity"] = velocity / max_velocity if max_velocity else 0
        if item["candidate"]["semantic_evidence"]:
            score.update(item["candidate"]["semantic"])
        item["component_scores"] = score
        covered = sum(WEIGHTS[key] for key in score if score[key] is not None)
        item["evidence_coverage_pct"] = covered
        item["ranking_mode"] = "complete" if covered == 100 else "partial" if covered else "unscored"
        item["score"] = round(100 * sum(WEIGHTS[key] * score[key] for key in score
                                        if score[key] is not None) / covered, 6) if covered else None
    items.sort(key=lambda item: (-item["evidence_coverage_pct"],
                                -(item["score"] or 0), item["candidate"]["platform"],
                                item["candidate"]["content_id"]))
    return {"schema_version": "1.0", "fixture": fixtures, "weights_pct": WEIGHTS,
            "baseline_minimum": MIN_PEERS, "outlier_threshold": OUTLIER_RATIO, "items": items}
