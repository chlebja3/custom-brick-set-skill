import json

import numpy as np
import pytest
from PIL import Image, ImageDraw

import boxkit

PROJECT = {"box": {"w": 170, "h": 150, "d": 50}, "texts": {"set_name": "Park Day", "empty": "  "}}
MAGENTA = (255, 0, 255)


def test_canvas_size_front_170x150():
    img = boxkit.canvas(PROJECT, "front")
    assert img.size == (boxkit.mm(176), boxkit.mm(156))


def test_side_sizes():
    assert boxkit.side_size(PROJECT, "back") == (170, 150)
    assert boxkit.side_size(PROJECT, "left") == (50, 150)
    assert boxkit.side_size(PROJECT, "top") == (170, 50)


def test_text_of_missing_is_none():
    assert boxkit.text_of(PROJECT, "set_name") == "Park Day"
    assert boxkit.text_of(PROJECT, "nope") is None
    assert boxkit.text_of(PROJECT, "empty") is None


def test_placeholder_is_magenta():
    img = Image.new("RGB", (boxkit.mm(40), boxkit.mm(20)), "white")
    boxkit.placeholder(img, (2, 2, 38, 18), "age")
    assert img.getpixel((boxkit.mm(3), boxkit.mm(3))) == MAGENTA
    assert img.getpixel((boxkit.mm(1), boxkit.mm(1))) == (255, 255, 255)


def test_logo_slot_print_mode_draws_nothing():
    img = Image.new("RGB", (boxkit.mm(40), boxkit.mm(20)), "white")
    boxkit.logo_slot(img, (2, 2, 38, 18), None, preview=False)
    assert np.all(np.asarray(img) == 255)


def test_logo_slot_preview_draws_outline_and_user_logo_is_placed(tmp_path):
    img = Image.new("RGB", (boxkit.mm(40), boxkit.mm(20)), "white")
    boxkit.logo_slot(img, (2, 2, 38, 18), None, preview=True)
    assert np.any(np.asarray(img) != 255)
    logo = tmp_path / "logo.png"
    Image.new("RGB", (50, 50), (0, 0, 255)).save(logo)
    img = Image.new("RGB", (boxkit.mm(40), boxkit.mm(20)), "white")
    boxkit.logo_slot(img, (2, 2, 38, 18), logo, preview=False)
    assert img.getpixel((boxkit.mm(20), boxkit.mm(10))) == (0, 0, 255)


def test_fit_text_stays_inside_box():
    img = Image.new("RGB", (boxkit.mm(100), boxkit.mm(40)), "white")
    box = (10, 5, 60, 25)
    boxkit.fit_text(ImageDraw.Draw(img), box, "A rather long title for a box", 700, "black")
    ys, xs = np.nonzero(np.asarray(img.convert("L")) < 128)
    assert len(xs) > 0
    assert xs.min() >= boxkit.mm(box[0]) - 1 and xs.max() <= boxkit.mm(box[2]) + 1
    assert ys.min() >= boxkit.mm(box[1]) - 1 and ys.max() <= boxkit.mm(box[3]) + 1


def test_save_side_rejects_wrong_size(tmp_path):
    (tmp_path / "project.json").write_text(json.dumps(PROJECT))
    with pytest.raises(ValueError):
        boxkit.save_side(Image.new("RGB", (10, 10)), tmp_path, "front")


def test_save_side_writes_art_png(tmp_path):
    (tmp_path / "project.json").write_text(json.dumps(PROJECT))
    boxkit.save_side(boxkit.canvas(PROJECT, "left"), tmp_path, "left")
    assert Image.open(tmp_path / "art" / "left.png").size == (boxkit.mm(56), boxkit.mm(156))


def test_print_dpi_per_project_scales_canvas_and_mm():
    try:
        full = boxkit.canvas(PROJECT, "front").size
        half = boxkit.canvas({**PROJECT, "print_dpi": 300}, "front").size
        assert abs(half[0] * 2 - full[0]) <= 2 and abs(half[1] * 2 - full[1]) <= 2
        assert boxkit.mm(25.4) == 300
    finally:
        boxkit.set_dpi(boxkit.DEFAULT_DPI)
    assert boxkit.mm(25.4) == 600


def test_print_dpi_rejects_nonsense():
    with pytest.raises(SystemExit):
        boxkit.print_dpi({"print_dpi": 20})


def model_picture() -> Image.Image:
    """A transparent 'render': a red block with empty space around it."""
    pic = Image.new("RGBA", (200, 100), (0, 0, 0, 0))
    ImageDraw.Draw(pic).rectangle((50, 20, 149, 79), fill=(200, 0, 0, 255))
    return pic


def test_trim_crops_to_the_model():
    assert boxkit.trim(model_picture(), 0).size == (100, 60)


