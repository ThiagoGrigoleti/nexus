"""Production-only agent path. Editorial outputs require real inference."""
import json
import os
from pathlib import Path
import sys
import time
from typing import Literal

from pydantic import Field

from . import creative, creative_quality as quality, discovery, intelligence, neural_voice, workflow as legacy
from .creative_contracts import Direction, RoutedAssets
from .editorial import EditorialScript, Evidence, IntelligenceInput
from .engines import ScriptAligner
from .schemas import Analytics, Audio, Render, Scene, Subtitles, VideoSpec
from ...core.contracts import Approval, Record, Result, Task, Workflow
from ...core.runtime import PermanentFailure

Language = Literal["pt-BR", "en-US"]


class Input(IntelligenceInput):
    language: Language = "pt-BR"
    preset: Literal["economy"] = "economy"
    local_day: str | None = None


class ModelTrace(Record):
    provider: str
    model: str
    cost_micro_usd: int
    cache: bool
    tools: list[str]


class Pool(Record):
    sources: list[Evidence]
    retrieval_errors: list[str]


class Ranking(Record):
    ranked_ids: list[str] = Field(min_length=1, max_length=8)
    premise: str = Field(min_length=8, max_length=180)


class Selected(Record):
    source: Evidence
    premise: str
    trace: ModelTrace


class EvidenceNotes(Record):
    claims: list[str] = Field(min_length=2, max_length=5)
    uncertainty: str = Field(max_length=200)


class Research(EvidenceNotes):
    source: Evidence
    trace: ModelTrace


class Draft(Record):
    title: str = Field(min_length=8, max_length=75)
    hook: str = Field(min_length=32, max_length=100)
    explanation: str = Field(min_length=115, max_length=415)
    ending: str = Field(min_length=72, max_length=275)


class Script(EditorialScript):
    trace: ModelTrace


class PlanDraft(Record):
    composition: str = Field(min_length=8, max_length=150)
    approaches: list[str] = Field(min_length=3, max_length=3)


class BoardDraft(Record):
    explanation_heading: str = Field(min_length=5, max_length=42)
    ending_heading: str = Field(min_length=4, max_length=42)
    visual_beats: list[str] = Field(min_length=2, max_length=3)
    diagram: Literal["timeline","system","comparison"]


class DirectionRecord(Direction):
    trace: ModelTrace


class Board(VideoSpec):
    trace: ModelTrace


class EditorialVerdict(Record):
    supported: bool
    fluent: bool
    has_specific_hook: bool
    reasons: list[str] = Field(max_length=4)


class Review(EditorialVerdict):
    passed: bool
    checks: dict[str, bool]
    trace: ModelTrace


class VisionVerdict(Record):
    legible: bool
    coherent: bool
    relevant: bool
    distinct_shots: bool
    generic_appearance: bool
    observations: list[str] = Field(min_length=2, max_length=4)


class Gate(Record):
    passed: bool
    checks: dict[str, bool]
    sha256: str
    reasons: list[str]
    rubric: str
    trace: ModelTrace
    metrics: dict


class OperationReport(Record):
    source: str
    topic: str
    language: Language
    models: dict
    spend_micro_usd: int
    duration: float
    runtime_seconds: float
    voice: str
    subtitles: str
    status: Literal["ready_for_human_review"] = "ready_for_human_review"


class SimulatedPublication(Record):
    mode: Literal["dry_run"] = "dry_run"
    video_id: str
    private: Literal[True] = True



def call(context, prompt, data, schema, *, image=None):
    from ...core.gateway import RouteUnavailable

    try:
        result = context.app.gateway.complete(context, "cheap", prompt, data, schema, None, image=image)
    except RouteUnavailable as error:
        raise PermanentFailure("Required production model unavailable") from error
    if result.provider not in {"openrouter", "openai_compatible", "ollama"}:
        raise PermanentFailure("A real provider is mandatory in autonomous production")
    return result.data, ModelTrace(provider=result.provider, model=result.served_model or result.model,
                                   cost_micro_usd=result.micro_usd, cache=result.cached, tools=list(result.tools_used))


