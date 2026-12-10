import json
import os
from pathlib import Path
import shutil
from typing import Literal

from pydantic import Field

from . import creative_quality as quality, intelligence as phase2, workflow as legacy
from .asset_router import AssetRouter
from .creative_contracts import CreativeInput, Direction, Estimate, RoutedAssets, Shot, StyleBible
from .discovery import words
from .editorial import Critique, Discovery, EditorialScript, Gate, IntelligenceInput, NarratedDraft, Plan
from .schemas import Analytics, Audio, Publication, Render, Subtitles, VideoSpec
from ...core.contracts import Approval, Record, Result, Task, Tool, Workflow


class CreativeGate(Gate):
    rubric: str
    comparison: dict
    human_review: list[str]


class TermsInput(Record):
    text: str = Field(min_length=3, max_length=400)


class ScoutSignal(Record):
    category: Literal["tecnologia", "ciência", "história", "outra"]


class ScoutToolChoice(TermsInput):
    tool: Literal["inspect_terms"]


class InferenceSignal(Record):
    data: dict
    provider: str
    model: str
    served_model: str | None = None


def scout_tool():
    return Tool("inspect_terms", "Tokenize the story subject supplied as text.", TermsInput,
                lambda item: {"terms": sorted(words(item.text))[:16]}, model_safe=True)


class CreativeDirector:
    def __init__(self, app, config: Path):
        self.config = json.loads(config.read_text(encoding="utf-8"))
        self.router = AssetRouter(app, config.with_name("creative_assets.json"))
        self.text_limits = app.gateway.config.workflow_run_limits

    def style(self, profile):
        styles = self.config["styles"]
        values = styles.get(profile.id, styles["history-philosophy" if profile.layout == "archive" else "tech-science"])
        return StyleBible.model_validate(values)

    def estimate(self, preset):
        policy = self.config["presets"][preset]
        return Estimate(preset=preset, textual_ceiling_micro_usd=self.text_limits.get("creative_short", 250_000),
                        audiovisual_micro_usd=0, premium_requires_approval=policy["premium"], providers=policy["providers"])

    def direct(self, channel, script, plan, source):
        style = self.style(channel)
        jobs = ("hook", "evidence", "resolution")
        points = ("Abrir uma pergunta específica", "Mostrar o mecanismo ou documento", "Fechar com a consequência")
        shots = [Shot(
            scene=index, kind=job, narrative=points[index], composition=style.composition,
            camera=("aproximação controlada", "recorte de evidência", "quadro estabilizado")[index],
            lighting=style.lighting, sound=("sinal breve", "voz sem áudio de arquivo", "sinal de resolução")[index],
            reference=source.url, target_seconds=round(len(scene.voice.split()) / 2.35 + 0.35, 1),
            media_query=" ".join([plan.topic, scene.heading, scene.voice, *scene.beats]),
        ) for index, (job, scene) in enumerate(zip(jobs, script.scenes, strict=True))]
        return Direction(concept=script.title, narrative=style.rhythm, palette=channel.palette,
                         style=style, shot_list=shots)


def direction(context):
    script = EditorialScript.model_validate(context.previous("script").data)
    plan = Plan.model_validate(context.previous("brief").data)
    return context.app.creative.direct(phase2.profile(context), script, plan, phase2.anchor(context, plan))


def storyboard(context):
    original = phase2.producer(context).record
    direction_record = Direction.model_validate(context.previous("direction").data)
    profile = original.visual_profile | {"voice": direction_record.style.voice.voice,
                                         "voice_profile": direction_record.style.voice.model_dump()}
    spec = original.model_copy(update={"visual_profile": profile})
    file = context.path("video-spec.json")
    file.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
    return Result(spec, {"video_spec": file})


