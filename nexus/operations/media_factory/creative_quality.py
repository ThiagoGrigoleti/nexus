from array import array
from contextlib import contextmanager
import math
import statistics
import subprocess
import threading
import time

from .engines import probe

RUBRIC_VERSION = "anti-slop-1"
CRITICAL = ("intact", "grounded_script", "asset_rights", "no_clipping", "visible_content", "caption_timing")


@contextmanager
def resources():
    result = {"wall_seconds": 0.0, "process_tree_peak_rss_mib": None, "gpu_device_peak_mib": None}
    active = threading.Event()

    def sample():
        try:
            import psutil
            process = psutil.Process()
        except ImportError:
            process = None
        iteration = 0
        while not active.is_set():
            if process:
                total = 0
                for child in [process, *process.children(recursive=True)]:
                    try:
                        total += child.memory_info().rss
                    except psutil.Error:
                        continue
                result["process_tree_peak_rss_mib"] = max(result["process_tree_peak_rss_mib"] or 0, round(total / 1048576, 1))
            if iteration % 8 == 0:
                try:
                    value = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                                    timeout=1, stderr=subprocess.DEVNULL)
                    used = int(value.decode().splitlines()[0])
                    result["gpu_device_peak_mib"] = max(result["gpu_device_peak_mib"] or 0, used)
                except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                    pass
            iteration += 1
            active.wait(0.25)

    monitor = threading.Thread(target=sample, daemon=True)
    started = time.monotonic()
    monitor.start()
    try:
        yield result
    finally:
        result["wall_seconds"] = round(time.monotonic() - started, 3)
        active.set()
        monitor.join(timeout=1.2)


def measure_audio(context, video):
    pcm = context.command(["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-map", "0:a:0",
                           "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1"])
    data = array("h", pcm)
    if not data:
        return {"peak_dbfs": -120.0, "rms_dbfs": -120.0, "near_ceiling_fraction": 0.0, "active_blocks_fraction": 0.0}
    peak = max(abs(value) for value in data)
    rms = math.sqrt(statistics.mean(value * value for value in data))
    blocks = [data[i:i+800] for i in range(0, len(data), 800)]
    active = sum(max(abs(v) for v in block) >= 800 for block in blocks)
    def db(value):
        return round(20 * math.log10(max(1, value) / 32768), 2)
    return {"peak_dbfs": db(peak), "rms_dbfs": db(rms),
            "near_ceiling_fraction": round(sum(abs(x) >= 32760 for x in data) / len(data), 6),
            "active_blocks_fraction": round(active / len(blocks), 4)}


def sample_frames(context, video, times, prefix):
    thumbnails, luminance = [], []
    for index, timestamp in enumerate(times, start=1):
        name = f"{prefix}-{index}.jpg"
        context.command(["ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{timestamp:.3f}",
                         "-i", str(video), "-frames:v", "1", "-vf", "scale=240:-2", name])
        file = context.path(name)
        raw = context.command(["ffmpeg", "-v", "error", "-nostdin", "-i", str(file), "-frames:v", "1",
                               "-vf", "scale=32:56,format=gray", "-f", "rawvideo", "pipe:1"])
        thumbnails.append(file)
        luminance.append(raw)
    contrast = [round(statistics.pstdev(frame), 2) for frame in luminance]
    motion = []
    for left, right in zip(luminance, luminance[1:]):
        motion.append(round(statistics.mean(abs(a - b) for a, b in zip(left, right, strict=True)), 2))
    return thumbnails, {"luma_contrast": contrast, "inter_sample_luma_difference": motion}


def media_info(context, video):
    metadata = probe(context, video)
    vs = next(stream for stream in metadata["streams"] if stream["codec_type"] == "video")
    return {"duration": float(metadata["format"]["duration"]), "width": vs["width"], "height": vs["height"],
            "codec": vs["codec_name"], "fps": vs["r_frame_rate"], "bytes": video.stat().st_size,
            "audio_codec": next(stream["codec_name"] for stream in metadata["streams"] if stream["codec_type"] == "audio")}

def exposed_insert(context, video, timestamp):
    raw = context.command(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{timestamp:.3f}", "-i", str(video),
                           "-frames:v", "1", "-vf", "crop=iw*0.66:ih*0.27:iw*0.17:ih*0.37,scale=32:24,format=gray",
                           "-f", "rawvideo", "pipe:1"])
    if not raw:
        return {"lit_fraction": 0.0, "contrast": 0.0}
    return {"lit_fraction": round(sum(pixel > 42 for pixel in raw) / len(raw), 3),
            "contrast": round(statistics.pstdev(raw), 2)}


def evaluate(metrics, *, grounded, media_rights, relevance, caption_timing):
    info, audio, frames = metrics["file"], metrics["audio"], metrics["visual"]
    return {
        "intact": (info["width"], info["height"]) in {(720, 1280),(1080, 1920)} and 30 <= info["duration"] <= 60
                  and info["codec"] == "h264" and info["audio_codec"] == "aac" and info["fps"] == "30/1",
        "grounded_script": grounded,
        "asset_rights": media_rights,
        "relevant_assets": relevance,
        "no_clipping": audio["near_ceiling_fraction"] < 0.0001 and audio["peak_dbfs"] <= -0.35,
        "audible_voice": -34 <= audio["rms_dbfs"] <= -9 and audio["active_blocks_fraction"] >= 0.58,
        "visible_content": len(frames["luma_contrast"]) == 3 and min(frames["luma_contrast"]) >= 8,
        "visual_variation": min(frames["inter_sample_luma_difference"], default=0) >= 1.25,
        "caption_timing": caption_timing,
    }


def passes(checks):
    return all(checks[name] for name in CRITICAL) and sum(checks.values()) >= 8