def discover(context):
    if not context.app.public_feeds:
        raise PermanentFailure("Public research is disabled")
    channel = intelligence.profile(context)
    sources, errors = discovery.discover(channel, context.raw["topic"], include_article=False)
    if len(sources) < 1:
        raise OSError("No feed candidates")
    return Pool(sources=sources, retrieval_errors=errors)


def select(context):
    pool = Pool.model_validate(context.previous("discover").data)
    with context.app.store.connect() as db:
        rows = db.execute("SELECT evidence_id,run_id,title FROM autonomous_topics").fetchall()
    own = next((row["evidence_id"] for row in rows if row["run_id"] == context.execution.id), None)
    prior = [row for row in rows if row["run_id"] != context.execution.id]
    candidates = [item for item in pool.sources if item.id == own or not any(
        row["evidence_id"] == item.id or discovery._similar(row["title"], item.title) for row in prior)]
    if not candidates:
        raise PermanentFailure("All discovered topics were already used")
    ranking, trace = call(context,
        "Rank ALL candidate IDs for a short educational story, using only the supplied title and evidence. "
        "Prefer a concrete mechanism, observation or consequence, without sensationalism. Put strongest first. "
        "Do not invent IDs. The premise is a generic editorial angle, not a scientific claim.",
        {"candidates": [{"id": item.id, "title": item.title, "excerpt": item.excerpt[:260]} for item in candidates]}, Ranking)
    context.check()
    with context.app.store.connect(True) as db:
        used = {row[0] for row in db.execute("SELECT evidence_id FROM autonomous_topics WHERE run_id<>?", (context.execution.id,))}
        ordered = [item for value in ranking.ranked_ids for item in candidates if item.id == value]
        chosen = next((item for item in (candidates if own else ordered) if item.id == own or (not own and item.id not in used)), None)
        if chosen is None:
            raise OSError("Ranked topics were invalid or taken by a concurrent run")
        db.execute("INSERT OR IGNORE INTO autonomous_topics VALUES (?,?,?)", (chosen.id, context.execution.id, chosen.title))
    return Selected(source=chosen, premise=ranking.premise, trace=trace)


def scout(context):
    selected = Selected.model_validate(context.previous("select").data)
    try:
        source = discovery.enrich(selected.source)
    except (ValueError, OSError):
        source = selected.source
    data, trace = call(context,
        "Act as research editor. List two to five factual assertions explicitly supported by this source. "
        "Do not convert plans or estimates into outcomes. State one material uncertainty or missing detail.",
        source.model_dump(mode="json"), EvidenceNotes)
    return Research(**data.model_dump(), source=source, trace=trace)


def writer(context):
    evidence = Research.model_validate(context.previous("research").data)
    language = context.raw["language"]
    draft, trace = call(context,
        f"Write original narration entirely in {language}, for a 30–55 second short. "
        "Return a title and three spoken passages: hook 12–16 words, explanation 48–56 words, ending 20–25 words. "
        "Use direct, natural phrasing and a concrete detail. Each proposition must be supported by the original source below. "
        "Do not copy phrasing, invent numbers, claim causation or imply a result the source only predicts. "
        "The ending gives context or a practical takeaway without adding facts. Do not mention the formatting requirements.",
        {"evidence": evidence.source.model_dump(), "scout_claims": evidence.claims,
         "uncertainty": evidence.uncertainty, "previous_issues": context.editorial_feedback().get("reasons", [])}, Draft)
    color = intelligence.profile(context).palette[0]
    captions = [draft.title, "Explicação" if language == "pt-BR" else "Explanation",
                "O que fica" if language == "pt-BR" else "The takeaway"]
    passages = [draft.hook, draft.explanation, draft.ending]
    return Script(title=draft.title, hook=draft.hook, description=f"{evidence.source.publisher}: {evidence.source.url}",
                  provider=trace.provider, model=trace.model, prompt_version="writer-4", cost_micro_usd=trace.cost_micro_usd,
                  evidence_id=evidence.source.id, trace=trace, scenes=[
                      Scene(heading=heading, voice=voice, color=color, kind=kind)
                      for heading, voice, kind in zip(captions, passages, ["hook", "explain", "close"], strict=True)])


