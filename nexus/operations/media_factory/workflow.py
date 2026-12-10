import hashlib
import json
import statistics
import textwrap
from typing import Protocol

from .engines import probe
from .schemas import (Analytics, Assets, Audio, Brief, MediaInput, Publication, Quality, Render,
                      Research, Script, ScriptDraft, Strategy, Subtitles, VideoSpec)
from ...core.contracts import Agent, Approval, Operation, Result, Task, Workflow
from ...core.runtime import PermanentFailure


class ExperimentPolicy(Protocol):
    def propose(self, rows: list[Analytics]) -> str: ...


class HookComparison:
    def propose(self, rows):
        if len(rows) < 2:
            return "Produzir outro short educativo para iniciar uma comparação de hooks."
        return "Alternar hook em pergunta e hook em afirmação, mantendo formato e duração próximos."


def research(ctx):
    request = MediaInput.model_validate(ctx.raw)
    return Research(topic=request.topic, notes=request.summary, sources=request.sources)


def brief(ctx):
    notes = Research.model_validate(ctx.previous("research").data)
    return Brief(topic=notes.topic, angle=notes.notes, audience="Público geral")


def script(ctx):
    plan = Brief.model_validate(ctx.previous("brief").data)
    evidence = Research.model_validate(ctx.previous("research").data)
    chunks = textwrap.wrap(plan.angle, width=156, max_lines=3, placeholder="…")
    if not chunks:
        raise PermanentFailure("Topic summary is empty")
    hook = plan.topic.strip()
    fixture = {
        "title": hook, "description": plan.angle, "hook": hook,
        "scenes": [{"heading": hook, "voice": f"Vamos entender {hook.rstrip('.!?')}.", "color": "143448"},
                   *[{"heading": ["Como funciona", "Na prática", "O que lembrar"][index],
                      "voice": part.ljust(3, "."), "color": ["242450", "234536", "472D41"][index]}
                     for index, part in enumerate(chunks)]],
    }
    completion = ctx.app.gateway.complete(
        ctx, "standard",
        "Write a concise educational short in Brazilian Portuguese. Use only facts provided in the editorial data. "
        "Use 2 to 4 scenes. Each voice field must be a single plain-text narration without markup.",
        {"brief": plan.model_dump(mode="json"), "research": evidence.model_dump(mode="json")},
        ScriptDraft, fixture,
    )
    return Script(**completion.data.model_dump(), provider=completion.provider, model=completion.model,
                  cost_micro_usd=completion.micro_usd)


def review(ctx):
    draft = Script.model_validate(ctx.previous("script").data)
    checks = {"nonempty_text": all(scene.voice.strip() and scene.heading.strip() for scene in draft.scenes),
              "plain_text": all(not any(ord(ch) < 32 for ch in scene.voice) for scene in draft.scenes),
              "scene_count": 2 <= len(draft.scenes) <= 4}
    if not all(checks.values()):
        raise PermanentFailure("Editorial structure check failed")
    return Quality(passed=True, checks=checks, sha256="")


def storyboard(ctx):
    draft = Script.model_validate(ctx.previous("script").data)
    spec = VideoSpec(title=draft.title, scenes=draft.scenes)
    file = ctx.path("video-spec.json")
    file.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
    return Result(spec, {"video_spec": file})


def assets(ctx):
    spec = VideoSpec.model_validate(ctx.previous("storyboard").data)
    record, files = ctx.app.images.prepare(ctx, spec)
    return Result(record, files)


def narration(ctx):
    spec = VideoSpec.model_validate(ctx.previous("storyboard").data)
    voice = (spec.visual_profile or {}).get("voice", "auto")
    options = (spec.visual_profile or {}).get("voice_profile")
    clips = [ctx.app.speech.synthesize(ctx, scene.voice, index, voice, options) if options else
             ctx.app.speech.synthesize(ctx, scene.voice, index, voice) for index, scene in enumerate(spec.scenes)]
    for name in ("speech.ps1", "speech.txt"):
        ctx.path(name).unlink(missing_ok=True)
    return Result(Audio(engine=ctx.app.speech.version, durations=[duration for _, duration in clips]),
                  {f"audio_{index}": path for index, (path, _) in enumerate(clips)})