def acquire(context, *, spec_type=VideoSpec, direction_type=Direction):
    spec = spec_type.model_validate(context.previous("storyboard").data)
    direction_record = direction_type.model_validate(context.previous("direction").data)
    policy = context.app.creative.config["presets"][context.raw["preset"]]
    routed, paths = context.app.creative.router.prepare(context, spec, direction_record, policy["providers"])
    if not paths and policy["local_generation"] and os.getenv("NEXUS_COMFY_CONFIG"):
        local, local_paths = context.app.images.prepare(context, spec)
        # ComfyUI outputs are labeled synthetic and use the reviewed local workflow license.
        from .creative_contracts import Candidate, MediaUse
        for index, key in local.backgrounds.items():
            path = local_paths[key]
            candidate = Candidate(id=f"comfy-scene-{index}", provider="comfyui", title=spec.scenes[index].heading,
                                  terms=[], kind="image", origin="comfyui-local", author="NEXUS / workflow local",
                                  license=local.license or "", rights_url="", attribution=local.provenance or "",
                                  reviewed=bool(local.license and local.provenance), caption="ILUSTRAÇÃO SINTÉTICA",
                                  context="Visual conceitual gerado localmente.")
            routed.media.append(MediaUse(scene=index, candidate=candidate, artifact=key,
                                         sha256=legacy.fingerprint(path), match_terms=["proveniência local"]))
        paths = local_paths
    if policy["premium"]:
        occupied = {item.scene for item in routed.media}
        for use, downloaded in context.app.creative_spend.ready_media(context.execution.id):
            if use.scene in occupied:
                continue
            output = context.path(use.artifact + ".mp4")
            shutil.copyfile(downloaded, output)
            routed.media.append(use)
            paths[use.artifact] = output
    provenance = context.path("asset-manifest.json")
    provenance.write_text(routed.model_dump_json(indent=2), encoding="utf-8")
    return Result(routed, paths | {"asset_manifest": provenance})


def render(context, *, baseline_enabled=True, spec_type=VideoSpec):
    spec = spec_type.model_validate(context.previous("storyboard").data)
    audio = Audio.model_validate(context.previous("narration").data)
    assets = RoutedAssets.model_validate(context.previous("assets").data)
    subtitles = Subtitles.model_validate(context.previous("subtitles").data)
    clips = [(context.file("narration", f"audio_{index}"), duration) for index, duration in enumerate(audio.durations)]
    baseline_files, baseline_data = {}, {}
    if baseline_enabled:
        with quality.resources() as baseline_resources:
            baseline, baseline_engine = context.app.renderer.render(context, spec, assets.colors, clips, subtitles.cues, {})
        baseline_files["baseline"] = baseline.rename(context.path("baseline-v2.mp4"))
        baseline_data["A"] = baseline_resources | {"engine": baseline_engine}
    shots = [{"caption": ""} for _ in spec.scenes]
    backgrounds = {}
    for use in assets.media:
        shots[use.scene]["caption"] = use.candidate.caption
        shots[use.scene]["in_seconds"] = use.candidate.in_seconds
        shots[use.scene]["contain"] = use.candidate.kind == "image"
        backgrounds[use.scene] = context.file("assets", use.artifact)
    creative = spec.model_copy(update={"creative": {"shots": shots}})
    with quality.resources() as creative_resources:
        final, engine = context.app.renderer.render(context, creative, assets.colors, clips, subtitles.cues, backgrounds)
    final = final.rename(context.path("creative-v3.mp4"))
    file = context.path("render-metrics.json")
    file.write_text(json.dumps(baseline_data | {"B": creative_resources | {"engine": engine},
                                "same_narration_sha256": [legacy.fingerprint(path) for path, _ in clips],
                                "subtitle_engine": subtitles.engine, "render_failures": 0}, indent=2), encoding="utf-8")
    info = quality.media_info(context, final)
    return Result(Render(engine=engine, duration=info["duration"], sha256=legacy.fingerprint(final)),
                  {"video": final, "measurements": file} | baseline_files)


