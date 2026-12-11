"""Phase 5: Persona Factory Video Pilot — stylized 2D synthetic persona (Maya Linwood) with audio-reactive lip sync + real Squoosh demo."""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
VENV_PY = ROOT / ".venv/Scripts/python.exe"
PIPER_MODEL = ROOT / "data/phase4-models/piper/en_US-kathleen-medium/en_US-kathleen-medium.onnx"
WHISPER_MODEL = ROOT / "data/phase4-models/whisper-tiny"
SQUOOSH_FRAMES = ROOT / "data/browser-capture-squoosh/frames"
DRIVE_PILOT = Path(r"G:\Meu Drive\NEXUS_EXCHANGE\artifacts\persona-factory\pilot-001")

FONT_DIR = Path("C:/Windows/Fonts")


def font(size: int, name: str = "arialbd.ttf") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / name), size)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def draw_maya(
    d: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    scale: float = 1.0,
    mouth_open: float = 0.0,
    blink: bool = False,
    head_dx: int = 0,
) -> None:
    """Draw consistent stylized 2D synthetic character Maya Linwood (hair, glasses, blazer, lapel pin, audio-reactive mouth)."""
    def s(v: float) -> int:
        return int(round(v * scale))

    hx = cx + head_dx
    # Shoulders & sage-slate blazer
    d.rounded_rectangle((cx - s(165), cy + s(95), cx + s(165), cy + s(275)), radius=s(52), fill="#334549", outline="#1b2324", width=max(2, s(5)))
    # Cream inner shirt V-neck
    d.polygon([(cx - s(55), cy + s(95)), (cx + s(55), cy + s(95)), (cx, cy + s(205))], fill="#eee9d9", outline="#1b2324", width=max(2, s(4)))
    # Signature acid-green lapel pin
    d.ellipse((cx + s(66), cy + s(142), cx + s(94), cy + s(170)), fill="#c8ff00", outline="#1b2324", width=max(2, s(3)))
    # Neck
    d.rectangle((hx - s(26), cy + s(55), hx + s(26), cy + s(112)), fill="#e6bfa0", outline="#1b2324", width=max(2, s(4)))
    # Back hair (dark espresso bob)
    d.rounded_rectangle((hx - s(108), cy - s(118), hx + s(108), cy + s(90)), radius=s(64), fill="#261e1c", outline="#1b2324", width=max(2, s(5)))
    # Face oval
    d.ellipse((hx - s(76), cy - s(88), hx + s(76), cy + s(82)), fill="#efc9aa", outline="#1b2324", width=max(2, s(5)))
    # Hair bangs
    d.pieslice((hx - s(88), cy - s(114), hx + s(88), cy + s(10)), 185, 355, fill="#261e1c", outline="#1b2324", width=max(2, s(4)))
    # Eyes (blink support)
    for ex in (hx - s(30), hx + s(30)):
        ey = cy - s(12)
        if blink:
            d.line((ex - s(14), ey, ex + s(14), ey), fill="#1b2324", width=max(2, s(4)))
        else:
            d.ellipse((ex - s(10), ey - s(10), ex + s(10), ey + s(10)), fill="#1b2324")
            d.ellipse((ex - s(4), ey - s(6), ex + s(1), ey - s(1)), fill="#ffffff")
        # Thin round wireframe glasses
        d.ellipse((ex - s(24), ey - s(24), ex + s(24), ey + s(24)), outline="#1b2324", width=max(2, s(4)))
    d.line((hx - s(6), cy - s(12), hx + s(6), cy - s(12)), fill="#1b2324", width=max(2, s(4)))
    # Subtle nose
    d.line((hx, cy + s(2), hx - s(4), cy + s(18), hx + s(5), cy + s(20)), fill="#b98a69", width=max(2, s(3)))
    # Audio-reactive mouth viseme
    my = cy + s(44)
    if mouth_open < 0.12:
        d.arc((hx - s(22), my - s(10), hx + s(22), my + s(12)), 15, 165, fill="#1b2324", width=max(2, s(4)))
    else:
        mh = max(s(6), int(s(22) * min(1.0, mouth_open)))
        mw = s(18) + int(s(8) * min(1.0, mouth_open))
        d.ellipse((hx - mw, my - mh // 2, hx + mw, my + mh), fill="#7b3230", outline="#1b2324", width=max(2, s(4)))
        d.rectangle((hx - mw + s(5), my - mh // 2 + s(2), hx + mw - s(5), my - mh // 2 + s(7)), fill="#ffffff")


def render_context_portrait(out_path: Path, context: str) -> None:
    w, h = 1080, 1080
    im = Image.new("RGB", (w, h), "#e9e4d5")
    d = ImageDraw.Draw(im)
    if context == "studio":
        d.rectangle((0, 0, w, 720), fill="#dfe4de")
        d.rectangle((0, 720, w, h), fill="#c7bfae")
        d.rounded_rectangle((70, 90, 390, 390), radius=16, fill="#1b2324")
        d.text((230, 240), "TECH DESK", font=font(32, "consolab.ttf"), fill="#c8ff00", anchor="mm")
        badge = "CONTEXT 01  //  STUDIO DESK"
    elif context == "cafe":
        d.rectangle((0, 0, w, 720), fill="#eadec7")
        d.rectangle((0, 720, w, h), fill="#b99c7b")
        d.rounded_rectangle((680, 110, 990, 420), radius=16, fill="#f5f0e3", outline="#1b2324", width=5)
        d.line((835, 110, 835, 420), fill="#1b2324", width=4)
        d.line((680, 265, 990, 265), fill="#1b2324", width=4)
        badge = "CONTEXT 02  //  CAFE WORKSPACE"
    else:
        d.rectangle((0, 0, w, 720), fill="#243336")
        d.rectangle((0, 720, w, h), fill="#1b2324")
        d.rounded_rectangle((90, 110, 990, 440), radius=16, fill="#182224", outline="#c8ff00", width=4)
        d.text((540, 200), "PRODUCTIVITY LAB", font=font(36, "consolab.ttf"), fill="#c8ff00", anchor="mm")
        badge = "CONTEXT 03  //  TECH REVIEW BAY"

    draw_maya(d, w // 2, 575, scale=1.45, mouth_open=0.08)
    d.rounded_rectangle((48, 42, 620, 102), radius=10, fill="#1b2324")
    d.text((74, 72), badge, font=font(24, "consolab.ttf"), fill="#c8ff00", anchor="lm")
    d.rounded_rectangle((48, h - 92, w - 48, h - 36), radius=10, fill="#1b2324")
    d.text((w // 2, h - 64), "MAYA LINWOOD  ·  FICTIONAL SYNTHETIC PERSONA (AI)", font=font(24, "consolab.ttf"), fill="#eee9d9", anchor="mm")
    im.save(out_path)


def run_pilot(out_dir: Path) -> dict:
    t0 = time.perf_counter()
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Three consistent portraits in distinct contexts
    portraits = {}
    for idx, ctx in enumerate(("studio", "cafe", "review"), start=1):
        p = out_dir / f"context-{idx}-{ctx}.png"
        render_context_portrait(p, ctx)
        portraits[ctx] = p.name

    # 2. Narration via local Piper + Faster Whisper alignment + mobile mastering
    duration = 20
    fps = 30
    rate = 48000
    narration_lines = [
        (0.30, "Need to shrink a huge image fast? Here is Squoosh, a free open source web tool."),
        (6.40, "In our measured test, a four megabyte PNG compressed down to one sixty one kilobytes using MozJPEG."),
        (13.60, "It runs locally in your browser with side by side preview. I am Maya, an AI virtual presenter."),
    ]
    mix = np.zeros(rate * duration, dtype=np.float64)
    captions = []
    with tempfile.TemporaryDirectory(prefix="nexus-persona-") as tmp:
        tmp_path = Path(tmp)
        wav_files = []
        lengths = []
        for i, (start_s, txt) in enumerate(narration_lines):
            wpath = tmp_path / f"line-{i}.wav"
            subprocess.run(
                [str(VENV_PY), "-m", "piper", "-m", str(PIPER_MODEL), "-f", str(wpath)],
                input=txt + "\n",
                text=True,
                check=True,
                timeout=40,
            )
            samples = np.frombuffer(
                subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(wpath), "-ar", str(rate), "-ac", "1", "-f", "f32le", "-"], timeout=15),
                dtype="<f4",
            )
            st = round(start_s * rate)
            end_cap = min(len(mix), st + len(samples))
            mix[st:end_cap] += 0.65 * samples[: end_cap - st]
            wav_files.append(str(wpath))
            lengths.append(len(samples) / rate)

        conf = tmp_path / "asr.json"
        conf.write_text(json.dumps({"model": str(WHISPER_MODEL), "files": wav_files, "language": "en"}))
        alignment = json.loads(
            subprocess.check_output([str(VENV_PY), "-B", "-m", "nexus.operations.media_factory.local_asr", str(conf)], cwd=ROOT, timeout=120)
        )
        for (start_s, txt), words, length in zip(narration_lines, alignment, lengths):
            authored = txt.split()
            norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
            if [norm(w) for w in authored] != [norm(w["text"]) for w in words]:
                words = [{"start": k * length / len(authored), "end": (k + 1) * length / len(authored)} for k in range(len(authored))]
            for k in range(0, len(words), 5):
                chunk = words[k : k + 5]
                captions.append({"start": start_s + chunk[0]["start"], "end": start_s + chunk[-1]["end"] + 0.06, "text": " ".join(authored[k : k + 5])})

        # Compute per-frame mouth openness from voice RMS amplitude
        voice_abs = np.abs(mix)
        frame_rms = []
        spf = rate // fps
        for f_idx in range(duration * fps):
            seg = voice_abs[f_idx * spf : (f_idx + 1) * spf]
            frame_rms.append(float(np.sqrt(np.mean(seg * seg) + 1e-9)))
        max_rms = max(frame_rms) or 1.0
        mouth_levels = [min(1.0, (v / max_rms) * 1.45) for v in frame_rms]

        # Subtle background pulse + mobile mastering (-16 LUFS)
        t = np.arange(len(mix)) / rate
        bed = 0.008 * np.sin(2 * np.pi * 130.8 * t) + 0.006 * np.sin(2 * np.pi * 196.0 * t)
        raw_wav = tmp_path / "raw.wav"
        mix_wav = out_dir / "mix.wav"
        with wave.open(str(raw_wav), "wb") as out:
            out.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            out.writeframes((np.clip(mix + bed, -0.95, 0.95) * 32767).astype("<i2").tobytes())
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(raw_wav), "-af", "highpass=f=85,equalizer=f=3000:t=q:w=1.2:g=2.2,loudnorm=I=-16:TP=-1.5:LRA=7", "-ar", str(rate), "-ac", "1", str(mix_wav)],
            check=True,
        )

    # 3. Load real Squoosh screenshots for split-screen UGC demo
    demo_imgs = [
        Image.open(SQUOOSH_FRAMES / name).convert("RGB").resize((940, 606), Image.Resampling.LANCZOS)
        for name in ("01-landing.png", "02-loaded.png", "03-compressed.png")
    ]

    # 4. Render 20s 1080x1920 @ 30fps virtual UGC video
    final_mp4 = out_dir / "final.mp4"
    cmd = [
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", str(fps),
        "-i", "-", "-i", str(out_dir / "mix.wav"),
        "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(final_mp4),
    ]
    sheet_frames = []
    sheet_times = {1.0, 4.5, 8.0, 11.5, 15.0, 18.5}

    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for f_idx in range(duration * fps):
            sec = f_idx / fps
            frame = Image.new("RGB", (1080, 1920), "#e9e4d5")
            d = ImageDraw.Draw(frame)
            # Editorial frame & mandatory synthetic disclosure banner
            d.rectangle((42, 42, 1038, 1878), outline="#b8b29a", width=2)
            d.rounded_rectangle((70, 74, 1010, 134), radius=10, fill="#1b2324")
            d.text((540, 104), "VIRTUAL PRESENTER (AI SYNTHETIC)  ·  MEASURED TOOL DEMO", font=font(24, "consolab.ttf"), fill="#c8ff00", anchor="mm")

            # Top presenter studio window with Maya Linwood (lip-sync + periodic blink + subtle sway)
            d.rounded_rectangle((70, 162, 1010, 790), radius=18, fill="#243336", outline="#1b2324", width=5)
            d.text((100, 192), "MAYA LINWOOD  //  TECH & PRODUCTIVITY", font=font(23, "consolab.ttf"), fill="#eee9d9")
            blink = (f_idx % 105) in (0, 1, 2)
            sway = int(round(6 * math.sin(sec * 1.4)))
            draw_maya(d, 540, 520, scale=1.02, mouth_open=mouth_levels[f_idx], blink=blink, head_dx=sway)

            # Bottom real Squoosh demo frame
            demo_idx = 0 if sec < 6.4 else (1 if sec < 11.0 else 2)
            d.rounded_rectangle((66, 826, 1014, 1442), radius=14, fill="#1b2324")
            frame.paste(demo_imgs[demo_idx], (70, 832))

            # Active caption pill
            cap = next((c["text"] for c in captions if c["start"] <= sec < c["end"]), None)
            if cap:
                fcap = font(40)
                while fcap.getlength(cap) > 860 and fcap.size > 24:
                    fcap = font(fcap.size - 1)
                d.rounded_rectangle((77, 1510, 1003, 1618), radius=12, fill="#1b2324")
                d.text((540, 1564), cap, fill="#eee9d9", font=fcap, anchor="mm")

            d.text((74, 1785), "PERSONA FACTORY PILOT-001  /  NOT AFFILIATED WITH SQUOOSH", font=font(22, "consola.ttf"), fill="#515b55")
            proc.stdin.write(frame.tobytes())
            if round(sec, 2) in sheet_times:
                sheet_frames.append((sec, frame.resize((330, 586), Image.Resampling.LANCZOS)))
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("FFmpeg pilot render failed")

    # Contact sheet
    sheet = Image.new("RGB", (1050, 1260), "#242724")
    sd = ImageDraw.Draw(sheet)
    for i, (sec, thumb) in enumerate(sheet_frames[:6]):
        x, y = (i % 3) * 345 + 15, (i // 3) * 625 + 15
        sheet.paste(thumb, (x, y))
        sd.text((x, y + 592), f"{sec:05.2f}s", font=font(20, "consola.ttf"), fill="#eeeecc")
    sheet.save(out_dir / "contact-sheet.png")

    # Technical QA (full decode + ebur128 + Whisper ASR)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(final_mp4), "-f", "null", "-"], check=True)
    ebur = subprocess.run(["ffmpeg", "-i", str(final_mp4), "-filter_complex", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    lufs = float(re.findall(r"I:\s+(-?\d+\.\d+)\s+LUFS", ebur)[-1])
    peak = float(re.findall(r"Peak:\s+(-?\d+\.\d+)\s+dBFS", ebur)[-1])

    with tempfile.TemporaryDirectory(prefix="nexus-pqa-") as tmp:
        wav = Path(tmp) / "a.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(final_mp4), "-ar", "16000", "-ac", "1", str(wav)], check=True)
        conf = Path(tmp) / "asr.json"
        conf.write_text(json.dumps({"model": str(WHISPER_MODEL), "files": [str(wav)], "language": "en"}))
        asr_words = json.loads(subprocess.check_output([str(VENV_PY), "-B", "-m", "nexus.operations.media_factory.local_asr", str(conf)], cwd=ROOT, text=True))[0]
    norm_t = lambda s: re.findall(r"[a-z0-9]+", s.lower())
    exp = norm_t(" ".join(x[1] for x in narration_lines))
    rec = norm_t(" ".join(w["text"] for w in asr_words))
    sim = round(2 * sum((Counter(exp) & Counter(rec)).values()) / max(1, len(exp) + len(rec)), 3)

    elapsed = round(time.perf_counter() - t0, 2)
    # Measure RAM and GPU VRAM
    ram_mb = None
    try:
        import psutil
        ram_mb = round(psutil.Process().memory_info().rss / (1024 * 1024), 1)
    except Exception:
        pass
    vram_out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"], text=True).strip()
    vram_used, vram_total = [int(x.strip()) for x in vram_out.split(",")]

    # Metadata, rights, QA, benchmark
    (out_dir / "script.txt").write_text("\n\n".join(f"{s:05.2f}s  {t}" for s, t in narration_lines) + "\n", encoding="utf-8")
    (out_dir / "caption.txt").write_text(
        "Virtual presenter demo (AI synthetic character & voice): compressing a 3.99 MB original PNG down to 161 KB (-96.0%) locally in Squoosh using MozJPEG.\n\n"
        "Synthetic narration via Piper Kathleen (Hi-Fi TTS reader 92, Cori Samuel, CC BY 4.0).\n\n#VirtualPresenter #WebTools #Squoosh\n",
        encoding="utf-8",
    )
    rights = {
        "pilot_id": "persona-factory-pilot-001",
        "persona_id": "persona-maya-001",
        "publication_authorized": False,
        "synthetic_disclosure": True,
        "photoreal_diffusion_status": "Deferred: CUDA PyTorch + ComfyUI + SDXL/MuseTalk not yet installed on D: (~15 GB required). Pilot uses 100% original stylized 2D synthetic character with audio-reactive lip sync.",
        "items": [
            {"asset": "Maya Linwood portraits & lip-sync rig", "origin": "100% original procedural Pillow artwork", "commercial_use": "Owned original asset"},
            {"asset": "Squoosh screen capture", "origin": "Isolated Playwright capture of squoosh.app on original procedural PNG", "commercial_use": "Factual software demonstration; no affiliation claimed"},
            {"asset": "Narration", "origin": "Local Piper en_US-kathleen-medium (Cori Samuel, Hi-Fi TTS reader 92, CC BY 4.0)", "commercial_use": "Attribution provided"},
        ],
    }
    (out_dir / "rights.json").write_text(json.dumps(rights, indent=2), encoding="utf-8")

    benchmark = {
        "render_and_qa_seconds": elapsed,
        "process_ram_mb": ram_mb,
        "gpu_vram_used_mib": vram_used,
        "gpu_vram_total_mib": vram_total,
        "engine": "Stylized 2D procedural rig + audio-reactive lip-sync + FFmpeg H.264/AAC (CPU; 0 extra VRAM)",
    }
    (out_dir / "benchmark.json").write_text(json.dumps(benchmark, indent=2), encoding="utf-8")

    qa = {
        "gate_state": "READY_FOR_REVIEW",
        "publication_authorized": False,
        "duration_seconds": duration,
        "resolution": [1080, 1920],
        "fps": fps,
        "full_decode": "passed",
        "audio": {"integrated_lufs": lufs, "true_peak_dbfs": peak, "final_mix_whisper_token_similarity": sim},
        "portraits": portraits,
        "benchmark": benchmark,
        "sha256": {"final.mp4": sha256_file(final_mp4), "contact-sheet.png": sha256_file(out_dir / "contact-sheet.png")},
    }
    (out_dir / "qa.json").write_text(json.dumps(qa, indent=2), encoding="utf-8")

    # Sync to NEXUS_EXCHANGE/artifacts/persona-factory/pilot-001/
    DRIVE_PILOT.mkdir(parents=True, exist_ok=True)
    deliverables = ["final.mp4", "contact-sheet.png", "context-1-studio.png", "context-2-cafe.png", "context-3-review.png", "script.txt", "caption.txt", "rights.json", "qa.json", "benchmark.json"]
    for name in deliverables:
        shutil.copy2(out_dir / name, DRIVE_PILOT / name)
    return {"status": "COMPLETED", "drive_dir": str(DRIVE_PILOT), "files": len(deliverables), "lufs": lufs, "peak": peak, "asr": sim, "elapsed_s": elapsed, "vram_used_mib": vram_used}


if __name__ == "__main__":
    print(json.dumps(run_pilot(ROOT / "data/persona-factory/pilot-001"), indent=2))
