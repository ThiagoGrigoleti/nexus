import json

from ...core.contracts import Approval, Result, Task, Workflow
from ...core.runtime import PermanentFailure
from ...integrations.muse import media_input
from ...integrations.muse_contracts import Composition, EditorialComposition
from .engines import ScriptAligner, _ass_text, _ass_time, probe
from .schemas import Render, Scene, VideoSpec
from .workflow import fingerprint


def render_muse(ctx):
    plan = Composition.model_validate(ctx.raw)
    clips, photo, track = ctx.app.muse.composition(plan)
    scenes = []
    for index in range(len(clips)):
        final = index == len(clips) - 1
        claim = plan.claims[index - 1] if 0 < index <= len(plan.claims) else None
        if final:
            heading = "Confira na loja"
            voice = "Confira os detalhes disponíveis na loja. Este vídeo usa link de afiliado."
        elif claim:
            heading, voice = claim.text, claim.text
        elif index == 0:
            heading, voice = plan.product_name, f"Conheça {plan.product_name}."
        else:
            heading, voice = "Conceito visual", "Veja o produto na imagem de referência."
        scenes.append(Scene(heading=heading, voice=voice, color="151C28"))
    if len(plan.claims) > len(clips) - 2:
        raise PermanentFailure("Each verified claim needs a separate middle clip")
    spec = VideoSpec(title=plan.product_name, scenes=scenes)
    audio = [ctx.app.speech.synthesize(ctx, scene.voice, index) for index, scene in enumerate(scenes)]
    lengths = [item["duration"] for _, item in clips]
    durations = [duration for _, duration in audio]
    if any(duration > length - 0.35 for duration, length in zip(durations, lengths, strict=True)):
        raise PermanentFailure("Narration does not fit the corresponding clip")
    cues = ScriptAligner().align(spec, durations, scene_lengths=lengths)
    video, engine = ctx.app.renderer.render(
        ctx, spec, [scene.color for scene in scenes], audio, cues, {i: path for i, (path, _) in enumerate(clips)},
        commercial={"lengths": lengths, "photo": photo, "track": track, "preview": plan.preview},
    )
    metadata = probe(ctx, video)
    duration = float(metadata["format"]["duration"])
    video_ok = any(stream.get("codec_name") == "h264" and stream.get("width") == spec.width
                   and stream.get("height") == spec.height for stream in metadata["streams"])
    audio_ok = any(stream.get("codec_name") == "aac" for stream in metadata["streams"])
    if not video_ok or not audio_ok or abs(duration - sum(lengths)) > 0.75:
        raise PermanentFailure("Muse creative failed technical QA")
    return Result(Render(engine=engine, sha256=fingerprint(video), duration=duration), {"video": video})


def workflow():
    return Workflow("muse_commercial", Composition, (Task("render", "producer", Render, render_muse, timeout=240),))


def editorial_overlay(scenes, lengths, cues, origin):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Provenance,Arial,24,&H00FFFFFF,&H00FFFFFF,&H00101418,&H00101418,-1,0,0,0,100,100,0,0,3,8,0,8,55,55,88,1
Style: Heading,Arial,39,&H00FFFFFF,&H00FFFFFF,&H00101418,&H00101418,-1,0,0,0,100,100,0,0,1,3,1,8,54,54,151,1
Style: Caption,Arial,38,&H00FFFFFF,&H00FFFFFF,&H00101418,&H00101418,-1,0,0,0,100,100,0,0,3,9,0,2,55,55,220,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    label = {"synthetic_ai": "ILUSTRAÇÃO GERADA POR IA", "synthetic_fixture": "DEMONSTRAÇÃO SINTÉTICA"}[origin]
    rows = [f"Dialogue: 0,0:00:00.00,{_ass_time(sum(lengths))},Provenance,,0,0,0,,PRÉVIA INTERNA | {label}"]
    offset = 0.0
    for scene, length in zip(scenes, lengths, strict=True):
        rows.append(f"Dialogue: 0,{_ass_time(offset)},{_ass_time(offset + min(2.5, length))},Heading,,0,0,0,,"
                    + _ass_text(scene.heading))
        offset += length
    rows.extend(f"Dialogue: 0,{_ass_time(cue.start)},{_ass_time(cue.end)},Caption,,0,0,0,,{_ass_text(cue.text)}"
                for cue in cues)
    return header + "\n".join(rows) + "\n"


