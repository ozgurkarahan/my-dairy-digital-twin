"""The chef avatar wears dark trousers and black shoes; a dairy's high-care staff wear whites and white boots.
Lifts the dark cloth and shoe areas of f110_body_color.jpg to light grey, keeping the folds. Run once:
    python whites.py <source jpg> <target jpg>"""
import sys
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
im = Image.open(src).convert("RGB")
px = im.load()
W, H = im.size
k = W / 1024
# (x0, y0, x1, y1, base, gain) in the 1024 px layout: the two trouser legs, the two shoes with their soles
AREAS = [(0, 600, 315, 1024, 198, 1.0), (710, 600, 1024, 1024, 198, 1.0), (160, 0, 355, 250, 214, 0.6), (685, 0, 870, 250, 214, 0.6)]
for x0, y0, x1, y1, base, gain in AREAS:
    for y in range(int(y0 * k), int(y1 * k)):
        for x in range(int(x0 * k), int(x1 * k)):
            r, g, b = px[x, y]
            lum = (r * 299 + g * 587 + b * 114) // 1000
            if lum < 110:
                v = min(246, int(base + lum * gain))
                px[x, y] = (v, v, min(250, v + 3))
im.save(dst, quality=90)
print(dst, im.size)
