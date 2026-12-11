"""Phase 5: Photorealistic Persona Video Pilot (pilot-002) — Maya Linwood (SSD-1B Apache-2.0) + audio-reactive jaw/lip micro-motion + real Squoosh demo."""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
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
MAYA_DIR = ROOT / "data/persona-factory/maya-photoreal"
SQUOOSH_FRAMES = ROOT / "data/browser-capture-squoosh/frames"
DRIVE_PILOT2 = Path(r"G:\Meu Drive\NEXUS_EXCHANGE\artifacts\persona-factory\pilot-002")
FONT_DIR = Path("C:/Windows/Fonts")


def font(size: int, name: str = "arialbd.ttf") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / name), size)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def animate_portrait_frame(base_rgb: np.ndarray, mouth_level: float, sec: float) -> Image.Image:
    """Apply subtle audio-reactive lower-lip/jaw motion and natural breathing zoom on a photorealistic portrait."""
    h, w, _ = base_rgb.shape
    out = base_rgb.copy()
    # Localized vertical micro-stretch in mouth/chin band (~39%-49% height, ~42%-58% width on 01-frontal.png)
    if mouth_level > 0.14:
        shift = min(7, int(round(mouth_level * 6.5)))
        y1, y2 = int(h * 0.39), int(h * 0.50)
        x1, x2 = int(w * 0.42), int(w * 0.58)
        patch = base_rgb[y1:y2, x1:x2]
        ph, pw, _ = patch.shape
        stretched = np.asarray(Image.fromarray(patch).resize((pw, ph + shift), Image.Resampling.BILINEAR))
        # Soft feather mask so transition blends smoothly into jaw
        yy = np.linspace(-1, 1, ph)[:, None]
        xx = np.linspace(-1, 1, pw)[None, :]
        mask = np.clip(1.0 - (xx * xx + yy * yy), 0.0, 1.0)[..., None]
        blended = (stretched[:ph] * mask + patch * (1.0 - mask)).astype(np.uint8)
        out[y1:y2, x1:x2] = blended

    im = Image.fromarray(out)
    # Subtle breathing camera micro-scale & micro-pan
    zoom = 1.018 + 0.012 * math.sin(sec * 1.1)
    dx = (w - w / zoom) / 2 + 4 * math.sin(sec * 0.8)
    dy = (h - h / zoom) / 2 + 2 * math.cos(sec * 1.0)
    return im.transform((w, h), Image.Transform.EXTENT, (dx, dy, dx + w / zoom, dy + h / zoom), Image.Resampling.BILINEAR)


