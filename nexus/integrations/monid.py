"""Read-only Monid catalog and zero-price social collection."""
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, SchemaError, ValidationError

from .http import RateLimited, request_json
from ..core.storage import dump
from ..operations.media_factory.trend_radar import Candidate, identity, import_document, timestamp

BASE = "https://api.monid.ai/v1"
MAX_HOUR, MAX_DAY = 40, 80
CACHE = 900
INSPECTION_TTL = 3600
FREE = frozenset("/free/" + path for path in (
    "tiktok/search", "tiktok/videos", "tiktok/video", "tiktok/profile", "tiktok/comments",
    "tiktok/transcript", "youtube/search", "youtube/channel-videos",
    "reddit/search", "reddit/comments", "x/search",
))
POSTS = FREE - {"/free/tiktok/profile", "/free/tiktok/comments", "/free/tiktok/transcript", "/free/reddit/comments"}
CONFIG = Path(__file__).resolve().parents[2] / "configs/monid_free.json"


class Blocked(ValueError):
    pass


def zero(value):
    try:
        return type(value) in (int, float, str) and Decimal(str(value)).is_zero()
    except InvalidOperation:
        return False


def check_price(price):
    amount = price.get("amount") if isinstance(price, dict) else None
    currency = price.get("currency") if isinstance(price, dict) else None
    if isinstance(amount, dict):
        currency = amount.get("currency") if currency in (None, amount.get("currency")) else None
        amount = amount.get("value")
    if (not isinstance(price, dict) or currency != "USD"
            or price.get("type") not in {"PER_CALL", "PER_RESULT"} or not zero(amount)):
        raise Blocked("Unknown or nonzero endpoint price")
    fee = price.get("flatFee")
    if isinstance(fee, dict):
        if fee.get("currency") != "USD" or not zero(fee.get("value")):
            raise Blocked("Unknown or nonzero base fee")
        fee = fee["value"]
    if (fee is not None and not zero(fee)) or (price["type"] == "PER_RESULT" and fee is None):
        raise Blocked("Unknown or nonzero base fee")


