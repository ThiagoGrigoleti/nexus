"""Optional loopback-only ComfyUI adapter for operator-approved local nodes."""
import copy
import hashlib
import json
import os
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

from pydantic import Field

from .schemas import Assets
from ...core.contracts import Record
from ...core.runtime import PermanentFailure
from ...integrations.http import request, request_json

LOCAL_NODES = {"CheckpointLoaderSimple", "VAELoader", "CLIPTextEncode", "KSampler",
               "EmptyLatentImage", "VAEDecode", "VAEDecodeTiled", "SaveImage", "LoraLoader"}


class ComfyConfig(Record):
    graph: dict[str, dict]
    text_node: str
    sampler_node: str
    output_node: str
    provenance: str = Field(min_length=10, max_length=300)
    license: str = Field(min_length=5, max_length=200)


class ComfyImages:
    def __init__(self, config_path):
        path = Path(config_path)
        if not path.is_absolute() or not path.is_file():
            raise ValueError("ComfyUI needs an existing absolute path to an approved graph")
        self.config = ComfyConfig.model_validate_json(path.read_text(encoding="utf-8"))
        self.endpoint = os.getenv("NEXUS_COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
        url = urlsplit(self.endpoint)
        if (url.hostname not in {"127.0.0.1", "::1"} or url.scheme not in {"http", "https"}
                or url.path or url.username or url.password or url.query or url.fragment):
            raise ValueError("ComfyUI endpoint must be a loopback origin")
        if any(node.get("class_type") not in LOCAL_NODES or not isinstance(node.get("inputs"), dict)
               for node in self.config.graph.values()):
            raise ValueError("ComfyUI graph contains an unsupported node")
        for key, node_type in ((self.config.text_node, "CLIPTextEncode"), (self.config.sampler_node, "KSampler"),
                               (self.config.output_node, "SaveImage")):
            if self.config.graph.get(key, {}).get("class_type") != node_type:
                raise ValueError("ComfyUI graph references an invalid named node")

    def prepare(self, context, spec):
        if not spec.visual_profile:
            return Assets(engine="ffmpeg-color-v1", colors=[scene.color for scene in spec.scenes]), {}
        names, paths = {}, {}
        for index, scene in enumerate(spec.scenes):
            context.check()
            graph = copy.deepcopy(self.config.graph)
            graph[self.config.text_node]["inputs"]["text"] = (
                "Abstract editorial texture, vertical composition, no text, no realistic evidence, "
                + spec.visual_profile["niche"] + ", " + scene.heading)
            seed = hashlib.sha256(f"{spec.title}|{index}".encode()).digest()
            graph[self.config.sampler_node]["inputs"]["seed"] = int.from_bytes(seed[:4])
            graph[self.config.output_node]["inputs"]["filename_prefix"] = "nexus_" + uuid4().hex
            pending = request_json(self.endpoint + "/prompt", {"prompt": graph}, timeout=8)
            prompt_id = pending["prompt_id"]
            if not isinstance(prompt_id, str) or not all(char.isalnum() or char == "-" for char in prompt_id):
                raise PermanentFailure("ComfyUI returned an invalid prompt ID")
            while context.remaining() > 2:
                context.check()
                current = request_json(self.endpoint + "/history/" + prompt_id, timeout=5)
                item = current.get(prompt_id, {})
                if item.get("status", {}).get("status_str") == "error":
                    raise PermanentFailure("Local ComfyUI execution failed")
                images = item.get("outputs", {}).get(self.config.output_node, {}).get("images", [])
                if images:
                    break
                time.sleep(0.7)
            else:
                raise PermanentFailure("Local ComfyUI timed out")
            image = images[0]
            if image.get("type") != "output":
                raise PermanentFailure("ComfyUI did not return an output image")
            raw, _ = request(self.endpoint + "/view?" + urlencode({
                "filename": image["filename"], "subfolder": image.get("subfolder", ""), "type": "output"
            }), timeout=8, response_limit=8_000_000)
            if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
                raise PermanentFailure("ComfyUI output was not PNG")
            key = f"background_{index}"
            file = context.path(key + ".png")
            file.write_bytes(raw)
            names[index], paths[key] = key, file
        return Assets(engine="comfyui-local", colors=[scene.color for scene in spec.scenes], backgrounds=names,
                      provenance=self.config.provenance, license=self.config.license), paths

