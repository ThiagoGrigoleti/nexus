"""Optional Faster Whisper subprocess. Existing local model files only."""
import json
import subprocess
import sys
from pathlib import Path


def main():
    from faster_whisper import WhisperModel
    import numpy as np

    config = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    model = WhisperModel(config["model"], device="cpu", compute_type="int8",
                         local_files_only=True, cpu_threads=2, num_workers=1)
    result = []
    for filename in config["files"]:
        if config.get("decode_pcm", True):
            pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-i", filename,
                                           "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
                                          stdin=subprocess.DEVNULL, timeout=20)
            audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        else:
            audio = filename
        segments, _ = model.transcribe(audio, language=config.get("language", "pt"), beam_size=2, word_timestamps=True)
        result.append([{"start": word.start, "end": word.end, "text": word.word.strip()}
                       for segment in segments for word in segment.words or [] if word.word.strip()])
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()