def test_trim_with_offset_maps_render_positions():
    pic, (left, top) = boxkit.trim(model_picture(), 0, with_offset=True)
    assert pic.size == (100, 60) and (left, top) == (50, 20)
    assert pic.getpixel((120 - left, 40 - top)) == (200, 0, 0, 255)     # render pixel (120, 40) in the trimmed one
    pic, offset = boxkit.trim(model_picture(), 0.1, with_offset=True)
    assert offset == (40, 10)


def test_paste_render_returns_where_the_picture_went():
    img = Image.new("RGB", (boxkit.mm(100), boxkit.mm(50)), "white")
    pic = boxkit.trim(model_picture(), 0)
    x, y, per_px = boxkit.paste_render(img, pic, (10, 10, 60, 40), "centre", grade=0)
    assert abs(x - 10) < 0.2 and abs(y - 10) < 0.2 and abs(per_px - 0.5) < 0.01
    centre = (boxkit.mm(x + 50 * per_px), boxkit.mm(y + 30 * per_px))
    assert img.getpixel(centre) == (200, 0, 0)


def test_paste_render_cover_fills_and_stays_inside():
    img = Image.new("RGB", (boxkit.mm(100), boxkit.mm(50)), "white")
    boxkit.paste_render(img, Image.new("RGB", (40, 10), "blue"), (10, 10, 30, 40), cover=True, grade=0)
    a = np.asarray(img)
    assert (a[boxkit.mm(11):boxkit.mm(39), boxkit.mm(11):boxkit.mm(29)] == (0, 0, 255)).all()
    assert (a[:, boxkit.mm(31):] == 255).all() and (a[:, :boxkit.mm(9)] == 255).all()


def test_backdrop_sky_on_top_ground_below():
    img = Image.new("RGB", (boxkit.mm(120), boxkit.mm(80)), "white")
    boxkit.backdrop(img, "#7cc3ef", "#e4f4ff", "#6dbb4f", 40)
    top, bottom = img.getpixel((boxkit.mm(10), boxkit.mm(2))), img.getpixel((boxkit.mm(10), boxkit.mm(78)))
    assert top[2] > top[1] and bottom == (0x6d, 0xbb, 0x4f)


def test_callout_feature_panel_arrow_info_box_draw_inside_their_area():
    img = Image.new("RGB", (boxkit.mm(120), boxkit.mm(80)), "white")
    boxkit.callout(img, model_picture(), (20, 20), 20, "#fff7d6", "#f2b705")
    assert img.getpixel((boxkit.mm(20), boxkit.mm(25))) == (200, 0, 0)       # the picture sits low in the disc
    boxkit.feature_panel(img, model_picture(), (50, 5, 110, 45), "1", "#f2b705", "black")
    r, g, b = img.getpixel((boxkit.mm(80), boxkit.mm(25)))      # the close-up gets the retail grade
    assert r >= 200 and g < 30 and b < 30
    assert img.getpixel((boxkit.mm(107), boxkit.mm(42))) == (255, 255, 255)    # transparent render corner: white
    boxkit.arrow(img, (10, 70), (60, 60), (0, 0, 255))
    boxkit.info_box(img, (90, 55, 115, 78), "6+", "71 pcs", "white", "black")
    a = np.asarray(img)
    assert (a[boxkit.mm(55):boxkit.mm(75), boxkit.mm(10):boxkit.mm(60)] == (0, 0, 255)).all(axis=-1).any()
    assert (a[:, boxkit.mm(118.5):] == 255).all()                          # only a soft shadow beyond the boxes


def test_vertical_text_is_taller_than_wide():
    img = Image.new("RGB", (boxkit.mm(20), boxkit.mm(80)), "white")
    boxkit.vertical_text(img, (2, 2, 18, 78), "Sunny Park", 700, "black")
    ys, xs = np.nonzero(np.asarray(img.convert("L")) < 128)
    assert ys.max() - ys.min() > 2 * (xs.max() - xs.min())


def test_short_arrow_draws_without_error():
    img = Image.new("RGB", (boxkit.mm(30), boxkit.mm(30)), "white")
    for length in (3, 2, 1, 0.3):
        boxkit.arrow(img, (10, 10 + 4 * length), (10 + length, 10 + 4 * length), (0, 0, 255))
    assert (np.asarray(img) == (0, 0, 255)).all(axis=-1).any()


def test_feature_panel_with_transparent_render_has_white_corners_inside_the_panel():
    img = Image.new("RGB", (boxkit.mm(80), boxkit.mm(60)), (10, 120, 10))
    pic = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    boxkit.feature_panel(img, pic, (10, 10, 60, 50), None, "#f2b705", "black")
    assert img.getpixel((boxkit.mm(14), boxkit.mm(14))) == (255, 255, 255)
    assert img.getpixel((boxkit.mm(56), boxkit.mm(46))) == (255, 255, 255)
    assert img.getpixel((boxkit.mm(75), boxkit.mm(5))) == (10, 120, 10)        # outside: untouched
