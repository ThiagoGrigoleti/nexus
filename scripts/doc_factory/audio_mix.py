"""Declarative procedural soundtrack + mobile-friendly voice mastering."""
from __future__ import annotations

import subprocess
import tempfile
import wave
from pathlib import Path
import numpy as np

from .schema import EpisodeBlueprint

PRESETS: dict[str, dict] = {
    "marimba": {
        "chords": ((130.8, 196.0), (146.8, 220.0), (116.5, 174.6), (130.8, 196.0), (110.0, 164.8), (130.8, 261.6)),
        "step": 0.52,
        "decay": 18.0,
        "base_plucked": 261.6,
        "step_hz": 24.0,
    },
    "oceanic": {
        "chords": ((82.4, 123.5), (98.0, 146.8), (73.4, 110.0), (87.3, 130.8), (82.4, 164.8), (98.0, 146.8)),
        "step": 0.78,
        "decay": 12.0,
        "base_plucked": 164.8,
        "step_hz": 18.0,
    },
    "investigative": {
        "chords": ((110.0, 164.8), (123.5, 185.0), (98.0, 146.8), (110.0, 164.8), (103.8, 155.6), (110.0, 220.0)),
        "step": 0.62,
        "decay": 16.0,
        "base_plucked": 220.0,
        "step_hz": 20.0,
    },
    "retro_pulse": {
        "chords": ((110.0, 165.0), (130.8, 196.0), (146.8, 220.0), (123.5, 185.0), (110.0, 165.0), (146.8, 220.0)),
        "step": 0.50,
        "decay": 20.0,
        "base_plucked": 293.7,
        "step_hz": 22.0,
    },
    "cipher_pulse": {
        "chords": ((98.0, 146.8), (116.5, 174.6), (130.8, 196.0), (98.0, 146.8), (110.0, 164.8), (130.8, 261.6)),
        "step": 0.46,
        "decay": 22.0,
        "base_plucked": 329.6,
        "step_hz": 26.0,
    },
    "minimal_grid": {
        "chords": ((123.5, 185.0), (110.0, 164.8), (146.8, 220.0), (130.8, 196.0), (123.5, 185.0), (146.8, 293.7)),
        "step": 0.56,
        "decay": 17.0,
        "base_plucked": 246.9,
        "step_hz": 20.0,
    },
}


def mix_and_master(bp: EpisodeBlueprint, mix_wav: Path) -> None:
    """Layer a voice-ducked procedural soundtrack and master for mobile speakers."""
    with wave.open(str(mix_wav), "rb") as src:
        params = src.getparams()
        base = np.frombuffer(src.readframes(src.getnframes()), dtype="<i2").astype(np.float64) / 32768.0

    rate = params.framerate
    t = np.arange(len(base), dtype=np.float64) / rate
    total = len(base) / rate
    fade = np.minimum(1.0, np.minimum(t / 0.5, (total - t) / 1.1))

    # Simple RMS envelope follower on voice track to duck music bed under speech
    win = max(1, int(rate * 0.08))
    kernel = np.ones(win) / win
    voice_env = np.sqrt(np.convolve(base * base, kernel, mode="same") + 1e-9)
    duck = np.clip(1.0 - 2.6 * voice_env, 0.45, 1.0)

    cfg = PRESETS[bp.soundtrack.preset]
    bed = np.zeros_like(t)
    chords = cfg["chords"]
    gain = bp.soundtrack.bed_gain
    for i, sc in enumerate(bp.scenes):
        start, end = sc.start, sc.start + sc.duration
        u = np.clip((t - start) / max(0.01, end - start), 0.0, 1.0)
        env = np.sin(np.pi * u) ** 1.5
        for freq in chords[i % len(chords)]:
            bed += env * np.sin(2 * np.pi * freq * t) * gain
        for beat in np.arange(start + 0.35, end, cfg["step"]):
            offset = np.maximum(t - beat, 0.0)
            bed += (t >= beat) * np.exp(-offset * cfg["decay"]) * np.sin(
                2 * np.pi * (cfg["base_plucked"] + (i % 6) * cfg["step_hz"]) * offset
            ) * (gain * 0.65)

    combined = np.clip(base + fade * duck * bed, -0.96, 0.96)

    with tempfile.TemporaryDirectory(prefix="nexus-master-") as tmp:
        raw_out = Path(tmp) / "pre_master.wav"
        mastered = Path(tmp) / "mastered.wav"
        with wave.open(str(raw_out), "wb") as out:
            out.setparams(params)
            out.writeframes((combined * 32767.0).astype("<i2").tobytes())

        # Mobile-optimized voice clarity & loudness chain:
        # 1) highpass 85Hz removes low rumble
        # 2) gentle +2.2dB presence shelf around 3kHz for phone speaker intelligibility
        # 3) gentle dynamic compression for consistent level
        # 4) loudnorm targeting -16 LUFS / -1.5 dBTP (mobile social standard)
        af = (
            "highpass=f=85,"
            "equalizer=f=3000:t=q:w=1.2:g=2.2,"
            "acompressor=threshold=-20dB:ratio=2.4:attack=10:release=120:makeup=1.5,"
            f"loudnorm=I={bp.soundtrack.target_lufs}:TP={bp.soundtrack.true_peak_db}:LRA=7"
        )
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(raw_out), "-af", af, "-ar", str(rate), "-ac", "1", str(mastered)],
            check=True,
            timeout=60,
        )
        mix_wav.write_bytes(mastered.read_bytes())
