"""Manifest-only portrait compositor, using original NEXUS pilot primitives."""
import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
import wave
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv/Scripts/python.exe"
MODELS = ROOT / "data/phase4-models"
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Time = Annotated[float, Field(ge=0, le=60, allow_inf_nan=False)]
Point = tuple[int, int]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Asset(Record):
    kind: Literal["image", "footage"]
    path: str
    rights: str


class Element(Record):
    type: Literal["text", "highlight", "arrow", "sprite", "footage"]
    position: Point
    size: tuple[Annotated[int, Field(gt=0, le=2048)], Annotated[int, Field(gt=0, le=2048)]]
    animation: Literal["static", "rise", "reveal", "float", "travel"] = "static"
    destination: Point | None = None
    travel_seconds: Annotated[float, Field(gt=0, le=60)] = 1
    delay: Time = 0
    asset: str | None = None
    text: str = Field(default="", max_length=120)
    color: Literal["ink", "muted", "accent", "paper"] = "ink"
    face: Literal["serif", "sans", "mono"] = "sans"
    halftone: bool = False

    @model_validator(mode="after")
    def travel_destination(self):
        if (self.animation == "travel") != (self.destination is not None):
            raise ValueError("Travel requires exactly one destination")
        return self


class Scene(Record):
    start: Time
    duration: Annotated[float, Field(gt=0, le=60)]
    elements: list[Element] = Field(min_length=1, max_length=24)
    camera: Annotated[float, Field(ge=0, le=.10)] = 0
    transition: Literal["cut", "wipe"] = "cut"


class Narration(Record):
    start: Time
    text: str = Field(min_length=1, max_length=260)


class Cue(Record):
    at: Time
    effect: Literal["tick", "swipe", "stamp"]


class Manifest(Record):
    project_id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,64}$")]
    duration: Annotated[int, Field(gt=0, le=60)]
    fps: Literal[24, 30]
    resolution: tuple[Literal[1080], Literal[1920]]
    palette: dict[Literal["paper", "ink", "muted", "accent"], Color]
    scenes: list[Scene] = Field(min_length=1, max_length=12)
    assets: dict[str, Asset] = Field(max_length=12)
    narration: list[Narration] = Field(max_length=15)
    audio: list[Cue] = Field(max_length=40)
    evidence_ids: list[str] = Field(min_length=1)
    footer: str = Field(default="FIELD NOTES  /  IMAGE WORKFLOW", max_length=60)

    @model_validator(mode="after")
    def consistency(self):
        if set(self.palette) != {"paper", "ink", "muted", "accent"}:
            raise ValueError("All palette colors are required")
        end = 0
        for scene in self.scenes:
            if not math.isclose(scene.start, end, abs_tol=1e-6):
                raise ValueError("Scenes must be contiguous")
            end += scene.duration
            for element in scene.elements:
                expected = {"sprite": "image", "footage": "footage"}.get(element.type)
                if expected and (element.asset not in self.assets or self.assets[element.asset].kind != expected):
                    raise ValueError("Element requires a matching local asset")
                if not expected and element.asset is not None:
                    raise ValueError("Unexpected asset")
        if not math.isclose(end, self.duration, abs_tol=1e-6):
            raise ValueError("Scene durations differ from project duration")
        starts = [line.start for line in self.narration]
        if starts != sorted(set(starts)) or any(t >= end for t in starts + [c.at for c in self.audio]):
            raise ValueError("Invalid narration or sound timing")
        return self


def local_asset(directory, asset):
    relative = Path(asset.path)
    if relative.is_absolute() or relative.drive or ".." in relative.parts or ":" in asset.path:
        raise ValueError("Assets must use relative paths inside the manifest directory")
    path = (directory / relative).resolve(strict=True)
    allowed = {"image": {".png", ".jpg", ".jpeg", ".webp"}, "footage": {".mp4", ".mov"}}
    if not path.is_relative_to(directory) or not path.is_file() or path.suffix.lower() not in allowed[asset.kind]:
        raise ValueError("Asset escaped the project or has an unsupported format")
    if path.stat().st_size > 100 * 1024 * 1024:
        raise ValueError("Asset too large")
    return path


