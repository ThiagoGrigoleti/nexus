import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from .creative_contracts import Candidate, MediaUse, RoutedAssets
from .discovery import clean, words
from ...integrations.http import request, request_json

def restricted_url(value, hosts):
    parts = urlsplit(value)
    if parts.scheme != "https" or parts.netloc not in hosts or not parts.path.startswith("/"):
        raise ValueError("Media host is outside the provider allowlist")
    return value


class AssetRouter:
    def __init__(self, app, config):
        self.app = app
        self.candidates = [Candidate.model_validate(item) for item in json.loads(config.read_text(encoding="utf-8"))]
        self.cache = app.safe_path("creative-cache")
        self.cache.mkdir(exist_ok=True)

    @staticmethod
    def _verified(candidate):
        return (candidate.reviewed and candidate.cost_micro_usd == 0 and bool(candidate.author.strip())
                and bool(candidate.attribution.strip()) and bool(candidate.license.strip())
                and candidate.rights_url.startswith("https://") and bool(candidate.caption.strip()))

    def prepare(self, context, spec, direction, providers):
        records, paths, notes, used = [], {}, [], set()
        for shot in direction.shot_list:
            if shot.kind != "evidence":
                continue
            query = words(shot.media_query)
            ranked = [(sorted(query & words(" ".join(candidate.terms))), candidate) for candidate in self.candidates
                      if candidate.provider in providers and self._verified(candidate)]
            for matches, item in sorted(ranked, key=lambda pair: (-len(pair[0]), pair[1].id)):
                if len(matches) < 2:
                    continue
                try:
                    path, digest = self.acquire(item)
                except (OSError, ValueError, KeyError, IndexError) as error:
                    notes.append(f"{item.id}: {type(error).__name__}")
                    continue
                if digest in used:
                    continue
                used.add(digest)
                key = f"asset_{shot.scene}"
                target = context.path(key + path.suffix)
                shutil.copyfile(path, target)
                paths[key] = target
                records.append(MediaUse(scene=shot.scene, candidate=item, artifact=key,
                                        sha256=digest, match_terms=matches))
                break
        if not records:
            notes.append("Fallback procedural sem recurso externo elegível.")
        return RoutedAssets(engine="creative-router-v1", colors=[scene.color for scene in spec.scenes],
                            media=records, notes=notes), paths

    def acquire(self, item):
        if not self._verified(item):
            raise ValueError("Asset rights are incomplete")
        key = hashlib.sha256(item.model_dump_json().encode()).hexdigest()
        suffix = ".mp4" if item.kind == "video" else ".img"
        reference = self.app.safe_path(f"creative-cache/{key}.json")
        if reference.is_file():
            digest = json.loads(reference.read_text(encoding="utf-8"))["sha256"]
            if re.fullmatch(r"[0-9a-f]{64}", digest):
                cached = self.app.safe_path(f"creative-cache/{digest}{suffix}")
                if cached.is_file() and hashlib.sha256(cached.read_bytes()).hexdigest() == digest:
                    return cached, digest
        if item.provider == "local":
            root = self.app.safe_path("operator-assets")
            selected = (root / item.locator).resolve(strict=True)
            if not selected.is_relative_to(root) or not item.sha256 or selected.stat().st_size > 40_000_000:
                raise ValueError("Local asset requires a confined path and SHA-256")
            data = selected.read_bytes()
        else:
            if not self.app.public_feeds:
                raise PermissionError("Public asset requests are disabled")
            resolvers = {"nasa": self._nasa, "wikimedia": self._wikimedia, "pexels": self._pexels}
            locator = resolvers[item.provider](item)
            urls = locator if isinstance(locator, list) else [locator]
            for url in urls:
                try:
                    data, _ = request(url, headers={"User-Agent": "NEXUS-Editorial/3.0"},
                                      timeout=18, response_limit=40_000_000)
                    break
                except OSError:
                    continue
            else:
                raise OSError("No eligible rendition could be downloaded")
        digest = hashlib.sha256(data).hexdigest()
        if item.sha256 and item.sha256 != digest:
            raise ValueError("Media SHA-256 changed")
        if item.kind == "video":
            valid = data[4:8] == b"ftyp"
        else:
            valid = data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"))
        if not valid:
            raise ValueError("Unsupported image or video payload")
        target = self.app.safe_path(f"creative-cache/{digest}{suffix}")
        from uuid import uuid4
        temporary = self.app.safe_path(f"creative-cache/{uuid4().hex}.tmp")
        temporary.write_bytes(data)
        temporary.replace(target)
        temporary.write_text(json.dumps({"sha256": digest}), encoding="utf-8")
        temporary.replace(reference)
        return target, digest

    def _nasa(self, item):
        if item.rights_url != "https://www.nasa.gov/nasa-brand-center/images-and-media/":
            raise ValueError("NASA media review is required")
        if item.locator and item.sha256 and item.kind == "image":
            restricted_url(item.origin, {"www.nasa.gov"})
            path = urlsplit(item.locator).path
            if not path.startswith("/wp-content/uploads/"):
                raise ValueError("Unreviewed NASA media format")
            return restricted_url(item.locator, {"www.nasa.gov"})
        encoded = quote(item.catalog_id, safe="")
        records = request_json("https://images-api.nasa.gov/search?nasa_id=" + encoded)["collection"]["items"]
        metadata = records[0]["data"][0]
        photographer = metadata.get("photographer")
        if (metadata.get("nasa_id") != item.catalog_id or metadata.get("media_type") != item.kind or
                not photographer or photographer.casefold() not in item.author.casefold() or metadata.get("secondary_creator")):
            raise ValueError("NASA asset attribution needs review")
        objects = request_json("https://images-api.nasa.gov/asset/" + encoded)["collection"]["items"]
        formats = ("~small.mp4", "~preview.mp4", "~mobile.mp4") if item.kind == "video" else ("~medium.jpg", "~small.jpg")
        matches = []
        for suffix in formats:
            for resource in objects:
                address = resource["href"]
                if address.endswith(suffix):
                    secure = address.replace("http://", "https://", 1)
                    matches.append(restricted_url(quote(secure, safe=":/%~"), {"images-assets.nasa.gov"}))
        if not matches:
            raise ValueError("No bounded NASA rendition")
        return matches

    def _wikimedia(self, item):
        query = urlencode({"action": "query", "titles": "File:" + item.catalog_id, "prop": "imageinfo",
                           "iiprop": "url|extmetadata", "format": "json", "iiurlwidth": 1280})
        response = request_json("https://commons.wikimedia.org/w/api.php?" + query,
                                headers={"User-Agent": "NEXUS-Editorial/3.0"})
        page = next(iter(response["query"]["pages"].values()))
        media = page["imageinfo"][0]
        metadata = media["extmetadata"]
        license_name = metadata["LicenseShortName"]["value"]
        author = clean(metadata["Artist"]["value"])
        accepted = {"CC0", "CC BY 4.0", "CC BY 3.0", "CC BY 2.0", "Public domain"}
        if (license_name not in accepted or license_name != item.license or author.casefold() not in item.author.casefold()
                or metadata["LicenseUrl"]["value"].rstrip("/") != item.rights_url.rstrip("/")):
            raise ValueError("Commons attribution or license changed")
        return restricted_url(media.get("thumburl", media["url"]), {"upload.wikimedia.org"})

    def _pexels(self, item):
        key = os.getenv("PEXELS_API_KEY")
        if not key or item.rights_url != "https://www.pexels.com/license/" or not item.catalog_id.isdigit():
            raise ValueError("Pexels API key or reviewed reference missing")
        headers = {"Authorization": key}
        if item.kind == "image":
            media = request_json(f"https://api.pexels.com/v1/photos/{item.catalog_id}", headers=headers)
            if media["photographer"].casefold() not in item.author.casefold():
                raise ValueError("Pexels attribution changed")
            return restricted_url(media["src"]["large"], {"images.pexels.com"})
        media = request_json(f"https://api.pexels.com/v1/videos/videos/{item.catalog_id}", headers=headers)
        if media["user"]["name"].casefold() not in item.author.casefold():
            raise ValueError("Pexels attribution changed")
        variants = sorted((file for file in media["video_files"] if file.get("file_type") == "video/mp4"
                           and 400 <= (file.get("width") or 0) <= 1280), key=lambda item: item["width"], reverse=True)
        return restricted_url(variants[0]["link"], {"videos.pexels.com", "player.vimeo.com"})

