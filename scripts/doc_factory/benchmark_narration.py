"""Phase 2 Narration Engine Benchmark: Piper vs Kokoro-82M vs Chatterbox Turbo 350M."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.doc_factory.narration_engine import synthesize_batch

VENV_PY = ROOT / ".venv/Scripts/python.exe"
WHISPER_MODEL = ROOT / "data/phase4-models/whisper-tiny"

SAMPLE_TEXT = (
    "You click a link, and in a blink, a whole page appears. "
    "But in that tiny fraction of a second, your browser triggers a silent relay across the planet. "
    "First, it needs a real address—so a lookup called DNS translates the name into numbers."
)

OUT_DIR = Path(r"G:\Meu Drive\NEXUS_EXCHANGE\artifacts\beyond-default\quality-sprint-01\narration-samples")


def asr_score(wav_path: Path, expected_text: str) -> float:
    with tempfile.TemporaryDirectory(prefix="nexus-bench-asr-") as tmp:
        tmp_dir = Path(tmp)
        wav16 = tmp_dir / "s16.wav"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(wav_path), "-ar", "16000", "-ac", "1", str(wav16)],
            check=True,
            timeout=30,
        )
        conf = tmp_dir / "asr.json"
        conf.write_text(json.dumps({"model": str(WHISPER_MODEL), "files": [str(wav16)], "language": "en"}))
        words = json.loads(
            subprocess.check_output(
                [str(VENV_PY), "-B", "-m", "nexus.operations.media_factory.local_asr", str(conf)],
                cwd=ROOT,
                text=True,
                timeout=120,
            )
        )[0]
    norm = lambda s: [t for t in re.findall(r"[a-z0-9]+", s.lower()) if t]
    exp = norm(expected_text)
    rec = norm(" ".join(w["text"] for w in words))
    overlap = sum((Counter(exp) & Counter(rec)).values())
    return round(2 * overlap / max(1, len(exp) + len(rec)), 3)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    candidates = [
        ("piper-kathleen-baseline", "piper", "en_US-kathleen-medium", 1.0),
        ("kokoro-af_heart", "kokoro", "af_heart", 1.0),
        ("kokoro-am_michael", "kokoro", "am_michael", 1.0),
        ("kokoro-af_bella", "kokoro", "af_bella", 1.0),
        ("kokoro-am_fenrir", "kokoro", "am_fenrir", 1.0),
        ("chatterbox-turbo-default", "chatterbox_turbo", "default", 1.0),
    ]
    report = {
        "sample_text": SAMPLE_TEXT,
        "human_listening": "not performed by agent (WAV samples delivered for operator auditory review)",
        "results": [],
    }
    for label, engine, voice, speed in candidates:
        print(f"=== Running {label} ({engine}/{voice}) ===", flush=True)
        entry: dict = {"label": label, "engine": engine, "voice": voice, "speed": speed}
        try:
            with tempfile.TemporaryDirectory(prefix=f"bench-{label}-") as tmp:
                meta = synthesize_batch(
                    [SAMPLE_TEXT],
                    Path(tmp),
                    engine=engine,  # type: ignore[arg-type]
                    voice=voice,
                    speed=speed,
                    allow_fallback=False,
                )
                dst_wav = OUT_DIR / f"{label}.wav"
                dst_wav.write_bytes(Path(meta["files"][0]).read_bytes())
                dur = meta["durations"][0]
                sim = asr_score(dst_wav, SAMPLE_TEXT)
                entry.update(
                    {
                        "status": "OK",
                        "wav_file": dst_wav.name,
                        "license": meta["license"],
                        "model_id": meta["model_id"],
                        "device": meta["device"],
                        "duration_seconds": dur,
                        "load_seconds": meta["load_seconds"],
                        "generate_seconds": meta["generate_seconds"],
                        "rtf": round(meta["generate_seconds"] / max(0.01, dur), 3),
                        "peak_ram_mb": meta["peak_ram_mb"],
                        "peak_vram_mb": meta["peak_vram_mb"],
                        "whisper_asr_similarity": sim,
                    }
                )
                print(
                    f"  OK: dur={dur:.2f}s load={meta['load_seconds']:.2f}s gen={meta['generate_seconds']:.2f}s "
                    f"vram={meta['peak_vram_mb']:.1f}MB ram={meta['peak_ram_mb']:.1f}MB asr={sim}",
                    flush=True,
                )
        except Exception as exc:
            entry["status"] = "ERROR"
            entry["error"] = str(exc)[:600]
            print(f"  ERROR: {entry['error']}", flush=True)
        report["results"].append(entry)

    out_json = OUT_DIR / "narration-benchmark.json"
    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved benchmark report to {out_json}")


if __name__ == "__main__":
    main()
