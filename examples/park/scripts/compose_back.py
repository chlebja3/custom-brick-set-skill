"""Back of the box in a retail layout: a big picture from behind, three numbered play features with arrows into it,
the description, a small figure line-up and the small print."""
from PIL import ImageDraw

from scene import boxkit, PROJECT, PROJECT_DIR, INK, backdrop, picture

band, accent = PROJECT["theme"]["band"], PROJECT["theme"]["accent"]
# Where each play feature is, in pixels of the packed picture renders/back.jpg (FRAME, before trim): the `PX` lines
# that blender_render.py printed for the camera's "track" list, minus the crop box and times the scale that
# pack_renders.py printed. A real project uses the PX lines of its full-size render as they are. The raster
# stand-in (no renders) is only roughly the same view, so its spots are scaled from FRAME and only roughly right.
FRAME = (1300, 911)
SPOTS = {"play_cat": (292, 391), "play_lamp": (722, 312), "play_bench": (929, 417)}

img = backdrop("back", 80)
boxkit.band(img, 0, 24, band)
boxkit.band(img, 24, 25.5, accent, gradient=0)
draw = ImageDraw.Draw(img)
boxkit.fit_text(draw, (10, 8, 226, 19), boxkit.text_of(PROJECT, "tagline"), 700, "white")
full = picture("back")
back, (left, top) = boxkit.trim(full, 0, with_offset=True)
x, y, per_px = boxkit.paste_render(img, back, (-8, 27, 146, 122), "bottom")

boxkit.rounded_panel(img, (154, 31, 228, 76), "white", 3)
boxkit.fit_text(draw, (158, 35, 224, 72), boxkit.text_of(PROJECT, "back_text"), 400, INK)
for i, key in enumerate(("figure_a", "figure_b")):
    cx = 181 + 30 * i
    boxkit.callout(img, picture(key), (cx, 97), 19, "#fff7d6", accent)
    boxkit.fit_text(draw, (cx - 14, 108, cx + 14, 112.5), boxkit.text_of(PROJECT, key), 700, INK, align="center")

for i, key in enumerate(SPOTS):
    x0 = 8 + 74 * i
    panel = (x0, 117, x0 + 70, 157)
    boxkit.feature_panel(img, picture(key), panel, str(i + 1), accent, INK)
    sx, sy = SPOTS[key][0] * full.width / FRAME[0], SPOTS[key][1] * full.height / FRAME[1]
    tx, ty = x + (sx - left) * per_px, y + (sy - top) * per_px      # trimmed picture -> canvas mm
    boxkit.arrow(img, (min(max(tx, x0 + 10), x0 + 60), 116), (tx, ty), accent, bend=0.12)

boxkit.rounded_panel(img, (154, 79, 228, 84), accent, 2, shadow=False)
boxkit.fit_text(draw, (156, 79.7, 226, 83.3), f"{PROJECT['pieces']} pieces, 2 minifigures, 1 cat", 700, INK,
                align="center")
boxkit.fit_text(draw, (8, 160, 228, 166), boxkit.text_of(PROJECT, "small_print"), 400, INK)
boxkit.save_side(img, PROJECT_DIR, "back")