def compare(context):
    asset_input = RoutedAssets.model_validate(context.previous("assets").data)
    editorial = context.previous("review").data
    render_meta = Render.model_validate(context.previous("render").data)
    cues = Subtitles.model_validate(context.previous("subtitles").data).cues
    audio = Audio.model_validate(context.previous("narration").data)
    result = json.loads(context.file("render", "measurements").read_text(encoding="utf-8"))
    shutter = []
    offset = 0
    for duration in audio.durations:
        shutter.append(offset + duration * 0.58)
        offset += duration + 0.35
    combined = {}
    for name, key in (("A", "baseline"), ("B", "video")):
        video = context.file("render", key)
        thumbnails, optical = quality.sample_frames(context, video, shutter, name)
        for index, frame in enumerate(thumbnails, start=1):
            combined[f"{name.lower()}_frame_{index}"] = frame
        info = quality.media_info(context, video)
        result[name].update(file=info, visual=optical, audio=quality.measure_audio(context, video),
                            asset_count=len(asset_input.media) if name == "B" else 0)
        result[name]["checks"] = quality.evaluate(result[name],
            grounded=editorial["passed"] and not editorial.get("unverified"),
            media_rights=all(use.candidate.reviewed and use.candidate.license and use.candidate.attribution
                             and legacy.fingerprint(context.file("assets", use.artifact)) == use.sha256
                             for use in asset_input.media) if name == "B" else True,
            relevance=all(len(use.match_terms) >= 2 or use.candidate.provider in {"comfyui", "higgsfield"}
                          for use in asset_input.media) if name == "B" else True,
            caption_timing=bool(cues) and abs(info["duration"] - offset) < 0.6 and cues[-1].end <= info["duration"] + 0.12
                           and all(0.14 <= cue.end - cue.start and len(cue.text) <= 42 for cue in cues))
    checks = result["B"]["checks"]
    checks["intact"] &= legacy.fingerprint(context.file("render", "video")) == render_meta.sha256
    exposures = [quality.exposed_insert(context, context.file("render", "video"), shutter[use.scene])
                 for use in asset_input.media if use.candidate.kind == "video"]
    result["B"]["insert_exposure"] = exposures
    checks["visible_content"] &= all(frame["lit_fraction"] >= 0.24 and frame["contrast"] >= 10 for frame in exposures)
    result["visual_reference_seconds"] = shutter
    result["editorial"] = {"material": "mesmo roteiro, voz e tempos de legenda", "source_gate": editorial["assessor"],
                           "asset_notes": asset_input.notes, "target": "Melhoria visual; sem comparação de audiência."}
    report = context.path("comparison.json")
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    sheet = context.path("contact-sheet.jpg")
    for index, original in enumerate(combined.values(), start=1):
        original.rename(context.path(f"tile-{index}.jpg"))
    context.command(["ffmpeg", "-v", "error", "-nostdin", "-y", "-framerate", "1", "-i", "tile-%d.jpg",
                     "-frames:v", "1", "-vf", "tile=3x2:padding=8:margin=8:color=0x121820", sheet.name])
    for index in range(1, 7):
        context.path(f"tile-{index}.jpg").unlink()
    failed = [name for name, ok in checks.items() if not ok]
    record = CreativeGate(passed=quality.passes(checks), checks=checks, sha256=render_meta.sha256,
                          score=round(100 * sum(checks.values()) / len(checks)), reasons=failed,
                          assessor="deterministic-render+human", rubric=quality.RUBRIC_VERSION, comparison=result,
                          human_review=["naturalidade da voz e pronúncia", "continuidade narrativa",
                                        "relação temporal entre imagem e fala", "legibilidade perceptiva e decisão de publicar"])
    retry = "assets" if {"asset_rights", "relevant_assets"} & set(failed) else "subtitles" if "caption_timing" in failed else "render"
    return Result(record, {"contact_sheet": sheet, "comparison": report}, None if record.passed else retry)


