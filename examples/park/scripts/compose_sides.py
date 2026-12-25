"""Left, right, top and bottom of the box: set name, a small model shot, the figure line-up, age and pieces."""
from PIL import ImageDraw

from scene import boxkit, PROJECT, PROJECT_DIR, INK, backdrop, picture

band, accent = PROJECT["theme"]["band"], PROJECT["theme"]["accent"]
name = boxkit.text_of(PROJECT, "set_name")
theme = boxkit.text_of(PROJECT, "theme_word").upper()
age, pieces = boxkit.text_of(PROJECT, "age"), f"{PROJECT['pieces']} pcs"
figures = (picture("figure_a"), picture("figure_b"))

for side in ("left", "right"):
    w, h = boxkit.side_size(PROJECT, side)
    img = backdrop(side, 78)
    boxkit.band(img, 0, 34, band)
    boxkit.band(img, 34, 35.5, accent, gradient=0)
    draw = ImageDraw.Draw(img)
    boxkit.fit_text(draw, (9, 9, w - 3, 14), theme, 700, "#fff3c4", align="center")
    boxkit.fit_text(draw, (9, 16, w - 3, 30), name, 700, "white", align="center")
    # the model fills the narrow side and runs off both edges, as on real boxes: its box is wider than the canvas,
    # shifted so the tree and the figures stay in view
    shift = -8 if side == "left" else 0
    boxkit.paste_render(img, boxkit.trim(picture(side)), (-16 + shift, 36, w + 22 + shift, 128), "bottom")
    for i, fig in enumerate(figures):
        boxkit.callout(img, fig, (3 + w * (0.3 + 0.4 * i), 137), 19, "#fff7d6", accent)
    boxkit.info_box(img, (3 + w / 2 - 13, 150, 3 + w / 2 + 13, 167), age, pieces, "white", INK)
    boxkit.save_side(img, PROJECT_DIR, side)

for side in ("top", "bottom"):
    w, h = boxkit.side_size(PROJECT, side)
    img = boxkit.canvas(PROJECT, side, band)
    boxkit.band(img, 0, h + 6, band)
    draw = ImageDraw.Draw(img)
    if side == "top":
        boxkit.fit_text(draw, (12, 12, 100, 19), theme, 700, "#fff3c4")
        boxkit.fit_text(draw, (12, 21, 96, 38), name, 700, "white")
        boxkit.info_box(img, (12, 42, 40, 57), age, pieces, "white", INK)
        for i, fig in enumerate(figures):
            boxkit.callout(img, fig, (118 + 25 * i, 35), 22, "#fff7d6", accent)
        boxkit.paste_render(img, boxkit.trim(picture("hero")), (160, 8, w - 4, h - 2), "centre")
    else:
        boxkit.fit_text(draw, (12, 12, w - 6, 24), f"{name}  -  {PROJECT['pieces']} pieces, 2 minifigures, 1 cat",
                        700, "white", align="center")
        boxkit.fit_text(draw, (12, 30, w - 6, 40), boxkit.text_of(PROJECT, "small_print"), 400, "white",
                        align="center")
        boxkit.rounded_panel(img, (w / 2 - 15, 47, w / 2 + 21, 56), accent, 2, shadow=False)
        boxkit.fit_text(draw, (w / 2 - 12, 48.8, w / 2 + 18, 54.2), "EXAMPLE SET", 700, INK, align="center")
    boxkit.save_side(img, PROJECT_DIR, side)