def subtitles(ctx):
    spec = VideoSpec.model_validate(ctx.previous("storyboard").data)
    audio = Audio.model_validate(ctx.previous("narration").data)
    paths = [ctx.file("narration", f"audio_{index}") for index in range(len(audio.durations))]
    cues = ctx.app.transcriber.align(spec, audio.durations, ctx, paths)
    file = ctx.path("subtitles.srt")
    entries = [f"{index}\n{_srt_time(cue.start)} --> {_srt_time(cue.end)}\n{cue.text}"
               for index, cue in enumerate(cues, start=1)]
    file.write_text("\n\n".join(entries) + "\n", encoding="utf-8")
    return Result(Subtitles(engine=ctx.app.transcriber.version, cues=cues), {"srt": file})


def _srt_time(seconds):
    total = round(seconds * 1000)
    return f"{total // 3600000:02}:{total // 60000 % 60:02}:{total // 1000 % 60:02},{total % 1000:03}"


def fingerprint(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def render(ctx):
    spec = VideoSpec.model_validate(ctx.previous("storyboard").data)
    audio = Audio.model_validate(ctx.previous("narration").data)
    asset_spec = Assets.model_validate(ctx.previous("assets").data)
    cues = Subtitles.model_validate(ctx.previous("subtitles").data).cues
    clips = [(ctx.file("narration", f"audio_{index}"), duration) for index, duration in enumerate(audio.durations)]
    backgrounds = {index: ctx.file("assets", name) for index, name in asset_spec.backgrounds.items()}
    video, engine = ctx.app.renderer.render(ctx, spec, asset_spec.colors, clips, cues, backgrounds)
    duration = float(probe(ctx, video)["format"]["duration"])
    return Result(Render(engine=engine, duration=duration, sha256=fingerprint(video)), {"video": video})


def qa(ctx):
    path = ctx.file("render", "video")
    rendered = Render.model_validate(ctx.previous("render").data)
    streams = probe(ctx, path)["streams"]
    checks = {
        "vertical_h264": any(stream.get("codec_name") == "h264" and stream.get("width") == 720
                             and stream.get("height") == 1280 and stream.get("r_frame_rate") == "30/1" for stream in streams),
        "aac": any(stream.get("codec_name") == "aac" for stream in streams),
        "short_duration": 0 < rendered.duration <= 60,
        "checksum": fingerprint(path) == rendered.sha256,
        "captions": bool(ctx.previous("subtitles").data["cues"]),
    }
    if not all(checks.values()):
        raise PermanentFailure("Technical QA failed")
    return Quality(passed=True, checks=checks, sha256=rendered.sha256)


def publishing_queue(ctx):
    approval = Approval.model_validate(ctx.previous("approval").data)
    raw_quality = ctx.previous("qa").data
    quality = Quality.model_validate({key: raw_quality[key] for key in Quality.model_fields})
    video = ctx.file("render", "video")
    digest = fingerprint(video)
    if not quality.passed or quality.sha256 != digest or approval.decision != "approved":
        raise PermanentFailure("Approved QA checksum is invalid")
    publisher = ctx.app.publisher_for(ctx.execution.workflow)
    if approval.destination != publisher.channel:
        raise PermanentFailure("The destination changed after approval")
    live = publisher.channel == "youtube"
    raw_script = ctx.previous("script").data
    draft = Script.model_validate({key: raw_script[key] for key in Script.model_fields})
    publish_at = ctx.raw.get("publish_at")
    if live:
        publisher.validate_upload(video, draft.title, draft.description, publish_at)
    store = ctx.app.store
    receipt = store.publication(ctx.execution, ctx.token, publisher.channel, digest)
    if receipt is None:
        ctx.check()
        receipt = {"video_id": publisher.publish(video, draft.title, draft.description, publish_at, digest)}
        store.confirm_publication(ctx.execution.operation, publisher.channel, digest, receipt)
    rendered = Render.model_validate(ctx.previous("render").data)
    result = Publication(
        mode="youtube" if live else "dry_run", video_id=receipt["video_id"], exports=["tiktok", "instagram"],
        topic=(ctx.raw["topic"] or draft.title)[:100], format="educational_short", hook=draft.hook, duration=rendered.duration,
        versions={"model": draft.model, "provider": draft.provider, "prompt": draft.prompt_version,
                  "renderer": rendered.engine, "assets": ctx.previous("assets").data["engine"],
                  "speech": ctx.previous("narration").data["engine"], "subtitles": ctx.previous("subtitles").data["engine"]},
        cost_micro_usd=store.run_cost(ctx.execution.id),
    )
    file = ctx.path("export.json")
    file.write_text(json.dumps({
        "targets": result.exports, "mode": result.mode, "title": draft.title,
        "description": draft.description, "requested_publish_at": publish_at,
        "video_artifact_id": ctx.previous("render").id, "sha256": digest
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return Result(result, {"export_manifest": file})


def analytics(ctx):
    publication = Publication.model_validate(ctx.previous("publishing_queue").data)
    if publication.mode == "youtube":
        data = ctx.app.store.recall(ctx.operation.name, "semantic")
        match = next((row["value"] for row in data if row["key"] == f"analytics:{publication.video_id}"), None)
        if match is None:
            raise PermanentFailure("Import a complete seven-day YouTube Analytics window before replaying")
        return Analytics(source="youtube", format=publication.format, **match)
    return Analytics(views=100, average_view_seconds=round(publication.duration * 0.62, 2),
                     format=publication.format, synthetic_scenario="short-fixture-v1")


def strategy_feedback(ctx):
    current = Analytics.model_validate(ctx.previous("analytics").data)
    rows = [current]
    for item in ctx.app.store.recall(ctx.operation.name, "episodic"):
        if item["key"] == ctx.execution.id:
            continue
        previous = item["value"]["result"].get("observation")
        if previous:
            record = Analytics.model_validate(previous)
            if (record.source, record.format, record.window_days) == (current.source, current.format, current.window_days):
                rows.append(record)
    result = Strategy(cohort=len(rows), mean_views=round(statistics.mean(row.views for row in rows), 2),
                      mean_watch_seconds=round(statistics.mean(row.average_view_seconds for row in rows), 2),
                      next_experiment=ctx.app.experiment_policy.propose(rows))
    return StrategyFeedback(**result.model_dump(), observation=current)


class StrategyFeedback(Strategy):
    observation: Analytics


def plugin():
    from .intelligence import workflows
    from .creative import scout_tool, workflows as creative_workflows
    from .autonomous import workflow as autonomous_workflow
    from .muse_render import editorial_workflow as muse_editorial_workflow, workflow as muse_workflow

    return Operation("media_factory", (
        Agent("director", "Estratégia e experimentos"),
        Agent("scout", "Pesquisa e registro de fontes", frozenset({"inspect_terms"})),
        Agent("writer", "Roteiro, hook e metadados"),
        Agent("producer", "Storyboard e produção audiovisual"),
        Agent("creative_director", "Direção de fotografia e narrativa"),
        Agent("visual_critic", "Avaliação multimodal de frames publicados localmente"),
        Agent("critic", "Revisão editorial estrutural e QA técnico"),
        Agent("engineer", "Manutenção externa em branch isolada"),
    ), (Workflow("short", MediaInput, (
        Task("research", "scout", Research, research),
        Task("brief", "director", Brief, brief),
        Task("script", "writer", Script, script, timeout=55),
        Task("review", "critic", Quality, review),
        Task("storyboard", "producer", VideoSpec, storyboard),
        Task("assets", "producer", Assets, assets),
        Task("narration", "producer", Audio, narration, timeout=90),
        Task("subtitles", "producer", Subtitles, subtitles),
        Task("render", "producer", Render, render, timeout=180),
        Task("qa", "critic", Quality, qa),
        Task("approval", "critic", Approval, None),
        Task("publishing_queue", "producer", Publication, publishing_queue, timeout=110),
        Task("analytics", "director", Analytics, analytics),
        Task("strategy_feedback", "director", StrategyFeedback, strategy_feedback),
    )), *workflows(), *creative_workflows(), autonomous_workflow(), muse_workflow(), muse_editorial_workflow()),
                     tools=(scout_tool(),))

