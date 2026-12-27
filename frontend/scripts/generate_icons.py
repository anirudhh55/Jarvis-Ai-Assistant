"""Generate PNG installation icons matching the Jarvis favicon motif."""

from pathlib import Path
from PIL import Image, ImageDraw

PUBLIC_DIR = Path(__file__).resolve().parent.parent / "public"

for size in (192, 512):
    scale = size / 512
    image = Image.new("RGB", (size, size), "#050b12")
    draw = ImageDraw.Draw(image)
    inset = round(74 * scale)
    draw.ellipse((inset, inset, size - inset, size - inset), outline="#0d5365", width=max(2, round(10 * scale)))
    inset = round(105 * scale)
    draw.arc((inset, inset, size - inset, size - inset), 35, 315, fill="#18c7d8", width=max(3, round(14 * scale)))
    inset = round(140 * scale)
    draw.ellipse((inset, inset, size - inset, size - inset), fill="#08222d", outline="#178ca3", width=max(2, round(5 * scale)))
    points = [(204, 199), (316, 199), (316, 298), (307, 326), (285, 347), (256, 356), (226, 350), (206, 332), (195, 307)]
    draw.line([(round(x * scale), round(y * scale)) for x, y in points], fill="#e7fcff", width=max(8, round(26 * scale)), joint="curve")
    image.save(PUBLIC_DIR / f"icon-{size}.png", optimize=True)
