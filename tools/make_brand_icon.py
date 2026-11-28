"""Draw the integration's original brand icon (no third-party marks).

Usage (Pillow is not a project dependency):
    uv run --with pillow python tools/make_brand_icon.py custom_components/cambridge_cxa_home/brand

Writes icon.png (256x256) and icon@2x.png (512x512): square, transparent, trimmed,
as the Home Assistant brands rules require.
"""

import sys

from PIL import Image, ImageDraw

out = sys.argv[1]
N = 2048  # supersampled canvas
img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
u = N / 64  # design grid: 64 x 64


def R(x0, y0, x1, y1):
    """Box on the 64x64 design grid, in canvas pixels."""
    return [x0 * u, y0 * u, x1 * u, y1 * u]


# Amplifier body: wide and flat, dark slate with a lighter top band.
d.rounded_rectangle(R(0, 14, 64, 48), radius=5 * u, fill=(38, 50, 64, 255))
d.rounded_rectangle(R(0, 14, 64, 20), radius=5 * u, fill=(54, 70, 88, 255))
d.rectangle(R(0, 17, 64, 20), fill=(54, 70, 88, 255))
# Feet
d.rounded_rectangle(R(6, 47, 14, 51), radius=1.2 * u, fill=(38, 50, 64, 255))
d.rounded_rectangle(R(50, 47, 58, 51), radius=1.2 * u, fill=(38, 50, 64, 255))
# Volume knob: ring, face, pointer
d.ellipse(R(40, 21.5, 59, 40.5), fill=(200, 210, 220, 255))
d.ellipse(R(42, 23.5, 57, 38.5), fill=(150, 164, 178, 255))
d.line([49.5 * u, 31 * u, 45.2 * u, 26.2 * u], fill=(38, 50, 64, 255), width=int(2.2 * u))
# Status light (teal) and input selector dots
d.ellipse(R(5, 23, 9, 27), fill=(0, 200, 170, 255))
for i, x in enumerate((13, 18.5, 24, 29.5)):
    d.ellipse(R(x, 23.5, x + 3, 26.5), fill=(0, 200, 170, 255) if i == 1 else (120, 136, 152, 255))
# Small serial (DB9-style) plug, lower left
d.polygon(
    [(5 * u, 31 * u), (25 * u, 31 * u), (23 * u, 39 * u), (7 * u, 39 * u)],
    fill=(200, 210, 220, 255),
)
for x in (9, 12.5, 16, 19.5):
    d.ellipse(R(x, 32.8, x + 1.8, 34.6), fill=(38, 50, 64, 255))
for x in (10.75, 14.25, 17.75):
    d.ellipse(R(x, 35.8, x + 1.8, 37.6), fill=(38, 50, 64, 255))

# Trim transparent rows (keeps it square by padding back to the longest side).
bbox = img.getbbox()
img = img.crop(bbox)
side = max(img.size)
sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
sq.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
for size, name in ((256, "icon.png"), (512, "icon@2x.png")):
    sq.resize((size, size), Image.LANCZOS).save(f"{out}/{name}", optimize=True)
print("ok")
