"""Front of the box in a retail layout: the hero picture over a sky-and-hills background, a header band with the
theme word and set name, the empty logo slot, the age and piece count, round figure call-outs and the example mark."""
from PIL import ImageDraw

from scene import boxkit, PROJECT, PROJECT_DIR, INK, backdrop, picture

band, accent = PROJECT["theme"]["band"], PROJECT["theme"]["accent"]
img = backdrop("front", 92)
# The committed hero is a web-size copy (2300 px across about 225 mm, roughly 250 dpi effective, upscaled onto the
# 300 dpi canvas): fine for the example. A real project renders its hero at the print width (see box-art.md).
boxkit.paste_render(img, boxkit.trim(picture("hero")), (4, 50, 228, 174), "bottom")
boxkit.band(img, 0, 40, band)
boxkit.band(img, 40, 41.5, accent, gradient=0)
draw = ImageDraw.Draw(img)
boxkit.logo_slot(img, (10, 8, 46, 34), None, preview=False)
boxkit.fit_text(draw, (52, 9, 170, 17), boxkit.text_of(PROJECT, "theme_word").upper(), 700, "#fff3c4")
boxkit.fit_text(draw, (52, 18, 186, 35), boxkit.text_of(PROJECT, "set_name"), 700, "white")
boxkit.info_box(img, (198, 8, 226, 36), boxkit.text_of(PROJECT, "age"), f"{PROJECT['pieces']} pcs", "white", INK)
for centre, key in (((181, 62), "figure_a"), ((209, 62), "figure_b")):
    boxkit.callout(img, picture(key), centre, 23, "#fff7d6", accent)
    boxkit.rounded_panel(img, (centre[0] - 12, centre[1] + 13, centre[0] + 12, centre[1] + 18), band, 2, shadow=False)
    boxkit.fit_text(draw, (centre[0] - 11, centre[1] + 13.6, centre[0] + 11, centre[1] + 17.4),
                    boxkit.text_of(PROJECT, key), 700, "white", align="center")
boxkit.rounded_panel(img, (190, 158, 227, 167), accent, 2)
boxkit.fit_text(draw, (193, 159.8, 224, 165.4), "EXAMPLE SET", 700, INK, align="center")
boxkit.save_side(img, PROJECT_DIR, "front")
