"""Phase 3: Isolated Playwright Browser Capture Engine + Squoosh compression pilot."""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def generate_original_test_photo(out_path: Path, width: int = 1600, height: int = 1200) -> dict[str, Any]:
    """Generate a rich 100% original PNG image with gradients, geometry, and fine noise for real compression testing."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, width, dtype=np.float32)[None, :]
    r = np.clip(35 + 195 * x + 25 * np.sin(14 * y), 0, 255)
    g = np.clip(45 + 165 * y + 35 * np.cos(12 * x), 0, 255)
    b = np.clip(65 + 140 * (1 - x * y), 0, 255)
    noise = np.random.default_rng(42).normal(0, 9.0, (height, width, 3))
    arr = np.clip(np.stack([r, g, b], axis=-1) + noise, 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, mode="RGB")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((110, 110, width - 110, height - 110), radius=36, outline="#c8ff00", width=14)
    for i in range(6):
        rad = 80 + i * 55
        d.ellipse((width // 2 - rad, height // 2 - rad, width // 2 + rad, height // 2 + rad), outline="#eee9d9", width=5)
    im.save(out_path, format="PNG")
    return {"path": str(out_path), "width": width, "height": height, "bytes": out_path.stat().st_size}


def frames_to_footage(frames: list[Path], out_mp4: Path, fps: int = 30, seconds_per_frame: float = 1.2) -> Path:
    """Assemble captured PNG screenshots into an H.264 MP4 footage clip for procedural_editorial.py."""
    if not frames:
        raise ValueError("No frames provided for footage export")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nexus-footage-") as tmp:
        concat_file = Path(tmp) / "list.txt"
        lines = []
        for f in frames:
            safe = str(f.resolve()).replace("\\", "/").replace("'", "'\\''")
            lines.append(f"file '{safe}'")
            lines.append(f"duration {seconds_per_frame:.2f}")
        lines.append(f"file '{str(frames[-1].resolve()).replace('\\', '/')}'")
        concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-y",
                "-f", "concat", "-safe", "0", "-i", str(concat_file),
                "-vf", f"fps={fps},scale=trunc(iw/2)*2:trunc(ih/2)*2",
                "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(out_mp4),
            ],
            check=True,
            timeout=60,
        )
    return out_mp4


def add_callout_overlay(image_path: Path, label: str, box: tuple[int, int, int, int] | None = None) -> None:
    """Add a clean Beyond Default #c8ff00 highlight callout onto a captured frame."""
    with Image.open(image_path) as raw:
        im = raw.convert("RGBA")
    d = ImageDraw.Draw(im)
    if box:
        d.rectangle(box, outline="#c8ff00", width=6)
    d.rounded_rectangle((18, 18, 18 + min(im.width - 36, max(240, len(label) * 15 + 36)), 66), radius=8, fill="#1b2324", outline="#c8ff00", width=3)
    try:
        f = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 22)
    except OSError:
        f = ImageFont.load_default()
    d.text((34, 42), label, fill="#c8ff00", font=f, anchor="lm")
    im.convert("RGB").save(image_path)


def run_squoosh_pilot(output_dir: Path, viewport: tuple[int, int] = (900, 580)) -> dict[str, Any]:
    """Run an isolated headless Playwright capture on https://squoosh.app/ compressing an original PNG."""
    output_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = output_dir / "frames"
    frames_dir.mkdir(exist_ok=True)
    sample_png = output_dir / "original-sample.png"
    original_info = generate_original_test_photo(sample_png)

    report: dict[str, Any] = {
        "tool": "Squoosh (https://squoosh.app/)",
        "isolated_profile": True,
        "viewport": list(viewport),
        "original": original_info,
        "compressed": None,
        "status": "BLOCKED",
        "blocker": None,
        "footage_mp4": None,
        "frames": [],
    }

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        report["blocker"] = f"Playwright unavailable: {exc}"
        (output_dir / "capture-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True, channel="chrome")
            except Exception:
                browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": viewport[0], "height": viewport[1]},
                accept_downloads=True,
                storage_state=None,
            )
            page = context.new_page()
            page.goto("https://squoosh.app/", wait_until="networkidle", timeout=30000)
            f0 = frames_dir / "01-landing.png"
            page.screenshot(path=str(f0))
            add_callout_overlay(f0, "SQUOOSH.APP  //  ISOLATED CAPTURE")

            file_input = page.locator("input[type='file']").first
            file_input.set_input_files(str(sample_png))
            # Wait for Squoosh right-pane encoder to finish compressing and expose its download link
            page.locator("a[download]").nth(1).wait_for(state="visible", timeout=25000)
            time.sleep(2.5)
            download_link = page.locator("a[download]").last

            f1 = frames_dir / "02-loaded.png"
            page.screenshot(path=str(f1))
            add_callout_overlay(f1, f"ORIGINAL PNG: {original_info['bytes'] / 1024:.0f} KB")

            # Download the real compressed output from the right pane to measure exact bytes on disk
            with page.expect_download(timeout=15000) as dl_info:
                download_link.click()
            dl = dl_info.value
            ext = Path(dl.suggested_filename or "compressed.jpg").suffix or ".jpg"
            compressed_path = output_dir / f"squoosh-compressed{ext}"
            dl.save_as(str(compressed_path))
            comp_bytes = compressed_path.stat().st_size
            reduction_pct = round((1.0 - comp_bytes / original_info["bytes"]) * 100.0, 1)

            f2 = frames_dir / "03-compressed.png"
            page.screenshot(path=str(f2))
            add_callout_overlay(
                f2,
                f"COMPRESSED: {comp_bytes / 1024:.0f} KB  (-{reduction_pct}%)",
                box=(viewport[0] - 320, viewport[1] - 110, viewport[0] - 16, viewport[1] - 16),
            )

            browser.close()

        captured = [f0, f1, f2]
        footage_mp4 = output_dir / "squoosh-capture.mp4"
        frames_to_footage(captured, footage_mp4, fps=30, seconds_per_frame=1.8)

        report.update({
            "status": "CAPTURED",
            "compressed": {
                "path": str(compressed_path),
                "filename": compressed_path.name,
                "bytes": comp_bytes,
                "reduction_percent": reduction_pct,
            },
            "footage_mp4": str(footage_mp4),
            "frames": [str(f) for f in captured],
        })
    except Exception as exc:
        report["blocker"] = f"External Squoosh capture failed: {exc}"

    (output_dir / "capture-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