def direction(context):
    script = Script.model_validate(context.previous("script").data)
    evidence = Research.model_validate(context.previous("research").data)
    profile = intelligence.profile(context)
    design, trace = call(context, "Act as creative director. Give one composition and exactly three shot approaches "
        "ordered hook, explanation and conclusion. Use diagrams and original graphics, and distinguish illustration from documented footage. "
        "Each approach should describe a specific visual subject and camera framing, without introducing factual claims.",
        {"niche":profile.niche,"title":script.title,"voices":[s.voice for s in script.scenes]}, PlanDraft)
    from .editorial import Plan
    info = Plan(topic=evidence.source.title, evidence_id=evidence.source.id, audience=profile.audience,
                angle=design.composition, experiment=profile.experiment, variant="question", channel=profile.id)
    plan = context.app.creative.direct(profile, script, info, evidence.source)
    plan.shot_list = [shot.model_copy(update={"composition": design.composition, "camera": approach})
                      for shot, approach in zip(plan.shot_list, design.approaches, strict=True)]
    return DirectionRecord(**plan.model_dump(), trace=trace)


def storyboard(context):
    script = Script.model_validate(context.previous("script").data)
    direction_record = DirectionRecord.model_validate(context.previous("direction").data)
    profile = intelligence.profile(context)
    language = context.raw["language"]
    board, trace = call(context, f"Write labels for a vertical explainer in {language}. "
        "Return two editorial headings and two or three diagram labels, each at most 23 characters. Choose timeline for a sequence, system for a mechanism, comparison for contrasts. "
        "Label concepts already supported by the narration, without introducing new dates, places or claims.",
        {"script": [s.voice for s in script.scenes], "direction": direction_record.shot_list[1].camera}, BoardDraft)
    scenes = list(script.scenes)
    scenes[1] = scenes[1].model_copy(update={"heading": board.explanation_heading,
                                        "beats": [beat[:23] for beat in board.visual_beats if len(beat.strip()) >= 2]})
    scenes[2] = scenes[2].model_copy(update={"heading": board.ending_heading})
    visual = profile.model_dump(mode="json") | {"diagram": board.diagram}
    if language == "en-US":
        visual["section_labels"] = ["OPENING", "EXPLANATION", "TAKEAWAY"]
    spec = Board(title=script.title, width=profile.width, height=1920 if profile.width==1080 else 1280,
                 scenes=scenes, language=language, visual_profile=visual, trace=trace)
    path = context.path("video-spec.json")
    path.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
    return Result(spec, {"video_spec": path})


def review(context):
    script = Script.model_validate(context.previous("script").data)
    scene_spec = Board.model_validate(context.previous("storyboard").data)
    evidence = Research.model_validate(context.previous("research").data)
    text = " ".join(s.voice for s in script.scenes)
    data, trace = call(context, "Act as a skeptical factual reviewer. A supported verdict requires every factual statement "
        "in narration and on-screen labels to be supported by the supplied original source. Reject invented numbers and "
        f"claims of causation. Check that narration is fluent {context.raw['language']}, with a specific hook. "
        "If something requires correction, give concise actionable reasons. Do not penalize editorial questions or general framing.",
        {"evidence": evidence.source.model_dump(), "title":script.title,
         "narration":[s.voice for s in script.scenes], "labels":[[s.heading,*s.beats] for s in scene_spec.scenes]}, EditorialVerdict)
    checks = {"factual": data.supported, "language": data.fluent, "specific_hook": data.has_specific_hook,
              "spoken_length": 57 <= len(text.split()) <= 100}
    passed = all(checks.values())
    return Result(Review(**data.model_dump(), checks=checks, passed=passed, trace=trace),
                  retry_from=None if passed else "script")


