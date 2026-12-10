"""Bounded public feed readers and extraction from their approved publishing hosts."""
import hashlib
import re
import unicodedata
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from xml.etree import ElementTree

from .editorial import Evidence
from ...integrations.http import request

FEEDS = {
    "nasa": ("NASA", "https://www.nasa.gov/news-release/feed/", ("www.nasa.gov", "science.nasa.gov", "apod.nasa.gov", "earthobservatory.nasa.gov")),
    "archives": ("National Archives", "https://prologue.blogs.archives.gov/feed/", ("prologue.blogs.archives.gov",)),
    "smithsonian": ("Smithsonian Magazine", "https://www.smithsonianmag.com/rss/history/", ("www.smithsonianmag.com",)),
}


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def clean(value):
    parser = PlainText()
    parser.feed(value or "")
    parser.close()
    return " ".join(unescape(" ".join(parser.parts)).split())


def words(value):
    normalized = unicodedata.normalize("NFKD", value.casefold())
    return set(re.findall(r"[a-z0-9]{4,}", "".join(c for c in normalized if not unicodedata.combining(c))))


def feed_records(feed):
    from urllib.parse import urlsplit

    publisher, endpoint, allowed = FEEDS[feed]
    raw, _ = request(endpoint, headers={"User-Agent": "NEXUS-Editorial/2.0", "Accept": "application/rss+xml,text/xml"},
                     timeout=10, response_limit=3_000_000)
    if re.search(br"<!\s*(?:DOCTYPE|ENTITY)", raw, flags=re.I):
        raise ValueError("Unsupported document declaration")
    root = ElementTree.fromstring(raw)
    seen = datetime.now(timezone.utc)
    for item in root.findall(".//item")[:20]:
        url = (item.findtext("link") or "").strip()
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in allowed or parts.username or parts.password or len(url) > 500:
            continue
        title = clean(item.findtext("title"))[:210]
        summary = clean(item.findtext("description"))[:650]
        if not title or len(summary) < 45:
            continue
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "").isoformat()
        except (TypeError, ValueError):
            published = None
        yield Evidence(id=hashlib.sha256(url.encode()).hexdigest()[:12], title=title, excerpt=summary,
                       url=url, publisher=publisher, feed_url=endpoint,
                       published_at=published, retrieved_at=seen.isoformat())


def enrich(item):
    from urllib.parse import urlsplit

    allowed = next((hosts for _, endpoint, hosts in FEEDS.values() if endpoint == item.feed_url), ())
    url = urlsplit(item.url)
    if url.scheme != "https" or url.netloc not in allowed:
        raise ValueError("Article host is outside the feed allowlist")
    raw, _ = request(item.url, headers={"User-Agent": "NEXUS-Editorial/2.0", "Accept": "text/html"},
                     timeout=8, response_limit=1_500_000)
    parser = ArticleText()
    parser.feed(raw.decode("utf-8", errors="replace"))
    title_words = words(item.title)
    candidates = sorted(set(parser.paragraphs),
                        key=lambda value: (-len(title_words & words(value)), -len(value), value))
    item.article_excerpt = " ".join(candidates[:3])[:1300]
    return item


def discover(profile, query, used=(), include_article=True):
    available, errors = [], []
    terms = words(query or "")
    used = set(used)
    for feed in profile.feeds:
        try:
            for item in feed_records(feed):
                terms_found = len(terms & words(item.title + " " + item.excerpt))
                if terms and terms_found == 0:
                    continue
                freshness = 0
                if item.published_at:
                    date = datetime.fromisoformat(item.published_at)
                    age = (datetime.now(timezone.utc) - date.replace(tzinfo=date.tzinfo or timezone.utc)).days
                    freshness = max(0, 3 - max(0, age) // 14)
                item.score = terms_found * 10 + (0 if item.id in used else 4) + freshness
                available.append(item)
        except (ValueError, OSError, ElementTree.ParseError) as error:
            errors.append(f"{feed}: {type(error).__name__}")
    available.sort(key=lambda item: item.score, reverse=True)
    chosen = []
    for item in available:
        if any(item.id == prior.id or _similar(item.title, prior.title) for prior in chosen):
            continue
        chosen.append(item)
        if len(chosen) == 8:
            break
    if chosen and include_article:
        try:
            enrich(chosen[0])
        except (ValueError, OSError) as error:
            errors.append(f"primary_article: {type(error).__name__}")
    return chosen, errors


class ArticleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paragraphs = []
        self.parts = None

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.parts = []
        elif tag == "meta":
            meta = dict(attrs)
            if meta.get("property") == "og:description":
                self.add(meta.get("content") or "")

    def handle_endtag(self, tag):
        if tag == "p" and self.parts is not None:
            self.add(" ".join(self.parts))
            self.parts = None

    def handle_data(self, data):
        if self.parts is not None:
            self.parts.append(data)

    def add(self, text):
        text = " ".join(text.split())
        if 80 <= len(text) <= 900:
            self.paragraphs.append(text)


def _similar(first, second):
    a, b = words(first), words(second)
    return bool(a | b) and len(a & b) / len(a | b) >= 0.65

