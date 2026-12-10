"""Isolated Windows portrait renderer. Original procedural sprites and scenes."""
import argparse
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS, DURATION = 1080, 1920, 30, 10
PAPER = (236, 229, 211)
INK = (27, 34, 36)
MUTED = (83, 88, 79)
YELLOW = (246, 209, 51)
ROOT = Path(__file__).resolve().parents[1]
FONT = Path(r"C:/Windows/Fonts")
rng = np.random.default_rng(21)
grain = rng.normal(0, 3.5, (H, W, 1))
background = Image.fromarray(np.clip(np.array(PAPER) + grain, 0, 255).astype("uint8"))


def font(name, size):
    return ImageFont.truetype(str(FONT / name), size)


serif = font("georgiab.ttf", 126)
small = font("consola.ttf", 28)
label = font("arialbd.ttf", 41)
italic = font("georgiai.ttf", 36)


def smooth(x):
    x = min(max(x, 0), 1)
    return x * x * (3 - 2 * x)


def laptop():
    image = Image.new("RGBA", (900, 640))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((90, 65, 828, 495), radius=26, fill=INK, outline=(249, 244, 224), width=13)
    d.rectangle((124, 100, 794, 451), fill=(170, 172, 154))
    for y in range(109, 449, 9):
        for x in range(133, 790, 9):
            r = 1.4 + 1.5 * math.sin(x / 135 + y / 94) ** 2
            d.ellipse((x-r, y-r, x+r, y+r), fill=(58, 65, 59))
    d.rounded_rectangle((290, 168, 629, 383), radius=8, fill=PAPER, outline=INK, width=5)
    d.ellipse((518, 203, 565, 250), fill=YELLOW)
    d.polygon([(312, 357), (409, 244), (463, 309), (502, 267), (607, 357)], fill=INK)
    d.polygon([(70, 467), (842, 467), (887, 563), (832, 589), (63, 589), (10, 566)],
              fill=(74, 79, 72), outline=INK, width=8)
    for y in range(493, 551, 10):
        for x in range(119, 790, 12):
            d.ellipse((x, y, x + 4, y + 4), fill=(185, 184, 159))
    d.rounded_rectangle((365, 529, 540, 558), radius=6, fill=(153, 156, 136), outline=INK, width=3)
    return image.rotate(-5, resample=Image.Resampling.BICUBIC, expand=True)


sprite = laptop()


def scene(t, second=False):
    im = background.copy()
    d = ImageDraw.Draw(im)
    d.rectangle((52, 52, 1028, 1868), outline=(183, 178, 154), width=2)
    d.text((88, 120), "B E Y O N D   D E F A U L T", font=small, fill=INK)
    d.text((990, 120), "FIELD NOTES", font=small, fill=MUTED, anchor="ra")
    d.line((88, 182, 992, 182), fill=INK, width=3)
    d.text((88, 243), "TECHNIQUE  /  IMAGE WORKFLOW", font=small, fill=MUTED)
    a = ["Image", "compression."] if not second else ["Choose", "a codec."]
    local = t if not second else max(0, t - 4.7)
    for i, line in enumerate(a):
        position = smooth((local - .12 - i * .12) / .46)
        x, y = round(88 - (1-position)*24), 336 + 145*i
        if i:
            reveal = smooth((local - 1.35) / .65)
            if reveal:
                end = x + round(serif.getlength(line) * reveal)
                d.polygon([(x-4, y+77), (end, y+71), (end+7, y+124), (x-1, y+128)], fill=YELLOW)
        d.text((x, y), line, font=serif, fill=INK, anchor="lt")
    if not second:
        scale = .84 + .075*smooth(t/4.6)
        prop = sprite.resize((round(sprite.width*scale), round(sprite.height*scale)), Image.Resampling.BICUBIC)
        px, py = (W-prop.width)//2+round(14*t/4.6), 800-round(35*t/4.6)
        alpha = prop.getchannel("A")
        layer = Image.new("L", im.size)
        layer.paste(alpha, (px+12, py+19))
        im.paste((84, 80, 67), (0, 0, W, H), layer.filter(ImageFilter.GaussianBlur(15)).point(lambda v: v//3))
        im.paste(prop, (px, py), alpha)
    else:
        for i, title in enumerate(("OPEN IMAGE", "PICK CODEC", "EXPORT")):
            y = 845 + 153*i + round(44*(1-smooth((local-i*.12)/.6)))
            d.rectangle((104, y, 971, y+112), fill=(218, 211, 191), outline=INK, width=2)
            d.rectangle((104, y, 202, y+112), fill=YELLOW if i == 1 else INK)
            d.text((153, y+57), "ABC"[i], font=label, fill=INK if i == 1 else PAPER, anchor="mm")
            d.text((226, y+57), title, font=label, fill=INK, anchor="lm")
    d.line((88, 1508, 992, 1508), fill=INK, width=2)
    d.text((88, 1546), "Work directly in your browser.", font=italic, fill=INK)
    d.text((88, 1750), "PROCEDURAL STUDY  /  INTERNAL", font=small, fill=MUTED)
    zoom = 1 + .028*smooth(local/4)
    cw, ch = W/zoom, H/zoom
    ox, oy = (W-cw)*.55, (H-ch)*.45
    return im.transform((W,H), Image.Transform.EXTENT, (ox,oy,ox+cw,oy+ch), Image.Resampling.BICUBIC)


def frame(t):
    if 4.7 <= t < 5.15:
        x = round(W*smooth((t-4.7)/.45))
        first = scene(t)
        second = scene(t, True)
        first.paste(second.crop((0,0,x,H)), (0,0))
        ImageDraw.Draw(first).rectangle((max(0,x-12),0,min(x+12,W-1),H), fill=YELLOW)
        return first
    return scene(t, t >= 5.15)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("sheet", "render"))
    opts = parser.parse_args()
    if opts.mode == "sheet":
        sheet = Image.new("RGB", (864, 832), INK)
        draw = ImageDraw.Draw(sheet)
        for i, t in enumerate((.8, 2.2, 4.3, 4.94, 6.3, 9.3)):
            x, y = i % 3 * 288 + 36, i // 3 * 416 + 8
            sheet.paste(frame(t).resize((216,384), Image.Resampling.LANCZOS), (x,y))
            draw.text((x,y+386), f"{t:05.2f}s", font=font("consola.ttf", 19), fill=PAPER)
        sheet.save(ROOT/"contact-sheet.png")
        return
    cmd = ["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}",
           "-r",str(FPS),"-i","-","-i",str(ROOT/"prototype"/"mix.wav"),"-map","0:v:0","-map","1:a:0",
           "-c:v","libx264","-preset","fast","-crf","19","-pix_fmt","yuv420p","-c:a","aac",
           "-b:a","160k","-t",str(DURATION),"-movflags","+faststart",str(ROOT/"preview.mp4")]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
        for i in range(FPS*DURATION):
            process.stdin.write(frame(i/FPS).tobytes())
        process.stdin.close()
        if process.wait():
            raise RuntimeError("FFmpeg encode failed")


if __name__ == "__main__":
    main()