def acquire(context):
    return creative.acquire(context, spec_type=Board, direction_type=DirectionRecord)


def narration(context):
    board = Board.model_validate(context.previous("storyboard").data)
    voice = DirectionRecord.model_validate(context.previous("direction").data).style.voice
    return neural_voice.audio(context, board, voice)


def subtitles(context):
    spec = Board.model_validate(context.previous("storyboard").data)
    sound = Audio.model_validate(context.previous("narration").data)
    paths = [context.file("narration", f"audio_{i}") for i in range(len(sound.durations))]
    aligner = context.app.transcriber
    cues, fraction = [], 0.0
    if hasattr(aligner, "model"):
        input_path = context.path("recognition.json")
        input_path.write_text(json.dumps({"model": str(aligner.model), "files": [str(p) for p in paths],
                               "language": spec.language.split("-")[0]}), encoding="utf-8")
        try:
            raw = json.loads(context.command([sys.executable, str(Path(__file__).with_name("local_asr.py")), str(input_path)]))
            cues, fraction = neural_voice.align_script(spec, sound.durations, raw)
        except (OSError, ValueError, KeyError):
            cues = []
        input_path.unlink(missing_ok=True)
    effective = bool(cues) and fraction >= .55
    if not effective:
        cues = ScriptAligner().align(spec, sound.durations)
    srt = context.path("subtitles.srt")
    rows = [f"{i}\n{legacy._srt_time(c.start)} --> {legacy._srt_time(c.end)}\n{c.text}" for i, c in enumerate(cues, 1)]
    srt.write_text("\n\n".join(rows)+"\n", encoding="utf-8")
    alignment = context.path("alignment.json")
    alignment.write_text(json.dumps({"recognized_script_word_fraction":fraction,"original_script_preserved": True,
                                     "used_acoustic_timestamps":effective}), encoding="utf-8")
    return Result(Subtitles(engine="faster-whisper-local" if effective else "script-aligned-v1", cues=cues),
                  {"srt":srt,"alignment":alignment})


def render(context):
    return creative.render(context, baseline_enabled=False, spec_type=Board)


def qa(context):
    render_meta = Render.model_validate(context.previous("render").data)
    video = context.file("render", "video")
    assets = RoutedAssets.model_validate(context.previous("assets").data)
    spoken = Audio.model_validate(context.previous("narration").data)
    captions = Subtitles.model_validate(context.previous("subtitles").data)
    source = Research.model_validate(context.previous("research").data)
    review_data = context.previous("review").data
    marks, offset = [], 0.0
    for duration in spoken.durations:
        marks.append(offset+duration*.56)
        offset += duration+.35
    thumbnails, optical = quality.sample_frames(context, video, marks, "qa")
    sheet = context.path("contact-sheet.jpg")
    context.command(["ffmpeg","-v","error","-nostdin","-y","-framerate","1","-i","qa-%d.jpg","-frames:v","1",
                     "-vf","tile=3x1:padding=8:margin=8:color=0x121820",sheet.name])
    measured = {"file":quality.media_info(context,video),"audio":quality.measure_audio(context,video),"visual":optical}
    integrity = legacy.fingerprint(video) == render_meta.sha256
    checks = quality.evaluate(measured, grounded=review_data["passed"],
             media_rights=all(use.candidate.reviewed and use.candidate.license and use.candidate.attribution and
                              legacy.fingerprint(context.file("assets", use.artifact)) == use.sha256 for use in assets.media),
             relevance=all(len(use.match_terms)>=2 for use in assets.media),
             caption_timing=bool(captions.cues) and abs(measured["file"]["duration"]-offset)<.6 and
             captions.cues[-1].end<=measured["file"]["duration"]+.12 and all(len(c.text)<=45 for c in captions.cues))
    checks["intact"] &= integrity
    visual, trace = call(context, "You are reviewing 3 sampled frames of a vertical short, shown left to right in a contact sheet. "
       "Comment concretely on visible text, graph labels, relevance, legibility, composition, variety and generic appearance. "
       "Do not assume you can see the rest of the video or hear it. Relevant diagrams can substitute for documentary footage. "
       "Mark legible false only if type at this supplied size or layout is substantially broken, and coherent false if frames do not form an intelligible series.",
       {"topic":source.source.title, "sampling_seconds":marks}, VisionVerdict, image=sheet.read_bytes())
    measured["visual_review"] = visual.model_dump()
    checks["visual_coherence"] = visual.coherent and visual.legible
    checks["acoustic_alignment"] = captions.engine == "faster-whisper-local"
    passed = quality.passes(checks) and checks["visual_coherence"] and (
        checks["acoustic_alignment"] or not hasattr(context.app.transcriber, "model"))
    failed = [key for key,value in checks.items() if not value]
    result = Gate(passed=passed,checks=checks,sha256=render_meta.sha256,reasons=failed,rubric="anti-slop-2",
                  trace=trace,metrics=measured)
    step = "subtitles" if set(failed) & {"caption_timing", "acoustic_alignment"} else "storyboard" if "visual_coherence" in failed else "render"
    return Result(result, {"contact_sheet":sheet, **{f"frame_{i}":p for i,p in enumerate(thumbnails,1)}},
                  retry_from=None if passed else step)