def infer_scout(context):
    source = Discovery.model_validate(context.previous("research").data).evidence[0]
    fallback = {"category": "outra"}
    result = context.app.gateway.complete(context, "cheap",
        "Classifique a fonte. Use inspect_terms uma vez quando a ferramenta estiver disponível. Um motor aeronáutico experimental pertence a tecnologia.",
        {"title": source.title, "excerpt": source.excerpt[:400]},
        ScoutSignal, fallback, ("inspect_terms",))
    tool_outcome = list(result.tools_used)
    tool_mode = "native" if tool_outcome else "none"
    if result.provider == "mock":
        selection = context.app.gateway.complete(context, "cheap",
            "Preserve the exact text and set tool to inspect_terms to request the only available tool.",
            {"text": source.title}, ScoutToolChoice, {"tool": "inspect_terms", "text": source.title})
        tool_data = {}
        if selection.provider != "mock" and selection.data.tool in context.agent.tools:
            requested = next(tool for tool in context.operation.tools if tool.name == selection.data.tool and tool.model_safe)
            context.check()
            tool_data = requested.invoke(TermsInput(text=selection.data.text))
            tool_outcome.append(requested.name)
            tool_mode = "structured_dispatch"
        result = context.app.gateway.complete(context, "cheap",
            "Classifique a fonte em tecnologia, ciência, história ou outra. Um motor experimental é tecnologia.",
            {"title": source.title, "tool_result": tool_data}, ScoutSignal, fallback)
    return InferenceSignal(data=result.data.model_dump() | {"evidence_id": source.id,
                           "tools_used": tool_outcome, "tool_mode": tool_mode}, provider=result.provider, model=result.model,
                           served_model=result.served_model)


def infer_writer(context):
    source = Discovery.model_validate(context.previous("research").data).evidence[0]
    fallback = {"title": "Rascunho de teste", "hook": "Como ler o resultado de um ensaio de laboratório?",
                "explanation": "O acervo descreve uma etapa de pesquisa e indica possibilidades para a etapa seguinte.",
                "ending": "Leia o relatório para avaliar o alcance das conclusões."}
    result = context.app.gateway.complete(context, "cheap",
        "Escreva um rascunho original em português brasileiro baseado apenas na fonte. Use frases curtas. "
        "Campos: title (até 70), hook (até 95), explanation (80-180), ending (30-110).",
        {"title": source.title, "excerpt": source.article_excerpt[:650] or source.excerpt[:650]},
        NarratedDraft, fallback)
    verdict = phase2.portuguese_proxy(" ".join([result.data.hook, result.data.explanation, result.data.ending]))
    return InferenceSignal(data=result.data.model_dump() | {"portuguese_proxy_ok": verdict},
                           provider=result.provider, model=result.model, served_model=result.served_model)


def infer_critic(context):
    source = Discovery.model_validate(context.previous("research").data).evidence[0]
    result = context.app.gateway.complete(context, "cheap",
        "Compare o rascunho ao trecho. supported só se não acrescenta fato sem evidência. Julgue se o português é natural e há narrativa. Seja crítico.",
        {"excerpt": source.article_excerpt[:700] or source.excerpt[:700], "draft": context.previous("infer_writer").data["data"]},
        Critique, {"supported": False, "natural_portuguese": False, "narrative": False, "note": "Fixture sem avaliação real"})
    return InferenceSignal(data=result.data.model_dump(), provider=result.provider, model=result.model,
                           served_model=result.served_model)


def workflows():
    shared = phase2.workflows()[0].tasks
    creative = (
        *shared[:5],
        Task("direction", "director", Direction, direction),
        Task("storyboard", "producer", VideoSpec, storyboard),
        Task("assets", "producer", RoutedAssets, acquire, timeout=360),
        Task("narration", "producer", Audio, legacy.narration, timeout=120),
        Task("subtitles", "producer", Subtitles, legacy.subtitles, timeout=120),
        Task("render", "producer", Render, render, timeout=480),
        Task("qa", "critic", CreativeGate, compare, timeout=120),
        Task("approval", "critic", Approval, None),
        Task("publishing_queue", "producer", Publication, legacy.publishing_queue),
        Task("analytics", "director", Analytics, legacy.analytics),
        Task("strategy_feedback", "director", legacy.StrategyFeedback, phase2.experiment),
    )
    qualification = (
        *shared[:2],
        Task("infer_scout", "scout", InferenceSignal, infer_scout, timeout=100),
        Task("infer_writer", "writer", InferenceSignal, infer_writer, timeout=100),
        Task("infer_critic", "critic", InferenceSignal, infer_critic, timeout=100),
    )
    return Workflow("creative_short", CreativeInput, creative), Workflow("creative_probe", IntelligenceInput, qualification)

