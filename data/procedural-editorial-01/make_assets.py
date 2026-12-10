"""Original geometric sprites for the editorial pilot."""
from pathlib import Path
from PIL import Image, ImageDraw

out=Path(__file__).resolve().parent/"assets"
out.mkdir(exist_ok=True)
ink="#252b22"
paper="#f5f0dd"
lime="#d7e63d"


def canvas(w,h):
    im=Image.new("RGBA",(w,h))
    return im, ImageDraw.Draw(im)


def landscape(d, bounds, quantized=False):
    x,y,w,h=bounds
    d.rounded_rectangle((x,y,x+w,y+h),radius=18,fill="#b6b9a3",outline=ink,width=7)
    if quantized:
        side=23
        for a in range(2,w//side-1):
            for b in range(2,h//side-1):
                color = "#51564a" if b>abs(a-w//side*.50)*.75+h//side*.28 else "#abb19a"
                if ((a-w//side*.72)**2+(b-h//side*.28)**2)<6:
                    color=lime
                d.rectangle((x+a*side,y+b*side,x+(a+1)*side,y+(b+1)*side),fill=color)
        return
    d.ellipse((x+w*.66,y+h*.14,x+w*.81,y+h*.29),fill=lime)
    d.polygon([(x+w*.05,y+h*.83),(x+w*.33,y+h*.34),(x+w*.52,y+h*.67),
               (x+w*.65,y+h*.49),(x+w*.95,y+h*.83)],fill="#51564a")
    for i in range(7):
        d.line((x+w*.06,y+h*.85+i*3,x+w*.92,y+h*.85+i*3),fill="#777b68",width=1)


im,d=canvas(570,720)
d.polygon([(41,52),(374,52),(532,195),(532,683),(41,683)],fill="#aaa58d")
d.polygon([(23,32),(355,32),(506,178),(506,662),(23,662)],fill=paper,outline=ink,width=10)
d.polygon([(355,32),(355,178),(506,178)],fill=lime,outline=ink,width=8)
landscape(d,(68,247,392,250))
for y,width in [(558,293),(585,222),(613,260)]:
    d.rectangle((70,y,70+width,y+9),fill=ink)
im.save(out/"file.png")
im,d=canvas(410,408)
for a in range(3):
    for b in range(3):
        x,y=13+130*a,18+127*b
        d.rounded_rectangle((x,y,x+106,y+106),radius=10,fill=lime,outline=ink,width=5)
        d.ellipse((x+32,y+32,x+73,y+73),fill=ink)
im.save(out/"tiles.png")
im,d=canvas(298,255)
d.rounded_rectangle((8,15,284,236),radius=12,fill=paper,outline=ink,width=6)
d.rounded_rectangle((33,51,170,192),radius=9,fill=lime,outline=ink,width=5)
d.ellipse((76,97,129,150),fill=ink)
for y in (82,115,148):
    d.rectangle((196,y,253,y+8),fill=ink)
im.save(out/"token.png")
for name, coarse in (("fine",False),("coarse",True),("scene",False)):
    im,d=canvas(418,450)
    d.rounded_rectangle((12,12,406,435),radius=16,fill=paper,outline=ink,width=6)
    landscape(d,(33,35,352,338),coarse)
    d.line((36,403,270,403),fill=ink,width=7)
    im.save(out/(name+".png"))
