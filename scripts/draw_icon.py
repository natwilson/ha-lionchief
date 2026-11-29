"""Draw the integration's brand icon: an original side-view steam locomotive.

Usage (needs Pillow):
    python scripts/draw_icon.py custom_components/lionchief/brand
    python scripts/draw_icon.py custom_components/lionchief/brand dark
"""
import sys

from PIL import Image, ImageDraw

S = 2048  # draw at 4x of 512 for anti-aliasing
RED = (200, 32, 46, 255)
GREEN = (22, 110, 62, 255)
DARK_MODE = len(sys.argv) > 2 and sys.argv[2] == "dark"
DARK = (205, 205, 212, 255) if DARK_MODE else (40, 40, 44, 255)
GREY = (110, 110, 118, 255) if DARK_MODE else (150, 150, 156, 255)
WHITE = (255, 255, 255, 255)
YELLOW = (255, 214, 64, 255)

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)


def u(v):  # design units are a 512 grid
    return int(v * S / 512)


def rr(box, r, fill):
    d.rounded_rectangle([u(x) for x in box], radius=u(r), fill=fill)


def circle(cx, cy, r, fill):
    d.ellipse([u(cx - r), u(cy - r), u(cx + r), u(cy + r)], fill=fill)


# Frame / running board
rr((52, 300, 470, 334), 8, DARK)
# Cab (back, left) with roof and window
rr((48, 128, 196, 312), 14, GREEN)
rr((36, 112, 208, 140), 10, DARK)
rr((84, 160, 160, 226), 10, WHITE)
# Boiler (red) with peppermint stripes
rr((186, 176, 438, 304), 60, RED)
for x in (244, 304, 364):
    d.rectangle([u(x), u(178), u(x + 20), u(302)], fill=WHITE)
# Smokestack and steam dome
rr((380, 108, 424, 184), 8, DARK)
rr((368, 96, 436, 120), 8, DARK)
rr((280, 150, 330, 184), 16, GREEN)
# Smokebox front and headlight
rr((420, 182, 456, 300), 14, DARK)
circle(450, 214, 18, YELLOW)
# Pilot (cowcatcher)
d.polygon([(u(436), u(334)), (u(486), u(334)), (u(436), u(286))], fill=DARK)
# Wheels: two drivers and a lead wheel
for cx, cy, r in ((128, 362, 62), (272, 362, 62), (400, 382, 42)):
    circle(cx, cy, r, DARK)
    circle(cx, cy, r - 14, GREY)
    circle(cx, cy, r * 0.28, DARK)
# Side rod linking the drivers
rr((120, 376, 282, 394), 8, WHITE)

big = img.resize((512, 512), Image.LANCZOS)
prefix = "dark_" if DARK_MODE else ""
big.save(f"{sys.argv[1]}/{prefix}icon@2x.png", optimize=True)
big.resize((256, 256), Image.LANCZOS).save(f"{sys.argv[1]}/{prefix}icon.png", optimize=True)