def smooth(x):
    x = min(max(x, 0), 1)
    return x * x * (3 - 2 * x)


@lru_cache(maxsize=32)
def font(face, size):
    name = {"serif": "georgiab.ttf", "sans": "arialbd.ttf", "mono": "consola.ttf"}[face]
    return ImageFont.truetype(str(Path("C:/Windows/Fonts") / name), size)


class Compositor:
    def __init__(self, project, directory, temporary):
        self.m = project
        self.w, self.h = project.resolution
        self.p = project.palette
        paper = np.array(tuple(bytes.fromhex(self.p["paper"][1:])))
        noise = np.random.default_rng(21).normal(0, 2.7, (self.h, self.w, 1))
        self.paper = Image.fromarray(np.clip(paper + noise, 0, 255).astype("uint8"))
        self.sprite = {}
        self.footage = {}
        for scene in project.scenes:
            for element in scene.elements:
                if not element.asset:
                    continue
                asset = project.assets[element.asset]
                path = local_asset(directory, asset)
                key = element.asset, element.size, element.halftone
                if asset.kind == "image" and key not in self.sprite:
                    with Image.open(path) as image:
                        if image.width * image.height > 16_000_000:
                            raise ValueError("Sprite exceeds pixel budget")
                        self.sprite[key] = self.cutout(image, element.size, element.halftone)
                elif asset.kind == "footage" and key not in self.footage:
                    target = temporary / f"footage-{len(self.footage)}"
                    target.mkdir()
                    w, h = element.size
                    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file",
                                    "-enable_drefs", "0", "-f", "mov", "-i", str(path), "-map", "0:v:0", "-an",
                                    "-vf", f"fps={project.fps},scale={w}:{h}:force_original_aspect_ratio=decrease",
                                    "-t", str(project.duration), str(target / "%05d.png")], check=True, timeout=120)
                    frames = sorted(target.glob("*.png"))
                    if not frames:
                        raise ValueError("Footage contains no decoded frames")
                    self.footage[key] = frames

    def cutout(self, image, size, halftone):
        out = image.convert("RGBA")
        out.thumbnail(size, Image.Resampling.LANCZOS)
        alpha = out.getchannel("A")
        if halftone:
            gray = out.convert("L")
            out = Image.merge("RGBA", (gray, gray, gray, alpha))
            dots = Image.new("L", out.size)
            d = ImageDraw.Draw(dots)
            for y in range(4, out.height, 8):
                for x in range(4, out.width, 8):
                    radius = (255 - gray.getpixel((x, y))) / 110
                    d.ellipse((x-radius,y-radius,x+radius,y+radius),fill=108)
            out.paste(self.p["ink"], mask=Image.fromarray(
                (np.asarray(dots, dtype=np.uint16)*np.asarray(alpha, dtype=np.uint16)//255).astype("uint8")))
            out.putalpha(alpha)
        return out

    def scene(self, scene, seconds):
        frame = self.paper.copy()
        local = max(0, seconds - scene.start)
        d = ImageDraw.Draw(frame)
        d.rectangle((55,55,1025,1865), outline="#b8b29a", width=2)
        d.text((88,124),"B E Y O N D   D E F A U L T", fill=self.p["ink"], font=font("mono",26))
        d.line((88,184,992,184), fill=self.p["ink"], width=2)
        d.text((88,1745),self.m.footer, fill=self.p["muted"],font=font("mono",24))
        for el in scene.elements:
            if local < el.delay:
                continue
            t = local-el.delay
            ease = smooth(t/.45)
            x,y = el.position
            w,h = el.size
            if el.animation == "rise":
                y += round(42*(1-ease))
            if el.animation == "float":
                y += round(12*math.sin(t*1.8))
            if el.destination:
                progress = smooth(t / el.travel_seconds)
                x += round((el.destination[0] - x) * progress)
                y += round((el.destination[1] - y) * progress)
            color = self.p[el.color]
            if el.type == "text":
                size = h
                while size > 12 and font(el.face,size).getlength(el.text) > w:
                    size -= 1
                d.text((x,y),el.text,font=font(el.face,size),fill=color,anchor="lt")
            elif el.type == "highlight":
                width = round(w*ease) if el.animation == "reveal" else w
                d.polygon([(x,y+5),(x+width,y),(x+width,y+h),(x,y+h+5)],fill=color)
            elif el.type == "arrow":
                length = round(w*ease) if el.animation == "reveal" else w
                if length > 18:
                    d.line((x,y,x+length,y), fill=color,width=h)
                    d.polygon([(x+length,y),(x+length-23,y-15),(x+length-23,y+15)],fill=color)
            else:
                key = el.asset,el.size,el.halftone
                if el.type == "sprite":
                    picture = self.sprite[key]
                else:
                    frames = self.footage[key]
                    with Image.open(frames[min(int(t*self.m.fps),len(frames)-1)]) as shot:
                        picture = shot.convert("RGBA")
                frame.paste(picture,(x,y),picture)
        zoom = 1 + scene.camera*smooth(local/scene.duration)
        if zoom != 1:
            dx,dy=(self.w-self.w/zoom)/2,(self.h-self.h/zoom)/2
            frame=frame.transform(frame.size,Image.Transform.EXTENT,
                                  (dx,dy,self.w-dx,self.h-dy),Image.Resampling.BILINEAR)
        return frame

    def frame(self, time, captions):
        index = max(i for i,s in enumerate(self.m.scenes) if s.start <= time)
        scene = self.m.scenes[index]
        frame = self.scene(scene,time)
        if index and scene.transition == "wipe" and time - scene.start < .45:
            previous = self.scene(self.m.scenes[index-1],scene.start)
            offset = round(self.w * smooth((time-scene.start)/.45))
            previous.paste(frame.crop((0,0,offset,self.h)),(0,0))
            ImageDraw.Draw(previous).rectangle((max(0,offset-9),0,min(self.w-1,offset+9),self.h), fill=self.p["accent"])
            frame = previous
        caption = next((c["text"] for c in captions if c["start"] <= time < c["end"]), None)
        if caption:
            d = ImageDraw.Draw(frame)
            f = font("sans", 42)
            while f.getlength(caption) > 850 and f.size > 26:
                f = font("sans",f.size-1)
            d.rounded_rectangle((77,1530,1003,1638),radius=12,fill=self.p["ink"])
            d.text((540,1584),caption,fill=self.p["paper"],font=f,anchor="mm")
        return frame


def prepare_audio(project, directory, temp):
    rate=48000
    mix=np.zeros(rate*project.duration)
    sources=[]
    lengths=[]
    for index,line in enumerate(project.narration):
        path=temp/f"line-{index}.wav"
        voice=MODELS/"piper/en_US-kathleen-medium/en_US-kathleen-medium.onnx"
        subprocess.run([str(PYTHON),"-m","piper","-m",str(voice),"-f",str(path)],
                       input=line.text+"\n",text=True,check=True,timeout=40)
        samples=np.frombuffer(subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-ar",str(rate),
                              "-ac","1","-f","f32le","-"],timeout=15),dtype="<f4")
        start=round(line.start*rate)
        deadline=project.narration[index+1].start if index+1<len(project.narration) else project.duration
        if start+len(samples)>round(deadline*rate):
            raise ValueError(f"Narration cue {index+1} overruns its slot")
        mix[start:start+len(samples)]+=.62*samples
        sources.append(str(path))
        lengths.append(len(samples)/rate)
    captions=[]
    if sources:
        conf=temp/"asr.json"
        conf.write_text(json.dumps({"model":str(MODELS/"whisper-tiny"),"files":sources,"language":"en"}))
        alignment=json.loads(subprocess.check_output([str(PYTHON),"-B","-m",
                             "nexus.operations.media_factory.local_asr",str(conf)],cwd=ROOT,timeout=120))
        for line,words,length in zip(project.narration,alignment,lengths,strict=True):
            # Use authored words; Whisper supplies timing only.
            authored=line.text.split()
            def normalized(token):
                return re.sub(r"[^a-z0-9]", "", token.lower())
            timing = "whisper"
            if [normalized(w) for w in authored] != [normalized(w["text"]) for w in words]:
                timing = "proportional_from_piper"
                words = [{"start": i*length/len(authored), "end": (i+1)*length/len(authored)}
                         for i in range(len(authored))]
            for i in range(0,len(words),5):
                chunk=words[i:i+5]
                captions.append(dict(start=line.start+chunk[0]["start"],end=line.start+chunk[-1]["end"]+.06,
                                     text=" ".join(authored[i:i+5]), timing=timing))
    random=np.random.default_rng(18)
    for cue in project.audio:
        length={"tick":.13,"stamp":.23,"swipe":.43}[cue.effect]
        start=round(cue.at*rate)
        t=np.arange(min(round(length*rate),len(mix)-start))/rate
        envelope=np.sin(np.pi*t/length)**2
        mix[start:start+len(t)]+=envelope*(.085*np.sin(2*np.pi*(190*t+650*t*t))+.018*random.normal(size=len(t)))
    with wave.open(str(directory/"mix.wav"),"wb") as handle:
        handle.setparams((1,2,rate,0,"NONE","not compressed"))
        handle.writeframes((np.clip(mix,-.95,.95)*32767).astype("<i2").tobytes())
    (directory/"captions.json").write_text(json.dumps(captions,indent=2),encoding="utf-8")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("schema","audio","sheet","render"))
    parser.add_argument("manifest",type=Path,nargs="?")
    args=parser.parse_args()
    if args.mode=="schema":
        print(json.dumps(Manifest.model_json_schema(),indent=2))
        return
    project=Manifest.model_validate_json(args.manifest.read_bytes())
    directory=args.manifest.resolve().parent
    with tempfile.TemporaryDirectory(prefix="nexus-procedural-") as work:
        temp=Path(work)
        if args.mode=="audio":
            prepare_audio(project,directory,temp)
            return
        compositor=Compositor(project,directory,temp)
        captions=json.loads((directory/"captions.json").read_text(encoding="utf-8"))
        if args.mode=="sheet":
            times=[]
            for scene in project.scenes:
                times.extend([scene.start+.22,scene.start+scene.duration*.55])
            sheet=Image.new("RGB",(1080,410*math.ceil(len(times)/5)), "#242724")
            d=ImageDraw.Draw(sheet)
            for i,t in enumerate(times):
                x,y=i%5*216+7,i//5*410+5
                sheet.paste(compositor.frame(t,captions).resize((202,359),Image.Resampling.LANCZOS),(x,y))
                d.text((x,y+365),f"{t:05.2f}s",font=font("mono",20),fill="#eeeecc")
            sheet.save(directory/"contact-sheet.png")
            return
        cmd=["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",
             f"{compositor.w}x{compositor.h}","-r",str(project.fps),"-i","-","-i",str(directory/"mix.wav"),
             "-c:v","libx264","-preset","fast","-crf","20","-pix_fmt","yuv420p",
             "-c:a","aac","-b:a","160k","-movflags","+faststart",str(directory/"pilot.mp4")]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as process:
            for i in range(project.fps*project.duration):
                process.stdin.write(compositor.frame(i/project.fps,captions).tobytes())
            process.stdin.close()
            if process.wait():
                raise RuntimeError("FFmpeg encode failed")


if __name__=="__main__":
    main()
