import os
from decimal import Decimal
from pathlib import Path

from .core.contracts import Registry
from .core.gateway import Gateway
from .core.storage import Store
from .integrations.youtube import MockPublisher, YouTubePublisher
from .integrations.muse import MuseProvider
from .operations import example
from .operations.media_factory import workflow
from .operations.media_factory.engines import ColorAssets, FasterWhisperAligner, FFmpegRenderer, LocalSpeech, ScriptAligner
from .operations.media_factory.editorial_store import EditorialStore
from .operations.media_factory.local_assets import ComfyImages
from .operations.media_factory.creative import CreativeDirector
from .operations.media_factory.creative_spend import CreativeSpend
from .operations.media_factory.autonomous_schedule import Scheduler
from .operations.media_factory.workflow import HookComparison

PROJECT = Path(__file__).resolve().parents[1]


class Nexus:
    def __init__(self, data=None, model_config=None, registry=None):
        self.registry = registry if registry is not None else Registry(workflow.plugin(), example.plugin())
        root = Path(data or os.getenv("NEXUS_DATA", str(PROJECT / "data")))
        limit = Decimal(os.getenv("NEXUS_MONTHLY_USD", "15"))
        concurrency = int(os.getenv("NEXUS_WORKERS", "1"))
        if not limit.is_finite() or not 0 <= limit <= 15 or not 1 <= concurrency <= 8:
            raise ValueError("Invalid budget or concurrency")
        self.store = Store(root, self.registry, int(limit * 1_000_000), concurrency)
        models = Path(model_config or os.getenv("NEXUS_MODEL_CONFIG", str(PROJECT / "configs" / "editorial_models.json")))
        self.gateway = Gateway(self.store, models, os.getenv("NEXUS_REMOTE_MODELS") == "1",
                               os.getenv("NEXUS_LOCAL_MODELS") == "1")
        mode = os.getenv("NEXUS_PUBLISH_MODE", "dry_run")
        if mode not in ("dry_run", "youtube_private"):
            raise ValueError("Invalid publication mode")
        if mode == "youtube_private" and os.getenv("NEXUS_YOUTUBE_ENABLED") != "1":
            raise ValueError("YouTube publication requires explicit operator activation")
        self.publisher = YouTubePublisher(os.getenv("NEXUS_YOUTUBE_SCHEDULE") == "1") if mode == "youtube_private" else MockPublisher()
        self.mock_publisher = MockPublisher()
        self.public_feeds = os.getenv("NEXUS_PUBLIC_FEEDS") == "1"
        self.editorial = (EditorialStore(self.store, PROJECT / "configs" / "channels.json")
                          if "media_factory" in self.registry.operations and
                          any(w.name == "intelligent_short" for w in self.registry.operations["media_factory"].workflows)
                          else None)
        self.creative = CreativeDirector(self, PROJECT / "configs" / "creative.json") if self.editorial else None
        self.creative_spend = CreativeSpend(self) if self.creative else None
        self.scheduler = Scheduler(self.store) if self.editorial else None
        self.speech = LocalSpeech()
        comfy = os.getenv("NEXUS_COMFY_CONFIG")
        whisper = os.getenv("NEXUS_WHISPER_MODEL")
        self.images = ComfyImages(comfy) if comfy else ColorAssets()
        self.transcriber = FasterWhisperAligner(whisper) if whisper else ScriptAligner()
        self.renderer = FFmpegRenderer()
        self.muse = MuseProvider(self.store) if self.editorial else None
        self.experiment_policy = HookComparison()

    def publisher_for(self, workflow):
        return self.mock_publisher if workflow in {"intelligent_short", "creative_short", "autonomous_short", "muse_commercial"} else self.publisher

    def safe_path(self, relative):
        resolved = (self.store.root / relative).resolve()
        if not resolved.is_relative_to(self.store.root) or resolved == self.store.root:
            raise PermissionError("Path is outside configured workspace")
        return resolved

