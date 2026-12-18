"""Build small code-drawn toolbar icons. Pillow is only needed at build time."""
from pathlib import Path
from PIL import Image, ImageDraw

folder = Path(__file__).resolve().parent / "assets" / "icons"
folder.mkdir(parents=True, exist_ok=True)
for name in ("flag", "undo", "flip", "download", "upload", "trash", "last", "hint"):
    for disabled in (False, True):
        im = Image.new("RGBA", (256, 256))
        draw = ImageDraw.Draw(im)
        color = "#81947d" if disabled else "#f4d69a"
        if name == "flag":
            draw.line([(65, 218), (65, 42)], fill=color, width=15)
            draw.polygon([(73, 48), (122, 48), (145, 65), (202, 65), (202, 145), (145, 145), (122, 128), (73, 128)], fill=color)
        elif name == "undo":
            draw.arc((48, 63, 215, 220), start=196, end=342, fill=color, width=17)
            draw.polygon([(35, 129), (45, 55), (105, 111)], fill=color)
        elif name == "flip":
            draw.line([(45, 78), (204, 78)], fill=color, width=16)
            draw.polygon([(213, 78), (170, 40), (170, 116)], fill=color)
            draw.line([(51, 178), (211, 178)], fill=color, width=16)
            draw.polygon([(40, 178), (83, 140), (83, 216)], fill=color)
        elif name == "download":
            draw.line([(128, 37), (128, 155)], fill=color, width=17)
            draw.polygon([(128, 177), (82, 125), (174, 125)], fill=color)
            draw.line([(53, 161), (53, 212), (203, 212), (203, 161)], fill=color, width=16, joint="curve")
        elif name == "upload":
            draw.line([(128, 69), (128, 172)], fill=color, width=17)
            draw.polygon([(128, 38), (82, 91), (174, 91)], fill=color)
            draw.line([(53, 161), (53, 212), (203, 212), (203, 161)], fill=color, width=16, joint="curve")
        elif name == "trash":
            draw.line([(55, 76), (201, 76)], fill=color, width=16)
            draw.line([(106, 71), (106, 48), (150, 48), (150, 71)], fill=color, width=13, joint="curve")
            draw.line([(71, 97), (84, 212), (172, 212), (185, 97)], fill=color, width=15, joint="curve")
            for x in (110, 146):
                draw.line([(x, 110), (x, 185)], fill=color, width=11)
        elif name == "last":
            draw.line([(42, 128), (165, 128)], fill=color, width=17)
            draw.polygon([(180, 128), (130, 83), (130, 173)], fill=color)
            draw.line([(204, 62), (204, 194)], fill=color, width=16)
        else:
            draw.arc((72, 43, 184, 159), start=145, end=395, fill=color, width=15)
            draw.line([(84, 131), (103, 159), (103, 177), (153, 177), (153, 159), (172, 131)],
                      fill=color, width=15, joint="curve")
            draw.line([(108, 202), (148, 202)], fill=color, width=14)
            draw.line([(38, 99), (59, 99)], fill=color, width=10)
            draw.line([(197, 99), (218, 99)], fill=color, width=10)
        suffix = "-disabled" if disabled else ""
        im.resize((128, 128), Image.Resampling.LANCZOS).save(folder / f"{name}{suffix}.png")
print("Toolbar icons generated")
