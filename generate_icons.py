"""Build small code-drawn toolbar icons. Pillow is only needed at build time."""
from pathlib import Path
from PIL import Image, ImageDraw

folder = Path(__file__).resolve().parent / "assets" / "icons"
folder.mkdir(parents=True, exist_ok=True)
for name in ("flag", "undo", "flip", "download"):
    for disabled in (False, True):
        im = Image.new("RGBA", (256, 256))
        draw = ImageDraw.Draw(im)
        color = "#657582" if disabled else "#ecf0ef"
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
        else:
            draw.line([(128, 37), (128, 155)], fill=color, width=17)
            draw.polygon([(128, 177), (82, 125), (174, 125)], fill=color)
            draw.line([(53, 161), (53, 212), (203, 212), (203, 161)], fill=color, width=16, joint="curve")
        suffix = "-disabled" if disabled else ""
        im.resize((128, 128), Image.Resampling.LANCZOS).save(folder / f"{name}{suffix}.png")
print("Toolbar icons generated")
