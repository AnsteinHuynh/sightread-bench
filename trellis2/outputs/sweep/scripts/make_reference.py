"""Make a simple mahjong tile reference image (ivory rounded rect + red 中).

RGBA with a proper alpha channel so the TRELLIS preprocessor skips rembg
entirely (deterministic preprocessing, no BiRefNet variance).
"""
from PIL import Image, ImageDraw, ImageFont

W = H = 768
img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# Ivory tile: rounded rectangle, slight vertical gradient for depth
tile_bbox = (84, 64, W - 84, H - 64)
top, bottom = (246, 240, 226), (225, 216, 196)
for y in range(tile_bbox[1], tile_bbox[3]):
    t = (y - tile_bbox[1]) / (tile_bbox[3] - tile_bbox[1])
    c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,)
    d.line([(tile_bbox[0], y), (tile_bbox[2], y)], fill=c)
# rounded corners: punch out with mask
mask = Image.new("L", (W, H), 0)
ImageDraw.Draw(mask).rounded_rectangle(tile_bbox, radius=56, fill=255)
img.putalpha(mask)

# Engraved design: red 中 (dragon) character, centered
font = None
for fp in (r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc",
           r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simsun.ttc"):
    try:
        font = ImageFont.truetype(fp, 380)
        break
    except OSError:
        continue
assert font is not None, "no CJK font found"
d = ImageDraw.Draw(img)
bbox = d.textbbox((0, 0), "中", font=font)
tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
pos = ((W - tw) / 2 - bbox[0], (H - th) / 2 - bbox[1])
# soft dark engrave shadow offset then red glyph
d.text((pos[0] + 4, pos[1] + 5), "中", font=font, fill=(120, 30, 30, 90))
d.text(pos, "中", font=font, fill=(178, 34, 34, 255))

out = r"<repo>\trellis2\outputs\sweep\reference_tile.png"
img.save(out)
print("wrote", out, img.size)
