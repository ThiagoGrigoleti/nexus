"""Local speech and word-timestamp alignment for autonomous shorts."""
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import textwrap
import wave

from .engines import FasterWhisperAligner, ScriptAligner
from .schemas import Audio, Cue
from ...core.contracts import Result


def _tokens(text):
    return re.findall(r"[\w-]+", text.casefold(), re.UNICODE)


def _duration(file):
    with wave.open(str(file), "rb") as audio:
        return audio.getnframes() / audio.getframerate()


def audio(context, spec, profile):
    setting = "NEXUS_PIPER_EN" if spec.language == "en-US" else "NEXUS_PIPER_PT"
    path = os.getenv(setting)
    model = Path(path) if path else None
    voice = "system-sapi" if os.name == "nt" else "system-espeak"
    params = ["--length-scale", f"{profile.neural_length_scale:.2f}", "--sentence-silence",
              f"{profile.neural_sentence_pause_ms / 1000:g}"]
    metrics = {"engine": voice, "cache_hits": 0, "language": spec.language,
               "length_scale": profile.neural_length_scale, "sentence_pause_ms": profile.neural_sentence_pause_ms}
    files, durations = {}, []
    if model is not None and (not model.is_absolute() or not model.is_file()):
        metrics["fallback_reason"] = "No local Piper model file"
        model = None
    model_hash = hashlib.sha256()
    if model:
        for item in (model, model.with_suffix(".onnx.json")):
            with item.open("rb") as stream:
                model_hash.update(hashlib.file_digest(stream, "sha256").digest())
    for i, scene in enumerate(spec.scenes):
        out = context.path(f"speech-{i}.wav")
        if model:
            key = hashlib.sha256(json.dumps([model_hash.hexdigest(), params, scene.voice], ensure_ascii=False).encode()).hexdigest()
            cache = context.app.safe_path(f"speech-cache/{key}.wav")
            cache.parent.mkdir(parents=True, exist_ok=True)
            if cache.is_file():
                shutil.copyfile(cache, out)
                metrics["cache_hits"] += 1
            else:
                text_path = context.path(f"voice-{i}.txt")
                text_path.write_text(scene.voice, encoding="utf-8")
                try:
                    context.command([sys.executable, "-m", "piper", "-m", str(model), "-i", str(text_path),
                                     "-f", str(out), *params])
                    temp = cache.with_name(f"{key}-{context.token}.tmp")
                    shutil.copyfile(out, temp)
                    temp.replace(cache)
                except OSError as error:
                    metrics["fallback_reason"] = type(error).__name__
                    model = None
                finally:
                    text_path.unlink(missing_ok=True)
            if model:
                voice = "piper:" + model.stem
                metrics["weights_sha256"] = model_hash.hexdigest()
        if not model:
            # Legacy system voices are available as an explicit degraded path.
            if spec.language != "pt-BR":
                raise OSError("English Piper voice is required for this channel")
            original, _ = context.app.speech.synthesize(context, scene.voice, i, profile.voice,
                                                       {"rate": profile.rate, "pause_ms": profile.pause_ms})
            if original != out:
                original.replace(out)
            voice = "mixed-system-fallback" if files else "system-fallback"
        duration = _duration(out)
        files[f"audio_{i}"] = out
        durations.append(duration)
    total = sum(durations) + len(durations)*0.35
    if 23 < total < 30 or 60 < total < 70:
        goal = 32 if total < 30 else 57
        atempo = (total - len(durations)*0.35)/(goal-len(durations)*0.35)
        for i, path in enumerate(files.values()):
            paced = context.path(f"paced-{i}.wav")
            context.command(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(path),
                             "-af", f"atempo={atempo:.4f}", str(paced)])
            paced.replace(path)
            durations[i] = _duration(path)
        metrics["tempo_adjustment"] = round(atempo, 3)
    metrics["engine"] = voice
    evidence = context.path("voice.json")
    evidence.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return Result(Audio(engine=voice, durations=durations), files | {"voice_report": evidence})


def align_script(spec, durations, recognized):
    cues, offset, matched, total = [], 0.0, 0, 0
    for scene, duration, words in zip(spec.scenes, durations, recognized, strict=True):
        original = scene.voice.split()
        flattened = [(part, entry) for entry in words for part in _tokens(entry["text"])]
        script = [(part, i) for i, word in enumerate(original) for part in _tokens(word)]
        matcher = difflib.SequenceMatcher(a=[x[0] for x in script], b=[x[0] for x in flattened], autojunk=False)
        observations = {}
        for block in matcher.get_matching_blocks():
            for i in range(block.size):
                observations[script[block.a+i][1]] = flattened[block.b+i][1]
        matched += len(observations)
        total += len(original)
        points = sorted({-1: 0.0, len(original): duration,
                         **{i: min(duration, max(0, row["start"])) for i, row in observations.items()}}.items())
        cursor, last_end = 0, 0.0
        def at(index):
            for (i, left), (j, right) in zip(points, points[1:]):
                if i <= index <= j:
                    return left + (right-left)*(index-i)/(j-i)
            return duration
        lines = textwrap.wrap(scene.voice, width=34, break_long_words=False, break_on_hyphens=False)
        if len(lines) > 1 and len(lines[-1]) < 9 and len(lines[-1]) + len(lines[-2]) <= 41:
            lines[-2:] = [" ".join(lines[-2:])]
        for line in lines:
            count = len(line.split())
            start = max(last_end, min(duration-.05, at(cursor)))
            cursor += count
            end = min(duration, max(start + 0.15, at(cursor)))
            if end > start:
                cues.append(Cue(start=offset+start,end=offset+end,text=line))
            last_end = end
        offset += duration+0.35
    return cues, round(matched/max(total,1), 3)

