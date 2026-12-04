#!/usr/bin/env python3
"""Generate glyph atlases for DAYLIGHT DATA WALL (build-time only, uses PIL)."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
FONTS = {
    "bold": FONT_DIR / "DejaVuSans-Bold.ttf",
    "reg": FONT_DIR / "DejaVuSans.ttf",
    "mono": FONT_DIR / "DejaVuSansMono.ttf",
    "monob": FONT_DIR / "DejaVuSansMono-Bold.ttf",
}

# key -> (font family, pixel size)
SPECS = {
    "b44": ("bold", 44),
    "b24": ("bold", 24),
    "b20": ("bold", 20),
    "b15": ("bold", 15),
    "b13": ("bold", 13),
    "b12": ("bold", 12),
    "b11": ("bold", 11),
    "b10": ("bold", 10),
    "b9": ("bold", 9),
    "r13": ("reg", 13),
    "r12": ("reg", 12),
    "r11": ("reg", 11),
    "r10": ("reg", 10),
    "r9": ("reg", 9),
    "mb20": ("monob", 20),
    "mb11": ("monob", 11),
    "m10": ("mono", 10),
}

CHARSET = [chr(c) for c in range(32, 127)] + list("½–—·−×’°Ññé“”‘")

PAD = 2
ATLAS_W = 1024


def build(key, family, size):
    font = ImageFont.truetype(str(FONTS[family]), size)
    ascent, descent = font.getmetrics()
    glyphs = {}
    # measure first
    cells = []
    for ch in CHARSET:
        adv = font.getlength(ch)
        if ch == " ":
            glyphs[ch] = {"x": 0, "y": 0, "w": 0, "h": 0, "x0": 0, "y0": 0, "adv": adv}
            continue
        x0, y0, x1, y1 = font.getbbox(ch)
        w = max(1, x1 - x0)
        h = max(1, y1 - y0)
        cells.append((ch, x0, y0, w, h, adv))
    # pack rows
    x = PAD
    y = PAD
    row_h = 0
    placements = []
    for ch, x0, y0, w, h, adv in cells:
        cw = w + PAD * 2
        chh = h + PAD * 2
        if x + cw > ATLAS_W:
            x = PAD
            y += row_h + PAD
            row_h = 0
        placements.append((ch, x, y, x0, y0, w, h, adv))
        x += cw + PAD
        row_h = max(row_h, chh)
    atlas_h = y + row_h + PAD
    img = Image.new("L", (ATLAS_W, atlas_h), 0)
    draw = ImageDraw.Draw(img)
    for ch, px, py, x0, y0, w, h, adv in placements:
        draw.text((px + PAD - x0, py + PAD - y0), ch, font=font, fill=255)
        glyphs[ch] = {
            "x": px + PAD, "y": py + PAD, "w": w, "h": h,
            "x0": x0, "y0": y0, "adv": adv,
        }
    img.save(ASSETS / f"{key}.png", optimize=True)
    meta = {"size": size, "ascent": ascent, "descent": descent, "glyphs": glyphs}
    (ASSETS / f"{key}.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(key, img.size)


def main():
    for key in sorted(SPECS):
        fam, size = SPECS[key]
        build(key, fam, size)


if __name__ == "__main__":
    main()