def render_editorial(ctx):
    plan = EditorialComposition.model_validate(ctx.raw)
    clips = ctx.app.muse.editorial_composition(plan)
    scenes = [Scene(heading=scene.heading, voice=scene.voice, color="151C28") for scene in plan.scenes]
    spec = VideoSpec(title=plan.title, scenes=scenes)
    lengths = [media["duration"] for _, _, media in clips]
    audio = [ctx.app.speech.synthesize(ctx, scene.voice, index) for index, scene in enumerate(scenes)]
    voice_lengths = [duration for _, duration in audio]
    if any(duration > length - 0.35 for duration, length in zip(voice_lengths, lengths, strict=True)):
        raise PermanentFailure("Narration does not fit the corresponding clip")
    cues = ScriptAligner().align(spec, voice_lengths, scene_lengths=lengths)
    subtitles = ctx.path("editorial.ass")
    subtitles.write_text(editorial_overlay(scenes, lengths, cues, plan.visual_origin), encoding="utf-8")

    inputs, filters = [], []
    for index, ((_, path, _), (wave, _), length) in enumerate(zip(clips, audio, lengths, strict=True)):
        inputs.extend([*media_input(path), "-i", str(wave)])
        filters.extend((
            f"[{2 * index}:v]fps=30,scale=720:1280:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad=720:1280:(ow-iw)/2:(oh-ih)/2,setsar=1,trim=duration={length:.6f},setpts=PTS-STARTPTS[v{index}]",
            f"[{2 * index + 1}:a]loudnorm=I=-16:TP=-2:LRA=7,aresample=48000,apad,atrim=duration={length:.6f},"
            f"asetpts=PTS-STARTPTS[a{index}]",
        ))
    filters.append("[v0][a0][v1][a1]concat=n=2:v=1:a=1[montage][audio]")
    filters.append("[montage]ass=editorial.ass[video]")
    version = ctx.command(["ffmpeg", "-version"]).decode(errors="replace").splitlines()[0].split()[2]
    video = ctx.path("editorial.mp4")
    ctx.command(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y", *inputs,
                 "-filter_complex_threads", "1", "-filter_complex", ";".join(filters),
                 "-map", "[video]", "-map", "[audio]", "-threads", "2", "-c:v", "libx264", "-preset", "veryfast",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", video.name])

    metadata = probe(ctx, video)
    duration = float(metadata["format"]["duration"])
    visual = [stream for stream in metadata["streams"] if stream.get("codec_type") == "video"]
    sound = [stream for stream in metadata["streams"] if stream.get("codec_type") == "audio"]
    if (not 15 <= duration <= 30 or abs(duration - sum(lengths)) > 0.35
            or len(visual) != 1 or (visual[0]["codec_name"], visual[0]["width"], visual[0]["height"])
            != ("h264", spec.width, spec.height) or len(sound) != 1 or sound[0]["codec_name"] != "aac"):
        raise PermanentFailure("Muse editorial preview failed technical QA")
    ctx.command(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", video.name, "-f", "null", "-"])

    result = Render(engine=f"ffmpeg-muse-editorial-{version}", sha256=fingerprint(video), duration=duration)
    report = ctx.path("editorial-qa.json")
    report.write_text(json.dumps({
        "plan": plan.model_dump(mode="json"), "inputs": [item | {"duration": length}
                 for (item, _, _), length in zip(clips, lengths, strict=True)],
        "output": result.model_dump(mode="json"), "frame_size": [spec.width, spec.height],
        "voice": {"source": "local_tts", "engine": ctx.app.speech.version, "lengths": voice_lengths},
        "subtitles": "script-aligned-v1", "technical_qa": "passed",
        "release": "internal_preview", "editorial_qa": "operator_review_pending",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return Result(result, {"video": video, "report": report})


def editorial_workflow():
    return Workflow("muse_editorial", EditorialComposition, (
        Task("render", "producer", Render, render_editorial, timeout=240),
        Task("approval", "critic", Approval, None),
    ))
