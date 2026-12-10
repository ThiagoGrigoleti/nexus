import json
import os
import sys
import textwrap
import wave
from pathlib import Path
from typing import Protocol

from .schemas import Assets, Cue, VideoSpec


class SpeechEngine(Protocol):
    version: str

    def synthesize(self, context, text: str, index: int, voice: str = "auto", options=None) -> tuple[Path, float]: ...


class ImageEngine(Protocol):
    def prepare(self, context, spec: VideoSpec) -> tuple[Assets, dict[str, Path]]: ...


class Transcriber(Protocol):
    version: str

    def align(self, spec: VideoSpec, durations: list[float], context=None, paths=()) -> list[Cue]: ...


class Renderer(Protocol):
    def render(self, context, spec: VideoSpec, colors: list[str], audio: list[tuple[Path, float]],
               cues: list[Cue], backgrounds: dict[int, Path]) -> tuple[Path, str]: ...


class ColorAssets:
    def prepare(self, context, spec):
        return Assets(engine="ffmpeg-color-v1", colors=[scene.color for scene in spec.scenes],
                      provenance="Formas vetoriais geradas pelo NEXUS",
                      license="Composição procedural sem mídia de terceiros"), {}


class LocalSpeech:
    version = "sapi-system-speech" if os.name == "nt" else "espeak-ng-pt-br"

    def synthesize(self, context, text, index, voice="auto", options=None):
        target = context.path(f"audio-{index}.wav")
        options = options or {}
        if os.name == "nt":
            context.path("speech.txt").write_text(text, encoding="utf-8-sig")
            context.path("speech.ps1").write_text("""
Add-Type -AssemblyName System.Speech
$engine = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $requested = $args[1]
    $voice = $engine.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'pt-BR' -and
        ($requested -eq 'auto' -or $_.VoiceInfo.Name -eq $requested)
    } | Select-Object -First 1
    if (-not $voice) { throw 'Install a pt-BR SAPI voice' }
    $engine.SelectVoice($voice.VoiceInfo.Name)
    $engine.Rate = [int]$args[2]
    $engine.SetOutputToWaveFile((Join-Path (Get-Location) $args[0]))
    $text = [IO.File]::ReadAllText((Join-Path (Get-Location) 'speech.txt'))
    if ([int]$args[3] -gt 0) {
        $builder = New-Object System.Speech.Synthesis.PromptBuilder([Globalization.CultureInfo]::GetCultureInfo('pt-BR'))
        $builder.AppendBreak([TimeSpan]::FromMilliseconds([int]$args[3]))
        $builder.AppendText($text)
        $engine.Speak($builder)
    } else { $engine.Speak($text) }
} finally { $engine.Dispose() }
""", encoding="utf-8-sig")
            context.command(["powershell.exe", "-NoProfile", "-NonInteractive", "-File", "speech.ps1", target.name, voice,
                             str(options.get("rate", 0)), str(options.get("pause_ms", 0))])
        else:
            context.command(["espeak-ng", "-v", "pt-br" if voice == "auto" else voice,
                             "-s", str(155 + 12 * options.get("rate", 0)), "-w", target.name, "--", text])
        with wave.open(str(target), "rb") as audio:
            duration = audio.getnframes() / audio.getframerate()
        return target, duration


class ScriptAligner:
    version = "script-aligned-v1"

    def align(self, spec, durations, context=None, paths=(), scene_lengths=None):
        cues, offset = [], 0.0
        lengths = scene_lengths if scene_lengths is not None else [duration + 0.35 for duration in durations]
        for scene, duration, length in zip(spec.scenes, durations, lengths, strict=True):
            lines = textwrap.wrap(scene.voice, width=32)
            if spec.visual_profile and len(lines) > 1 and len(lines[-1]) < 7 and len(lines[-2]) + len(lines[-1]) < 41:
                lines[-2:] = [" ".join(lines[-2:])]
            total = sum(map(len, lines))
            elapsed = 0
            for line in lines:
                start = offset + elapsed / total * duration
                elapsed += len(line)
                cues.append(Cue(start=start, end=offset + elapsed / total * duration, text=line))
            offset += length
        return cues


