"""Profile-driven overlays in ASS design coordinates, independent of export resolution."""
from .engines import _ass_text, _ass_time


def _bgr(rgb):
    return rgb[4:6] + rgb[2:4] + rgb[0:2]


def _karaoke(cue):
    words = _ass_text(cue.text).split()
    if not words:
        return ""
    length = round((cue.end - cue.start) * 100)
    return " ".join(r"{\kf" + str(max(1, round(length * len(word) / sum(map(len, words))))) + "}" + word
                    for word in words)


def overlays(profile, scene, index, total, length, cues, offset, heading, creative=None):
    accent = _bgr(profile["palette"][1])
    ink = _bgr(profile["palette"][2])
    font = profile["font"]
    archive = profile["layout"] == "archive"
    stage = profile.get("section_labels", ("ABERTURA", "EXPLICAÇÃO", "ENCERRAMENTO"))[min(index, 2)]
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Title,{font},65,&H00{ink},&H00{ink},&H80121720,&H00000000,-1,0,0,0,100,100,0,0,1,1,0,5,85,85,0,1
Style: Label,Arial,22,&H00{accent},&H00{accent},&H00121720,&H00000000,-1,0,0,0,100,100,3,0,1,0,0,7,0,0,0,1
Style: Beat,Arial,22,&H00{ink},&H00{ink},&H00121720,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,4,0,0,0,1
Style: Caption,Arial,37,&H00{accent},&H00FFFFFF,&H00141820,&H00141820,-1,0,0,0,100,100,0,0,1,4,1,2,65,65,175,1
Style: Shape,Arial,20,&H00{accent},&H00{accent},&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    end = _ass_time(length)

    def line(layer, style, body, start="0:00:00.00", stop=end):
        return f"Dialogue: {layer},{start},{stop},{style},,0,0,0,,{body}"

    def shape(x, y, path, opacity, dx=0, dy=0):
        tags = rf"{{\an7\move({x},{y},{x+dx},{y+dy},0,{round(length*1000)})\alpha&H{opacity}&\p1}}"
        return line(0, "Shape", tags + path + r"{\p0}")

    ring = "m 105 0 b 170 0 210 40 210 105 b 210 170 170 210 105 210 b 40 210 0 170 0 105 b 0 40 40 0 105 0"
    notch = "m 0 0 l 84 0 84 5 0 5"
    if archive:
        paper = "m 0 0 l 375 0 420 49 420 422 0 422"
        drawings = [
            shape(153, 294, paper, "E8", 10, -20),
            shape(136, 274, paper, "ED", -11, 15),
            shape(173, 728, "m 0 0 l 380 0 380 2 0 2", "78", 22, 4),
        ]
    else:
        drawings = [
            shape(252, 185 + index * 65, ring, "CE", 75, 35),
            shape(448, 512 - index * 35, ring, "E1", -60, 52),
            shape(123, 453, "m 0 0 l 140 140 136 144 -4 4", "82", 85, -25),
        ]
    title_y = (540, 440 if scene.beats else 590, 454)[min(index, 2)]
    if creative:
        title_y = (400, 300 if creative.get("caption") else 440, 480)[min(index, 2)]
    title = _ass_text(heading)
    if creative and creative.get("caption"):
        drawings = []
    rows = [*drawings, shape(72, 176, notch, "18"),
            line(2, "Label", r"{\pos(71,126)}" + _ass_text(profile["name"])),
            line(2, "Label", (r"{\pos(72,921)\fs19\fsp1}" + _ass_text(creative["caption"]))
                 if creative and creative.get("caption") else
                 (r"{\pos(72,866)}" + f"{index + 1:02d} / {total:02d}  ·  {stage}")),
            line(2, "Title", rf"{{\an5\move(360,{title_y+23},360,{title_y},0,400)\fad(230,180)}}" + title)]
    if scene.beats and not (creative and creative.get("caption")):
        spacing = 64
        diagram = profile.get("diagram", "timeline")
        if diagram == "timeline":
            rows.append(shape(150, 607, f"m 0 0 l 2 0 2 {spacing * (len(scene.beats)-1)} 0 {spacing * (len(scene.beats)-1)}", "71"))
        for i, beat in enumerate(scene.beats):
            y = 607 + i * spacing
            if diagram == "system":
                rows.append(shape(126, y-22, "m 0 0 l 462 0 462 45 0 45", "E8", 7, 0))
                rows.append(shape(144, y-6, "m 0 0 l 10 0 10 10 0 10", "00"))
            elif diagram == "comparison":
                rows.append(shape(140, y-19, "m 0 0 l 4 0 4 38 0 38", "00"))
                rows.append(shape(147, y+17, "m 0 0 l 425 0 425 2 0 2", "A0"))
            else:
                node = "m 0 5 l 5 0 10 5 5 10"
                rows.append(shape(146, y - 5, node, "00"))
            start = _ass_time(i * 0.38)
            rows.append(line(2, "Beat", rf"{{\an4\move(167,{y+7},182,{y},0,290)\fad(170,100)}}" + _ass_text(beat), start))
    for cue in cues:
        start, stop = max(0, cue.start-offset), min(length, cue.end-offset)
        if stop > start + 0.02:
            rows.append(line(3, "Caption", _karaoke(cue), _ass_time(start), _ass_time(stop)))
    return header + "\n".join(rows) + "\n"

