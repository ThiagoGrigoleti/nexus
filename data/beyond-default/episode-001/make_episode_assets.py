"""Episode 001 original artwork and score. No external assets."""
import sys
import wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

P=Path(__file__).resolve().parent
O=P/"assets"
O.mkdir(exist_ok=True)
C="#c8ff00"; INK="#1b2324"; GRAY="#aeb4a8"; PAPER="#eee9d9"; SHADOW="#777e72"
FONT=Path("C:/Windows/Fonts")


def font(size, name="arialbd.ttf"):
    return ImageFont.truetype(str(FONT/name),size)


def plate(name,w,h,paint):
    im=Image.new("RGBA",(w,h))
    paint(ImageDraw.Draw(im),w,h)
    im.save(O/(name+".png"))


def box(d,r,fill=PAPER,radius=14,shadow=True):
    x,y,X,Y=r
    if shadow:
        d.rounded_rectangle((x+12,y+14,X+12,Y+14),radius,fill=SHADOW)
    d.rounded_rectangle(r,radius,fill=fill,outline=INK,width=5)


def browser(d,w,h):
    box(d,(28,33,w-38,h-35))
    d.rounded_rectangle((31,36,w-41,147),radius=11,fill=INK)
    for x in (70,103,136):
        d.ellipse((x,75,x+17,92),fill=C if x==70 else GRAY)
    d.rounded_rectangle((194,61,794,112),radius=14,fill="#4b5450")
    d.text((222,71),"example.com / article",font=font(30,"consola.ttf"),fill=PAPER)
    d.polygon([(62,188),(805,170),(808,399),(67,420)],fill=GRAY)
    d.line([(91,366),(240,239),(363,335),(498,206),(772,366)],fill=INK,width=13)
    d.rounded_rectangle((522,435,776,521),radius=14,fill=PAPER,outline=INK,width=5)
    d.text((650,477),"OPEN LINK",font=font(33),fill=INK,anchor="mm")
    for y,x2 in ((464,427),(497,356),(533,443)):
        d.line((84,y,x2,y),fill=INK,width=7)


def cursor(d,w,h):
    points=[(12,7),(31,133),(54,103),(77,145),(106,127),(82,88),(123,78)]
    d.polygon([(x+5,y+7) for x,y in points],fill=SHADOW)
    d.polygon(points,fill=C,outline=INK,width=5)


def directory(d,w,h):
    box(d,(15,28,w-24,h-26))
    for y,color in ((63,"#bfc2af"),(229,"#9fa69b"),(395,"#d5d6c5")):
        d.polygon([(37,y+14),(134,y+14),(158,y+35),(390,y+35),(386,y+130),(38,y+130)],
                  fill=color,outline=INK,width=4)
        d.ellipse((59,y+61,92,y+94),fill=INK)
        d.line((117,y+75,335,y+75),fill=INK,width=8)
    d.text((194,504),"DNS",font=font(53,"consolab.ttf"),anchor="mm",fill=INK)