class FasterWhisperAligner:
    version = "faster-whisper-local"

    def __init__(self, model_path):
        self.model = Path(model_path)
        if not self.model.is_absolute() or not (self.model / "model.bin").is_file():
            raise ValueError("Faster Whisper requires an existing absolute CTranslate2 model directory")

    def align(self, spec, durations, context=None, paths=()):
        config = context.path("asr-input.json")
        config.write_text(json.dumps({"model": str(self.model), "files": [str(file) for file in paths]}), encoding="utf-8")
        helper = str(Path(__file__).with_name("local_asr.py"))
        groups = json.loads(context.command([sys.executable, helper, str(config)]))
        config.unlink()
        cues, offset = [], 0.0
        for words, duration in zip(groups, durations, strict=True):
            group = []
            for word in words:
                if group and sum(len(item["text"]) + 1 for item in group) + len(word["text"]) > 35:
                    cues.append(self.cue(group, offset, duration))
                    group = []
                group.append(word)
            if group:
                cues.append(self.cue(group, offset, duration))
            offset += duration + 0.35
        return cues

    @staticmethod
    def cue(group, offset, duration):
        start = min(max(0, group[0]["start"]), max(0, duration - 0.02))
        end = min(duration, max(start + 0.02, group[-1]["end"]))
        return Cue(start=offset + start, end=offset + end, text=" ".join(word["text"] for word in group))


def _ass_time(seconds):
    ticks = round(seconds * 100)
    return f"{ticks // 360000}:{ticks // 6000 % 60:02}:{ticks // 100 % 60:02}.{ticks % 100:02}"


def _ass_text(text):
    return " ".join(text.replace("{", "(").replace("}", ")").replace(chr(92), "/").split())


def probe(context, path):
    return json.loads(context.command(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))


class FFmpegRenderer:
    def render(self, context, spec, colors, audio, cues, backgrounds, commercial=None):
        if commercial:
            from ...integrations.muse import media_input

        version = context.command(["ffmpeg", "-version"]).decode(errors="replace").splitlines()[0].split()[2]
        clips, offset = [], 0.0
        for index, (scene, color, (wav, duration)) in enumerate(zip(spec.scenes, colors, audio, strict=True)):
            length = commercial["lengths"][index] if commercial else duration + 0.35
            end = offset + length
            header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Title,Arial,64,&H00FFFFFF,&H00FFFFFF,&H00151C28,&H00000000,-1,0,0,0,100,100,0,0,1,2,0,5,65,65,0,1