def run_pilot_002(out_dir: Path) -> dict:
    t0 = time.perf_counter()
    out_dir.mkdir(parents=True, exist_ok=True)

    frontal_arr = np.asarray(Image.open(MAYA_DIR / "01-frontal.png").convert("RGB").resize((768, 768), Image.Resampling.LANCZOS))
    office_im = Image.open(MAYA_DIR / "03-office.png").convert("RGB").resize((660, 660), Image.Resampling.LANCZOS)
    demo_maya_im = Image.open(MAYA_DIR / "05-product-demo.png").convert("RGB").resize((660, 660), Image.Resampling.LANCZOS)
    squoosh_imgs = [
        Image.open(SQUOOSH_FRAMES / name).convert("RGB").resize((940, 606), Image.Resampling.LANCZOS)
        for name in ("01-landing.png", "02-loaded.png", "03-compressed.png")
    ]

    duration = 20
    fps = 30
    rate = 48000
    narration_lines = [
        (0.30, "Need to shrink a large image without losing clarity? Here is Squoosh, a free browser utility."),
        (6.40, "In our measured test, a four megabyte PNG compressed down to one sixty one kilobytes with MozJPEG."),
        (13.60, "It runs locally in your browser with split preview. I am Maya, a virtual AI presenter."),
    ]
    mix = np.zeros(rate * duration, dtype=np.float64)
    captions = []

    with tempfile.TemporaryDirectory(prefix="nexus-p002-") as tmp:
        tmp_path = Path(tmp)
        wav_files, lengths = [], []
        for i, (start_s, txt) in enumerate(narration_lines):
            wpath = tmp_path / f"line-{i}.wav"
            subprocess.run([str(VENV_PY), "-m", "piper", "-m", str(PIPER_MODEL), "-f", str(wpath)], input=txt + "\n", text=True, check=True, timeout=40)
            samples = np.frombuffer(subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(wpath), "-ar", str(rate), "-ac", "1", "-f", "f32le", "-"], timeout=15), dtype="<f4")
            st = round(start_s * rate)
            end_cap = min(len(mix), st + len(samples))
            mix[st:end_cap] += 0.65 * samples[: end_cap - st]
            wav_files.append(str(wpath))
            lengths.append(len(samples) / rate)

        conf = tmp_path / "asr.json"
        conf.write_text(json.dumps({"model": str(WHISPER_MODEL), "files": wav_files, "language": "en"}))
        alignment = json.loads(subprocess.check_output([str(VENV_PY), "-B", "-m", "nexus.operations.media_factory.local_asr", str(conf)], cwd=ROOT, timeout=120))
        for (start_s, txt), words, length in zip(narration_lines, alignment, lengths):
            authored = txt.split()
            norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
            if [norm(w) for w in authored] != [norm(w["text"]) for w in words]:
                words = [{"start": k * length / len(authored), "end": (k + 1) * length / len(authored)} for k in range(len(authored))]
            for k in range(0, len(words), 5):
                chunk = words[k : k + 5]
                captions.append({"start": start_s + chunk[0]["start"], "end": start_s + chunk[-1]["end"] + 0.06, "text": " ".join(authored[k : k + 5])})

        spf = rate // fps
        rms = [float(np.sqrt(np.mean(mix[f * spf : (f + 1) * spf] ** 2) + 1e-9)) for f in range(duration * fps)]
        max_rms = max(rms) or 1.0
        mouth_levels = [min(1.0, (v / max_rms) * 1.45) for v in rms]

        t = np.arange(len(mix)) / rate
        bed = 0.007 * np.sin(2 * np.pi * 130.8 * t) + 0.005 * np.sin(2 * np.pi * 196.0 * t)
        raw_wav = tmp_path / "raw.wav"
        mix_wav = out_dir / "mix.wav"
        with wave.open(str(raw_wav), "wb") as out:
            out.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            out.writeframes((np.clip(mix + bed, -0.95, 0.95) * 32767).astype("<i2").tobytes())
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(raw_wav), "-af", "highpass=f=85,equalizer=f=3000:t=q:w=1.2:g=2.2,loudnorm=I=-16:TP=-1.5:LRA=7", "-ar", str(rate), "-ac", "1", str(mix_wav)],
            check=True,
        )

        # 1. Short 6-second animation test clip (lipsync-test-6s.mp4)
        test_mp4 = out_dir / "lipsync-test-6s.mp4"
        test_cmd = [
            "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "768x768", "-r", str(fps),
            "-i", "-", "-t", "6", "-i", str(mix_wav),
            "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", str(test_mp4),
        ]
        with subprocess.Popen(test_cmd, stdin=subprocess.PIPE) as ptest:
            for f_idx in range(6 * fps):
                ptest.stdin.write(animate_portrait_frame(frontal_arr, mouth_levels[f_idx], f_idx / fps).tobytes())
            ptest.stdin.close()
            if ptest.wait():
                raise RuntimeError("6s lipsync test encode failed")

    # 2. Full 20s 1080x1920 virtual UGC video (pilot-002/final.mp4)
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
            d.rectangle((42, 42, 1038, 1878), outline="#b8b29a", width=2)
            d.rounded_rectangle((70, 72, 1010, 132), radius=10, fill="#1b2324")
            d.text((540, 102), "VIRTUAL PRESENTER (AI SYNTHETIC)  ·  PHOTOREAL PILOT-002", font=font(23, "consolab.ttf"), fill="#c8ff00", anchor="mm")

            # Top presenter window (animated photorealistic Maya)
            d.rounded_rectangle((66, 156, 1014, 804), radius=16, fill="#1b2324")
            if sec < 6.4:
                pres = animate_portrait_frame(frontal_arr, mouth_levels[f_idx], sec).resize((640, 640), Image.Resampling.LANCZOS)
                frame.paste(pres, (220, 160))
            elif sec < 13.6:
                frame.paste(demo_maya_im.resize((640, 640), Image.Resampling.LANCZOS), (220, 160))
            else:
                frame.paste(office_im.resize((640, 640), Image.Resampling.LANCZOS), (220, 160))

            # Bottom real Squoosh demo frame
            demo_idx = 0 if sec < 6.4 else (1 if sec < 11.0 else 2)
            d.rounded_rectangle((66, 830, 1014, 1446), radius=14, fill="#1b2324")
            frame.paste(squoosh_imgs[demo_idx], (70, 836))

            cap = next((c["text"] for c in captions if c["start"] <= sec < c["end"]), None)
            if cap:
                fcap = font(40)
                while fcap.getlength(cap) > 860 and fcap.size > 24:
                    fcap = font(fcap.size - 1)
                d.rounded_rectangle((77, 1510, 1003, 1618), radius=12, fill="#1b2324")
                d.text((540, 1564), cap, fill="#eee9d9", font=fcap, anchor="mm")

            d.text((74, 1785), "PERSONA FACTORY PILOT-002  /  SSD-1B APACHE-2.0  /  NO AFFILIATION", font=font(21, "consola.ttf"), fill="#515b55")
            proc.stdin.write(frame.tobytes())
            if round(sec, 2) in sheet_times:
                sheet_frames.append((sec, frame.resize((330, 586), Image.Resampling.LANCZOS)))
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Pilot-002 render failed")

    # Contact sheet
    sheet = Image.new("RGB", (1050, 1260), "#242724")
    sd = ImageDraw.Draw(sheet)
    for i, (sec, thumb) in enumerate(sheet_frames[:6]):
        x, y = (i % 3) * 345 + 15, (i // 3) * 625 + 15
        sheet.paste(thumb, (x, y))
        sd.text((x, y + 592), f"{sec:05.2f}s", font=font(20, "consola.ttf"), fill="#eeeecc")
    sheet.save(out_dir / "contact-sheet.png")

    # Copy all 5 photoreal Maya portraits + consistency review into pilot-002 bundle
    for name in ("01-frontal.png", "02-three-quarter.png", "03-office.png", "04-everyday.png", "05-product-demo.png", "consistency-review.json"):
        shutil.copy2(MAYA_DIR / name, out_dir / name)

    # QA
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(final_mp4), "-f", "null", "-"], check=True)
    ebur = subprocess.run(["ffmpeg", "-i", str(final_mp4), "-filter_complex", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    lufs = float(re.findall(r"I:\s+(-?\d+\.\d+)\s+LUFS", ebur)[-1])
    peak = float(re.findall(r"Peak:\s+(-?\d+\.\d+)\s+dBFS", ebur)[-1])

    with tempfile.TemporaryDirectory(prefix="nexus-p2qa-") as tmp:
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
    (out_dir / "script.txt").write_text("\n\n".join(f"{s:05.2f}s  {t}" for s, t in narration_lines) + "\n", encoding="utf-8")
    (out_dir / "caption.txt").write_text(
        "Virtual AI presenter demo (Maya Linwood, synthetic character & voice): compressing a 3.99 MB PNG down to 161 KB (-96.0%) locally in Squoosh using MozJPEG.\n\n"
        "Synthetic narration via Piper Kathleen (Cori Samuel, Hi-Fi TTS reader 92, CC BY 4.0).\n\n#VirtualPresenter #WebTools #Squoosh\n",
        encoding="utf-8",
    )
    rights = {
        "pilot_id": "persona-factory-pilot-002",
        "persona_id": "persona-maya-001",
        "publication_authorized": False,
        "synthetic_disclosure": True,
        "items": [
            {"asset": "Photorealistic Maya Linwood portraits (01..05)", "origin": "Local GPU generation via segmind/SSD-1B (Apache-2.0, zero InsightFace, zero real-person likeness)", "commercial_use": "Apache-2.0 commercial-safe"},
            {"asset": "Squoosh demonstration", "origin": "Isolated Playwright capture on original procedural PNG", "commercial_use": "Factual demonstration; no affiliation"},
            {"asset": "Narration", "origin": "Local Piper en_US-kathleen-medium (Cori Samuel, CC BY 4.0 lineage)", "commercial_use": "Attribution provided"},
        ],
        "visual_limitations": [
            "Lip-sync uses lightweight audio-reactive jaw/mouth micro-warp rather than full neural phoneme synthesis (MuseTalk requires Python 3.10 + compiled CUDA mmcv/mmpose environment on D:).",
            "Minor facial geometry drift between prompt+seed contexts without a trained synthetic LoRA."
        ],
    }
    (out_dir / "rights.json").write_text(json.dumps(rights, indent=2), encoding="utf-8")

    qa = {
        "gate_state": "READY_FOR_REVIEW",
        "publication_authorized": False,
        "duration_seconds": duration,
        "resolution": [1080, 1920],
        "fps": fps,
        "full_decode": "passed",
        "audio": {"integrated_lufs": lufs, "true_peak_dbfs": peak, "final_mix_whisper_token_similarity": sim},
        "render_and_qa_seconds": elapsed,
        "lipsync_test_clip": "lipsync-test-6s.mp4",
        "sha256": {"final.mp4": sha256_file(final_mp4), "lipsync-test-6s.mp4": sha256_file(out_dir / "lipsync-test-6s.mp4")},
    }
    (out_dir / "qa.json").write_text(json.dumps(qa, indent=2), encoding="utf-8")

    DRIVE_PILOT2.mkdir(parents=True, exist_ok=True)
    sync_files = [
        "final.mp4", "lipsync-test-6s.mp4", "contact-sheet.png",
        "01-frontal.png", "02-three-quarter.png", "03-office.png", "04-everyday.png", "05-product-demo.png",
        "consistency-review.json", "script.txt", "caption.txt", "rights.json", "qa.json",
    ]
    for name in sync_files:
        shutil.copy2(out_dir / name, DRIVE_PILOT2 / name)
    return {"status": "COMPLETED", "drive_dir": str(DRIVE_PILOT2), "files": len(sync_files), "lufs": lufs, "peak": peak, "asr": sim, "elapsed_s": elapsed}


if __name__ == "__main__":
    print(json.dumps(run_pilot_002(ROOT / "data/persona-factory/pilot-002"), indent=2))