def report(context):
    research = Research.model_validate(context.previous("research").data)
    traces = {}
    with context.app.store.connect() as db:
        started = db.execute("SELECT created FROM runs WHERE id=?",(context.execution.id,)).fetchone()[0]
    for name in ("select","research","script","direction","storyboard","review","qa"):
        traces[name] = context.previous(name).data["trace"]
    return OperationReport(source=research.source.url,topic=research.source.title,language=context.raw["language"],
                           models=traces,spend_micro_usd=context.app.store.run_cost(context.execution.id),
                           duration=context.previous("render").data["duration"],runtime_seconds=round(time.time()-started,2),
                           voice=context.previous("narration").data["engine"],subtitles=context.previous("subtitles").data["engine"])

def simulate(context):
    approval = Approval.model_validate(context.previous("approval").data)
    rendered = Render.model_validate(context.previous("render").data)
    verdict = Gate.model_validate(context.previous("qa").data)
    if approval.destination != "mock" or not verdict.passed or rendered.sha256 != verdict.sha256:
        raise PermanentFailure("Simulation requires an approved asset")
    file = context.file("render", "video")
    if legacy.fingerprint(file) != rendered.sha256:
        raise PermanentFailure("Simulation asset changed since approval")
    publisher = context.app.mock_publisher
    store = context.app.store
    receipt = store.publication(context.execution, context.token, "mock", rendered.sha256)
    if receipt is None:
        receipt = {"video_id": publisher.publish(file, "NEXUS", "", None, rendered.sha256)}
        store.confirm_publication(context.execution.operation, "mock", rendered.sha256, receipt)
    return SimulatedPublication(**receipt)


def workflow():
    return Workflow("autonomous_short", Input, (
        Task("discover","scout",Pool,discover,attempts=2,timeout=60),
        Task("select","director",Selected,select,attempts=2,timeout=110),
        Task("research","scout",Research,scout,attempts=2,timeout=100),
        Task("script","writer",Script,writer,attempts=2,timeout=120),
        Task("direction","creative_director",DirectionRecord,direction,attempts=2,timeout=100),
        Task("storyboard","producer",Board,storyboard,attempts=2,timeout=100),
        Task("review","critic",Review,review,attempts=2,timeout=100),
        Task("assets","producer",RoutedAssets,acquire,attempts=2,timeout=120),
        Task("narration","producer",Audio,narration,attempts=2,timeout=150),
        Task("subtitles","producer",Subtitles,subtitles,attempts=2,timeout=150),
        Task("render","producer",Render,render,attempts=2,timeout=420),
        Task("qa","visual_critic",Gate,qa,attempts=2,timeout=150),
        Task("operation_report","director",OperationReport,report),
        Task("approval","critic",Approval,None),
        Task("publishing_queue","producer",SimulatedPublication,simulate),
    ))