def address(d,w,h):
    box(d,(7,19,w-17,h-27),C)
    d.text((w//2,80),"IP",font=font(71),anchor="mm",fill=INK)
    d.text((w//2,158),"ADDRESS",font=font(37,"consolab.ttf"),anchor="mm",fill=INK)


def packet(d,w,h):
    d.polygon([(1,8),(w-12,1),(w-2,h-8),(14,h-1)],fill=C,outline=INK,width=2)


def chip(d,w,h):
    for y in range(51,h-35,44):
        d.rectangle((5,y,w-6,y+13),fill=INK)
    box(d,(28,23,w-28,h-24),GRAY)
    d.rounded_rectangle((52,79,w-54,h-72),radius=16,fill=INK)
    d.rectangle((83,127,w-86,h-128),outline=PAPER,width=4)
    d.text((w//2,h//2),"WEB",font=font(27),fill=PAPER,anchor="mm")


def server(d,w,h):
    d.polygon([(31,35),(w-45,22),(w-16,43),(w-21,h-45),(w-53,h-23),(26,h-20)],fill=SHADOW)
    box(d,(19,21,w-31,h-32),GRAY,shadow=False)
    for y in range(56,h-80,112):
        d.rounded_rectangle((37,y,w-49,y+79),radius=8,fill=INK)
        d.ellipse((48,y+29,66,y+47),fill=C)
        for i in range(3):
            d.line((86,y+22+i*12,w-67,y+22+i*12),fill=GRAY,width=4)


def lock(d,w,h):
    d.arc((39,14,w-39,142),180,360,fill=INK,width=16)
    box(d,(16,82,w-24,h-21),C)
    d.ellipse((65,123,95,153),fill=INK)
    d.rectangle((75,145,85,171),fill=INK)


def network(d,w,h):
    # An illustrative topology, not a traced route.
    nodes=[(107,364),(366,123),(609,322),(810,145),(355,524),(760,544),(708,67)]
    for u,v in [(0,1),(1,2),(2,3),(0,4),(4,2),(2,5),(1,6),(6,3),(4,5)]:
        color=INK if (u,v) in {(0,1),(1,2),(2,3)} else GRAY
        d.line((nodes[u],nodes[v]),fill=color,width=8 if color==INK else 4)
    for i,(x,y) in enumerate(nodes):
        r=32 if i<4 else 19
        d.ellipse((x-r+7,y-r+8,x+r+7,y+r+8),fill=SHADOW)
        d.ellipse((x-r,y-r,x+r,y+r),fill=PAPER if i<4 else GRAY,outline=INK,width=5)
        if i<4:
            d.line((x-13,y,x+14,y),fill=INK,width=4)
    d.text((w//2,612),"ILLUSTRATIVE ROUTE",font=font(30,"consola.ttf"),anchor="mm",fill=INK)


def document(d,w,h):
    box(d,(13,32,w-24,h-25))
    d.rectangle((38,83,w-51,156),fill=C)
    d.text((w//2,119),"HTML",font=font(43),fill=INK,anchor="mm")
    for i,r in enumerate((141,99,134,112,154,81)):
        y=201+i*31
        d.line((41,y,41+r,y),fill=INK,width=6)


def pagebase(d,w,h):
    box(d,(19,37,w-30,h-45))
    d.rounded_rectangle((23,40,w-36,131),radius=10,fill=INK)
    for x in (53,82,111):
        d.ellipse((x,75,x+14,89),fill=PAPER)
    d.rectangle((60,158,492,367),outline=GRAY,width=8)
    d.rectangle((60,388,492,563),outline=GRAY,width=8)


def pagehero(d,w,h):
    d.rounded_rectangle((5,5,w-8,h-9),radius=10,fill="#bcc4a7",outline=INK,width=5)
    d.ellipse((292,33,347,88),fill=C)
    d.polygon([(25,175),(125,66),(189,138),(238,99),(374,185)],fill=INK)
    d.line((24,196,369,196),fill=INK,width=5)


def pagelines(d,w,h):
    for i,n in enumerate((351,294,339,214)):
        y=15+i*28
        d.rounded_rectangle((6,y,n,y+10),radius=5,fill=INK)


def score():
    path=P/"mix.wav"
    with wave.open(str(path),"rb") as src:
        params=src.getparams()
        base=np.frombuffer(src.readframes(src.getnframes()),dtype="<i2").astype(float)/32768
    rate=params.framerate
    t=np.arange(len(base))/rate
    fade=np.minimum(1,np.minimum(t/.6,(len(base)/rate-t)/1.3))
    bed=np.zeros_like(t)
    for i,(start,end) in enumerate(((0,5.4),(5.4,11.8),(11.8,17.8),(17.8,23.9),(23.9,29.6),(29.6,37))):
        u=np.clip((t-start)/(end-start),0,1)
        env=np.sin(np.pi*u)**1.7
        frequencies=((98,147),(110,165),(92.5,138.6),(98,196),(87.3,130.8),(98,146.8))[i]
        for f in frequencies:
            bed+=env*np.sin(2*np.pi*f*t)*.014
        for beat in np.arange(start+.44,end,.68):
            offset=np.maximum(t-beat,0)
            bed+=(t>=beat)*np.exp(-offset*14)*np.sin(2*np.pi*(196+i*24)*offset)*.008
    with wave.open(str(path),"wb") as out:
        out.setparams(params)
        out.writeframes((np.clip(base+fade*bed,-.96,.96)*32767).astype("<i2").tobytes())


if __name__=="__main__":
    if sys.argv[1:]==["score"]:
        score()
    else:
        for fn,w,h in [(browser,880,633),(cursor,135,160),(directory,432,570),(address,310,247),(packet,53,32),
                       (chip,245,394),(server,315,498),(lock,162,234),(network,910,686),(document,267,460),
                       (pagebase,557,671),(pagehero,405,236),(pagelines,388,184)]:
            plate(fn.__name__,w,h,fn)