def check_schema(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key in {"$ref", "$dynamicRef", "$recursiveRef"} and (
                    not isinstance(value, str) or not value.startswith("#/")):
                raise Blocked("External or unsupported schema reference")
            check_schema(value)
    elif isinstance(node, list):
        for value in node:
            check_schema(value)


def field(*sources, keys):
    return next((source[key] for source in sources if isinstance(source, dict)
                 for key in keys if key in source and source[key] is not None), None)


def count(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,19}", value):
        value = int(value)
    return value if type(value) is int and 0 <= value <= 2**63-1 else None


def published(value):
    try:
        if isinstance(value, str):
            return timestamp(value)[0].isoformat() if len(value) != 10 else value
        if type(value) in (int, float) and value > 0:
            return datetime.fromtimestamp(value / 1000 if value >= 10**12 else value, tz=timezone.utc).isoformat()
    except (ValueError, OSError, OverflowError):
        pass
    return None


def records(output, depth=0):
    """Only descend through known result envelopes, never through arbitrary post content."""
    if depth > 4:
        return
    if isinstance(output, list):
        for item in output[:40]:
            yield from records(item, depth+1)
    elif isinstance(output, dict):
        if any(key in output for key in ("url", "webVideoUrl", "videoUrl", "permalink")):
            yield output
        else:
            for key in ("items", "results", "videos", "posts", "tweets", "data", "children", "video"):
                if key in output:
                    yield from records(output[key], depth+1)


def normalize(output, endpoint, run_id, observed):
    found = {}
    for row in records(output):
        url = field(row, keys=("url", "webVideoUrl", "videoUrl", "permalink"))
        if isinstance(url, str) and url.startswith("/r/"):
            url = "https://www.reddit.com" + url
        if not isinstance(url, str) or urlsplit(url).scheme != "https":
            continue
        try:
            platform, post_id = identity(url)
        except ValueError:
            continue
        if platform != endpoint.split("/")[2]:
            continue
        stats = field(row, keys=("stats", "statistics", "metrics", "public_metrics"))
        author = field(row, keys=("author", "creator", "channel"))
        creator = field(author, keys=("handle", "uniqueId", "name", "username", "title")) if isinstance(author, dict) else author
        channel = field(author, row, keys=("channelId", "secUid", "channel_id", "userId", "authorId"))
        public = published(field(row, keys=("publishedAt", "createdAt", "createTime", "created_utc", "published_at")))
        if public and timestamp(public)[0] > timestamp(observed)[0]:
            public = None
        seconds = field(row, row.get("video"), keys=("durationSeconds", "duration_seconds"))
        if type(seconds) not in (int, float) or not 0 <= seconds < 86400:
            seconds = None
        candidate = Candidate(
            url=url, observed_at=observed, published_at=public,
            channel_id=str(channel)[:160] if isinstance(channel, (str,int)) else None,
            creator=str(creator)[:160] if isinstance(creator, str) else None,
            format="short" if platform == "youtube" and urlsplit(url).path.startswith("/shorts/") else None,
            views=count(field(stats,row,keys=("views","viewCount","playCount","view_count"))),
            likes=count(field(stats,row,keys=("likes","likeCount","diggCount","like_count"))),
            comments=count(field(stats,row,keys=("comments","commentCount","num_comments","comment_count","reply_count"))),
            shares=count(field(stats,row,keys=("shares","shareCount","share_count","retweet_count"))),
            duration_seconds=seconds, source_url=url, quality="reported",
            limitations="Metrics reported by a third-party index. Missing fields are unknown.",
            provenance=f"monid:sft:{endpoint}:{run_id}",
        )
        found.setdefault((platform,post_id), candidate.model_dump(mode="json"))
    return list(found.values())


class Monid:
    def __init__(self, store):
        key = os.getenv("MONID_API_KEY", "").strip()
        if not key:
            raise Blocked("MONID_API_KEY is absent from the local process environment")
        self.store = store
        self.headers = {"Authorization": "Bearer " + key}
        self.scope = hashlib.sha256(key.encode()).hexdigest()

    @staticmethod
    def route(endpoint):
        if endpoint not in FREE:
            raise Blocked("Endpoint is outside the strict free allowlist")
        return {"provider": "sft", "endpoint": endpoint}

    def invalidate(self, endpoint):
        with self.store.connect(True) as db:
            db.execute("DELETE FROM monid_inspections WHERE scope=? AND endpoint=?", (self.scope, endpoint))

    def inspect(self, endpoint, refresh=False):
        route = self.route(endpoint)
        now = time.time()
        with self.store.connect() as db:
            saved = db.execute("SELECT checked_at,spec FROM monid_inspections WHERE scope=? AND endpoint=?",
                               (self.scope, endpoint)).fetchone()
        if not refresh and saved and 0 <= now - saved[0] < INSPECTION_TTL:
            return json.loads(saved[1])
        self.invalidate(endpoint)
        spec = request_json(BASE + "/inspect", route, self.headers, timeout=12)
        if not isinstance(spec, dict) or any(spec.get(k) != v for k,v in route.items()):
            raise Blocked("Monid returned a different provider or endpoint")
        check_price(spec.get("price"))
        schema = spec.get("inputSchema")
        if schema is None and isinstance(spec.get("input"), dict):
            schema = spec["input"].get("body", spec["input"].get("schema", spec["input"]))
        if not isinstance(schema, dict) or schema.get("type") != "object":
            raise Blocked("Unknown Monid input schema")
        try:
            check_schema(schema)
            Draft202012Validator.check_schema(schema)
        except SchemaError:
            raise Blocked("Invalid Monid input schema") from None
        result = route | {"price": spec["price"], "inputSchema": schema}
        with self.store.connect(True) as db:
            db.execute("INSERT OR REPLACE INTO monid_inspections VALUES (?,?,?,?)",
                       (self.scope, endpoint, now, dump(result)))
        return result

    def get_run(self, run_id, endpoint):
        route = self.route(endpoint)
        if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", run_id):
            raise Blocked("Invalid or missing run ID")
        try:
            response = request_json(BASE + "/runs/" + run_id, headers=self.headers, timeout=12)
            if response.get("runId") != run_id or any(response.get(k) != v for k, v in route.items()):
                raise Blocked("Run identity differs from ledger")
            check_price(response.get("price"))
            code = (response.get("providerResponse") or {}).get("httpStatus")
            if response.get("status") != "COMPLETED" or type(code) is not int or not 200 <= code < 300:
                raise Blocked("Run has no completed successful provider response")
            cost = response.get("cost")
            if (not isinstance(cost, dict) or cost.get("currency") != "USD"
                    or not zero(cost.get("value"))):
                raise Blocked("Actual run cost is unknown or nonzero")
            observed, day_only = timestamp(response.get("completedAt") or "")
            if day_only or response.get("output") is None:
                raise Blocked("Run output or collection timestamp unavailable")
        except (ValueError, TypeError):
            self.invalidate(endpoint)
            raise
        return normalize(response["output"], endpoint, run_id, observed.isoformat())

    def reconcile(self, run_id):
        with self.store.connect() as db:
            rows = db.execute("SELECT id,endpoint,status FROM monid_calls WHERE run_id=?", (run_id,)).fetchall()
        if len(rows) != 1 or rows[0]["status"] not in {"billing_unverified", "ok"}:
            raise Blocked("Run does not identify a reconcilable ledger row")
        row = rows[0]
        if row["status"] == "ok":
            return {"run_id": run_id, "already_reconciled": True, "inserted": 0}
        items = self.get_run(run_id, row["endpoint"])
        imported = import_document(self.store, "monid", {"items": items})
        with self.store.connect(True) as db:
            db.execute("""UPDATE monid_calls SET status='ok',cost_micro_usd=0,result_count=?,cached_items=?
                          WHERE id=? AND status='billing_unverified'""", (len(items), dump(items), row["id"]))
        return {"run_id": run_id, "cost_micro_usd": 0, **imported}

    def collect(self, endpoint, params):
        route = self.route(endpoint)
        if endpoint not in POSTS:
            raise Blocked("Auxiliary endpoint is inspection-only; raw comments, transcripts and profiles are not collected")
        key = hashlib.sha256(dump(route | {"input":params}).encode()).hexdigest()
        now = int(time.time())
        utc_midnight = now - now % 86400
        with self.store.connect(True) as db:
            cached = db.execute("""SELECT cached_items FROM monid_calls WHERE request_hash=?
                                AND requested_at>? AND status='ok' ORDER BY id DESC LIMIT 1""", (key,now-CACHE)).fetchone()
            if cached:
                return json.loads(cached[0]), True
            if db.execute("SELECT 1 FROM monid_calls WHERE status='billing_unverified' LIMIT 1").fetchone():
                raise Blocked("Billing mismatch requires ledger review before further calls")
            if db.execute("SELECT 1 FROM monid_calls WHERE retry_after>? LIMIT 1", (now,)).fetchone():
                raise Blocked("Persisted Monid backoff is active")
            if db.execute("""SELECT 1 FROM monid_calls WHERE request_hash=? AND status='in_flight'
                           AND requested_at>? LIMIT 1""",(key,now-120)).fetchone():
                raise Blocked("Same request is already in flight")
            hour,day = db.execute("""SELECT count(*) FILTER (WHERE requested_at>?),
                         count(*) FILTER (WHERE requested_at>=?) FROM monid_calls""",(now-3600,utc_midnight)).fetchone()
            if hour >= MAX_HOUR or day >= MAX_DAY:
                raise Blocked("Local Monid quota reached")
            call_id=db.execute("INSERT INTO monid_calls(endpoint,request_hash,requested_at,status) VALUES (?,?,?,'in_flight')",
                               (endpoint,key,now)).lastrowid
        status,delay,run_id,cost,items = "blocked",None,None,None,None
        try:
            spec=self.inspect(endpoint)
            try:
                Draft202012Validator(spec["inputSchema"]).validate(params)
            except ValidationError:
                self.invalidate(endpoint)
                raise Blocked("Input does not match inspected Monid schema") from None
            status="request_failed"
            response=request_json(BASE+"/run",route | {"input":params},self.headers,timeout=25)
            run_id=response.get("runId")
            if not isinstance(run_id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",run_id):
                run_id=None
            code=(response.get("providerResponse") or {}).get("httpStatus")
            status="billing_unverified"
            check_price(response.get("price"))
            if any(response.get(k)!=v for k,v in route.items()):
                raise Blocked("Execution provider or endpoint mismatch")
            if code==429:
                raise RateLimited("Upstream Monid provider rate limited the request")
            if response.get("status")!="COMPLETED":
                status="not_completed"
                raise Blocked("Run not completed synchronously; no automatic retry")
            billing=response.get("billing") or {}
            for name in ("calculatedCost","actualCost","reportedCost"):
                if name not in billing or billing[name] is None:
                    continue
                amount=billing[name]
                if (not isinstance(amount, dict) or amount.get("currency")!="USD"
                        or amount.get("unit")!="MICRO_DOLLAR" or not zero(amount.get("value"))):
                    raise Blocked("Unknown or nonzero effective billing")
            if type(code) is not int or not 200<=code<300:
                status="provider_error"
                raise Blocked("Provider did not return successful data")
            if any(billing.get(name) is None for name in ("calculatedCost", "actualCost")):
                items = self.get_run(run_id, endpoint)
            else:
                observed=datetime.now(timezone.utc).isoformat()
                items=normalize(response.get("output"),endpoint,run_id or "unknown",observed)
            cost=0
            status="ok"
            return items,False
        except RateLimited:
            status="rate_limited"
            with self.store.connect() as db:
                strikes=db.execute("SELECT count(*) FROM monid_calls WHERE status='rate_limited' AND requested_at>?",
                                   (now-3600,)).fetchone()[0]
            delay=int(time.time())+min(3600,300*2**min(strikes,4))
            raise
        finally:
            if status == "billing_unverified":
                self.invalidate(endpoint)
            with self.store.connect(True) as db:
                db.execute("""UPDATE monid_calls SET status=?,retry_after=?,run_id=?,cost_micro_usd=?,
                           result_count=?,cached_items=? WHERE id=?""",(status,delay,run_id,cost,
                           len(items) if items is not None else None,dump(items) if items is not None else None,call_id))


def purge_expired(store):
    now=int(time.time())
    cutoff=datetime.fromtimestamp(now-30*86400,timezone.utc).isoformat()
    with store.connect(True) as db:
        db.execute("UPDATE monid_calls SET cached_items=NULL WHERE requested_at<=? AND cached_items IS NOT NULL",(now-CACHE,))
        return db.execute("DELETE FROM trend_snapshots WHERE source='monid' AND observed_at<=?",(cutoff,)).rowcount