Style: Caption,Arial,37,&H00FFFFFF,&H00FFFFFF,&H00151C28,&H00000000,-1,0,0,0,100,100,0,0,1,3,0,2,55,55,245,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
            rows = [f"Dialogue: 0,0:00:00.00,{_ass_time(length)},Title,,0,0,0,,{_ass_text(scene.heading)}"]
            if commercial:
                rows[0] = rows[0].replace(",,0,0,0,,", ",,0,0,0,," + r"{\an8\pos(360,154)\fs40}", 1)
                label = "PRÉVIA INTERNA | CENÁRIO SINTÉTICO" if commercial["preview"] else "PUBLICIDADE | CENÁRIO SINTÉTICO"
                rows.append(f"Dialogue: 1,0:00:00.00,{_ass_time(length)},Title,,0,0,0,,"
                            + r"{\an8\pos(360,72)\fs24}" + label)
                rows.append(f"Dialogue: 1,0:00:00.00,{_ass_time(length)},Title,,0,0,0,,"
                            + r"{\an8\pos(360,922)\fs23}PRODUTO DE REFERÊNCIA  |  LINK DE AFILIADO")
            rows += [f"Dialogue: 0,{_ass_time(max(0, cue.start-offset))},{_ass_time(min(length, cue.end-offset))},Caption,,0,0,0,,{_ass_text(cue.text)}"
                     for cue in cues if cue.end > offset + 0.001 and cue.start < end - 0.001]
            content = header + "\n".join(rows) + "\n"
            clip = f"clip-{index}.mp4"
            clips.append(clip)
            filters = ("drawbox=x=55:y=180:w=610:h=920:color=white@0.14:t=2,"
                       "drawbox=x=55:y=180:w=132:h=8:color=0xb2f1c3@0.95:t=fill,"
                       "drawbox=x=106:y=1050:w=508:h=4:color=white@0.2:t=fill,"
                       f"drawbox=x=106:y=1050:w={508*(index+1)//len(spec.scenes)}:h=4:color=0xb2f1c3:t=fill,"
                       f"ass=frame.ass,fade=t=in:st=0:d=0.18,fade=t=out:st={length-0.22:.3f}:d=0.22")
            audio_filter = "apad"
            creative = spec.creative["shots"][index] if spec.creative else None
            if spec.visual_profile:
                from .motion import overlays

                content = overlays(spec.visual_profile, scene, index, len(spec.scenes), length, cues, offset,
                                   scene.heading, creative)
                accent = spec.visual_profile["palette"][1]
                width, height = spec.width, spec.height
                filters = (
                    f"drawgrid=w={width//9}:h={height//12}:t=1:c=0x{accent}@0.13,"
                    f"drawbox=x={width//12}:y={height//12}:w={width*5//6}:h={height*5//6}:c=0x{accent}@0.26:t=2,"
                    f"drawbox=x={width//10}:y={height*91//100}:w={width*8//10*(index+1)//len(spec.scenes)}:"
                    f"h=5:c=0x{accent}:t=fill,ass=frame.ass," +
                    (f"fade=t=in:st=0:d=0.08,fade=t=out:st={length-0.13:.3f}:d=0.13" if creative else
                     f"fade=t=in:st=0:d=0.14,fade=t=out:st={length-0.20:.3f}:d=0.20"))
                audio_filter = "loudnorm=I=-16:TP=-1.5:LRA=7,apad"
            context.path("frame.ass").write_text(content, encoding="utf-8")
            source = ["-f", "lavfi", "-i", f"color=c=0x{color}:s={spec.width}x{spec.height}:r={spec.fps}"]
            background = backgrounds.get(index)
            if background and not creative and not commercial:
                source = ["-loop", "1", "-framerate", str(spec.fps), "-i", str(background)]
                filters = (f"scale={spec.width}:{spec.height}:force_original_aspect_ratio=increase,"
                           f"crop={spec.width}:{spec.height},setsar=1," + filters)
            inputs = [*source, "-i", str(wav)]
            if commercial:
                inputs = ["-stream_loop", "-1", *media_input(background), "-i", str(wav),
                          *media_input(commercial["photo"])]
                graph = (
                    "[0:v]fps=30,scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,"
                    "setsar=1[scene];[2:v]scale=240:200:force_original_aspect_ratio=decrease:"
                    "force_divisible_by=2,pad=240:200:(ow-iw)/2:(oh-ih)/2:color=white,setsar=1[product];"
                    "[scene][product]overlay=x=(W-w)/2:y=706," + filters + "[v];[1:a]apad[a]"
                )
                output_filters = ["-filter_complex_threads", "1", "-filter_complex", graph, "-map", "[v]", "-map", "[a]"]
            elif creative:
                frequency = (92, 123, 82)[min(index, 2)]
                inputs.extend(["-f", "lavfi", "-i", f"sine=f={frequency}:sample_rate=48000:duration=0.23"])
                graph = ("[1:a]loudnorm=I=-16:TP=-1.5:LRA=7,aresample=48000,apad[voice];"
                         "[2:a]volume=0.20,afade=t=in:st=0:d=0.04,afade=t=out:st=0.08:d=0.15[tone];"
                         "[voice][tone]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.83:level=0[a]")
                if background:
                    size = (spec.width * 4 // 5) // 2 * 2
                    height = (spec.height * 36 // 100) // 2 * 2
                    media_input = (["-stream_loop", "-1", "-ss", str(creative.get("in_seconds", 0))]
                                   if background.suffix == ".mp4" else ["-loop", "1", "-framerate", "30"])
                    inputs.extend([*media_input, "-i", str(background)])
                    fitting = (f"scale={size}:{height}:force_original_aspect_ratio=decrease,"
                               f"pad={size}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x{color}," if creative.get("contain")
                               else f"scale={size}:{height}:force_original_aspect_ratio=increase,crop={size}:{height},")
                    graph += (f";[3:v]fps=30,{fitting}setsar=1,eq=brightness=-0.04:saturation=0.79[insert];"
                              f"[0:v][insert]overlay=x=(W-w)/2:y=H*0.338[composite];[composite]{filters}[v]")
                else:
                    graph += f";[0:v]{filters}[v]"
                output_filters = ["-filter_complex_threads", "1", "-filter_complex", graph, "-map", "[v]", "-map", "[a]"]
            else:
                output_filters = ["-vf", filters, "-af", audio_filter]
            context.command(["ffmpeg", "-v", "error", "-nostdin", "-y", "-filter_threads", "1", *inputs,
                             *output_filters, "-ar", "48000", "-ac", "1",
                             "-t", f"{length:.3f}", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                             "-pix_fmt", "yuv420p", "-c:a", "aac", clip])
            offset = end
        context.path("concat.txt").write_text("".join(f"file '{clip}'\n" for clip in clips), encoding="ascii")
        output = context.path("short.mp4")
        concat = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "concat", "-safe", "1", "-i", "concat.txt"]
        if commercial:
            context.command([*concat, "-stream_loop", "-1", *media_input(commercial["track"]),
                             "-filter_complex", "[1:a]volume=0.12[m];[0:a][m]amix=inputs=2:duration=first:normalize=0,"
                             "alimiter=limit=0.9:level=0[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                             "-c:a", "aac", "-movflags", "+faststart", output.name])
        else:
            context.command([*concat, "-c", "copy", "-movflags", "+faststart", output.name])
        for name in [*clips, "concat.txt", "frame.ass"]:
            context.path(name).unlink()
        name = "ffmpeg-muse" if commercial else "ffmpeg-ass-motion-v3" if spec.creative else "ffmpeg-ass-motion-v2" if spec.visual_profile else "ffmpeg-ass"
        return output, f"{name}-{version}"

