import json
import subprocess
import wave
from pathlib import Path

import numpy as np

here = Path(__file__).resolve().parent
root = here.parents[2]
python = root / ".venv/Scripts/python.exe"
models = root / "data/phase4-models"
rate = 48000
duration = 10
mix = np.zeros(rate * duration)
rng = np.random.default_rng(40)
voices = [(0.40, "Large image? Try compressing it in your browser."),
          (5.22, "Open an image. Choose a codec. Then export.")]
files = []
for index, (offset, line) in enumerate(voices):
    path = here / f"voice-{index}.wav"
    subprocess.run([str(python), "-m", "piper", "-m",
                    str(models / "piper/en_US-kathleen-medium/en_US-kathleen-medium.onnx"),
                    "-f", str(path)], input=line+"\n", text=True, check=True)
    samples = np.frombuffer(subprocess.check_output(["ffmpeg","-v","error","-i",str(path),
                           "-ar",str(rate),"-ac","1","-f","f32le","-"]), dtype="<f4")
    start = round(offset * rate)
    assert start + len(samples) <= len(mix)
    mix[start:start+len(samples)] += .65*samples
    files.append(str(path))

for offset, seconds, kind in [(1.35,.28,"marker"), (4.70,.45,"wipe"), (5.33,.15,"card"), (6.35,.25,"marker")]:
    t = np.arange(round(seconds*rate))/rate
    envelope = np.sin(np.pi*t/seconds)**2
    if kind == "marker":
        noise = rng.normal(0,1,len(t))
        signal = np.diff(noise, prepend=0) * envelope * .025
    else:
        signal = (np.sin(2*np.pi*(220*t+390*t*t))*.045 + rng.normal(0,.012,len(t))) * envelope
    start = round(offset*rate)
    mix[start:start+len(t)] += signal
with wave.open(str(here/"mix.wav"), "wb") as f:
    f.setparams((1,2,rate,0,"NONE","not compressed"))
    f.writeframes((np.clip(mix,-.92,.92)*32767).astype("<i2").tobytes())
cfg = here/"asr-config.json"
cfg.write_text(json.dumps({"model":str(models/"whisper-tiny"),"files":files,"language":"en"}), encoding="utf-8")
words=subprocess.check_output([str(python),"-B","-m","nexus.operations.media_factory.local_asr",str(cfg)],
                              cwd=root, timeout=60)
(here/"word-timing.json").write_bytes(words)
