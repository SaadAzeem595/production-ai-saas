"""Generate small, intentionally schematic images without third-party assets."""

from PIL import Image, ImageDraw

SCENES = {
    "apple": ("apple",),
    "apple-rice": ("apple", "rice"),
    "chana-chaat": ("chickpeas",),
    "empty": (),
    "rice-milk": ("rice", "milk"),
    "rice-peanut": ("rice", "peanuts"),
    "ambiguous": ("undefined",),
}


def render_scene(name):
    image = Image.new("RGB", (128, 96), "#baa99a")
    draw = ImageDraw.Draw(image)
    draw.ellipse((10, 8, 118, 88), fill="#fffdf4", outline="#807b7b", width=3)
    for index, item in enumerate(SCENES[name]):
        x = 28 + 39 * index
        if item == "apple":
            draw.ellipse((x, 35, x + 35, 69), fill="#b52828")
            draw.line((x + 17, 38, x + 23, 27), fill="#35552b", width=3)
        elif item == "milk":
            draw.rectangle((x + 7, 31, x + 27, 69), fill="#f4f1ee", outline="#47738d", width=2)
        elif item in {"rice", "chickpeas", "peanuts"}:
            color = {"rice": "#e2d6b4", "chickpeas": "#aa763d", "peanuts": "#8f502c"}[item]
            for offset in (0, 9, 18):
                draw.ellipse((x + offset, 38, x + offset + 9, 50), fill=color)
                draw.ellipse((x + offset + 3, 52, x + offset + 12, 65), fill=color)
        else:
            draw.polygon((26, 49, 60, 30, 93, 49, 75, 68, 42, 68), fill="#7b726c")
    return image
