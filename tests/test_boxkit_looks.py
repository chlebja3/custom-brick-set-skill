import numpy as np
import pytest
from PIL import Image, ImageDraw

import boxkit

RED, BLUE, WHITE = (200, 0, 0), (0, 0, 200), (255, 255, 255)


@pytest.fixture(autouse=True)
def keep_dpi():
    dpi = boxkit.DPI
    yield
    boxkit.set_dpi(dpi)


def blank(w_mm: float = 100, h_mm: float = 80) -> Image.Image:
    boxkit.set_dpi(150)
    return Image.new("RGB", (boxkit.mm(w_mm), boxkit.mm(h_mm)), "white")


def at(img: Image.Image, x_mm: float, y_mm: float) -> tuple:
    return img.getpixel((boxkit.mm(x_mm), boxkit.mm(y_mm)))


def test_edge_strip_left_and_top():
    img = blank()
    boxkit.edge_strip(img, RED, 10, 6)
    assert at(img, 50, 5) == RED and at(img, 3, 60) == RED
    assert at(img, 50, 30) == WHITE and at(img, 97, 60) == WHITE


def test_edge_strip_right_with_line():
    img = blank()
    boxkit.edge_strip(img, RED, 10, 6, side="right", line=BLUE, line_mm=1.5)
    assert at(img, 97, 60) == RED and at(img, 3, 60) == WHITE
    assert at(img, 93.3, 60) == BLUE and at(img, 50, 10.7) == BLUE
    assert at(img, 50, 13) == WHITE


def test_edge_strip_top_only_and_bad_side():
    img = blank()
    boxkit.edge_strip(img, RED, 8, 0)
    assert at(img, 0.5, 40) == WHITE and at(img, 50, 4) == RED
    with pytest.raises(ValueError):
        boxkit.edge_strip(img, RED, 8, 5, side="top")


@pytest.mark.parametrize("corner, inside, outside", [
    ("top-left", (3, 3), (97, 77)), ("top-right", (97, 3), (3, 3)),
    ("bottom-left", (3, 77), (3, 3)), ("bottom-right", (97, 77), (3, 77)),
])
def test_corner_wedge_corners(corner, inside, outside):
    img = blank()
    boxkit.corner_wedge(img, RED, corner, 40, 30)
    assert at(img, *inside) == RED and at(img, *outside) == WHITE


def test_corner_wedge_is_a_triangle_with_accent_line():
    img = blank()
    boxkit.corner_wedge(img, RED, "top-left", 40, 30, line=BLUE, line_mm=2)
    assert at(img, 30, 20) == WHITE                     # beyond the long side and its line
    assert at(img, 10, 10) == RED
    assert at(img, 39.5, 0.5) == BLUE                   # the accent line along the long side
    with pytest.raises(ValueError):
        boxkit.corner_wedge(img, RED, "middle")


def figure() -> Image.Image:
    """A transparent stand-in for a standing figure render: a yellow head over a blue body."""
    pic = Image.new("RGBA", (200, 400), (0, 0, 0, 0))
    draw = ImageDraw.Draw(pic)
    draw.ellipse((60, 20, 140, 100), fill=(250, 200, 0, 255))
    draw.rectangle((40, 100, 160, 380), fill=(0, 0, 200, 255))
    return pic


def test_cutout_head_keeps_head_and_shoulders_with_outline():
    boxkit.set_dpi(150)
    img = Image.new("RGB", (boxkit.mm(100), boxkit.mm(80)), (20, 120, 20))
    box = boxkit.cutout_head(img, figure(), (50, 40), 30, share=0.4)
    assert box[3] - box[1] == pytest.approx(30, abs=0.2)
    arr = np.asarray(img)
    yellow = np.all(arr == (250, 200, 0), axis=2)
    assert yellow.any()
    ys = np.nonzero(yellow)[0]
    assert ys.min() >= boxkit.mm(box[1]) - 1 and ys.max() <= boxkit.mm(box[3])
    white = np.all(arr == 255, axis=2)
    assert white.any()                                       # the outline
    assert not np.any(np.all(arr[boxkit.mm(box[3]) + 3:] == (0, 0, 200), axis=2))   # body below the cut is gone


def test_cutout_head_writes_the_name_below():
    boxkit.set_dpi(150)
    img = Image.new("RGB", (boxkit.mm(100), boxkit.mm(80)), (20, 120, 20))
    box = boxkit.cutout_head(img, figure(), (50, 30), 30, name="Walker", ink=RED)
    below = np.asarray(img)[boxkit.mm(box[3]) + 2:]
    assert np.any(np.all(below == RED, axis=2))


def test_top_band_flat_with_line():
    img = blank()
    boxkit.top_band(img, RED, 12, line=BLUE, line_mm=2, gradient=0)
    assert at(img, 50, 6) == RED
    assert at(img, 50, 13) == BLUE
    assert at(img, 50, 16) == WHITE


def test_top_band_runs_smoothly_from_one_depth_to_the_other():
    img = blank(106, 80)                       # 100 mm trim + 3 mm bleed each side
    boxkit.top_band(img, RED, (10, 30), gradient=0)
    column = np.asarray(img)[:, :, 0] == 200

    def depth(x_mm: float) -> float:
        return column[:, boxkit.mm(x_mm)].sum() / boxkit.PX_PER_MM

    assert depth(1) == pytest.approx(10, abs=0.3)        # bleed and corner: the left depth, flat
    assert depth(4) == pytest.approx(10, abs=0.3)
    assert depth(105) == pytest.approx(30, abs=0.3)
    assert depth(53) == pytest.approx(20, abs=0.3)       # half way in the middle
    depths = [depth(x) for x in range(1, 106, 5)]
    assert depths == sorted(depths)


def test_top_band_sag_bows_the_middle():
    img = blank(106, 80)
    boxkit.top_band(img, RED, 10, sag_mm=4, gradient=0)
    assert at(img, 53, 13) == RED
    assert at(img, 4, 12) == WHITE


def test_end_band_depths_meet_front_and_back():
    assert boxkit.end_band_depths("left", 7, 26) == (26, 7)
    assert boxkit.end_band_depths("right", 7, 26) == (7, 26)
    with pytest.raises(ValueError):
        boxkit.end_band_depths("top", 7, 26)


def test_top_band_reach_sweeps_down_the_left_then_stays_level():
    img = blank(200, 120)
    boxkit.top_band(img, RED, (60, 15), line=BLUE, line_mm=1.5, gradient=0, reach=0.5)
    assert at(img, 5, 55) == RED                     # the deep left column
    assert at(img, 150, 10) == RED and at(img, 150, 30) == WHITE     # level right part
    assert at(img, 190, 15.8) == BLUE                # the line follows the edge
    with pytest.raises(ValueError):
        boxkit.top_band(img, RED, 10, reach=0)


def test_callout_name_tag_sits_on_the_bottom_of_the_disc():
    img = blank()
    boxkit.callout(img, figure(), (50, 40), 30, "white", BLUE, name="Mia", tag_fill=RED)
    tag = np.array(img)[boxkit.mm(54):boxkit.mm(56), boxkit.mm(40):boxkit.mm(60)].reshape(-1, 3)
    assert (tag == RED).all(axis=1).any()


def test_info_column_stacks_age_name_and_pieces():
    img = blank()
    bottom = boxkit.info_column(img, 10, 10, 40, "6+", "A long set name here", "102", ink=RED)
    assert 30 < bottom < 80
    ink = np.where((np.array(img) == RED).all(axis=2))
    assert ink[1].min() >= boxkit.mm(9.5) and ink[1].max() <= boxkit.mm(50.5)


def test_starburst_and_thought_bubble_draw_around_their_centre():
    img = blank()
    boxkit.starburst(img, (30, 30), 12, fill=RED, ring=BLUE, text="!")
    assert at(img, 30, 22) == RED and at(img, 70, 30) == WHITE and at(img, 30, 45) == WHITE
    boxkit.thought_bubble(img, (55, 5, 95, 35), (60, 70), fill=RED)
    assert at(img, 75, 20) == RED
    assert at(img, 95, 70) == WHITE
    trail = np.array(img)[boxkit.mm(40):boxkit.mm(68), boxkit.mm(55):boxkit.mm(75)]
    assert (trail == RED).all(axis=2).any()


def test_step_corner_fills_strip_and_column_with_a_stepped_edge():
    img = blank(200, 120)
    boxkit.step_corner(img, RED, 10, 40, 90, step_mm=5, line=BLUE)
    assert at(img, 150, 5) == RED and at(img, 5, 60) == RED        # top strip, left column
    assert at(img, 150, 20) == WHITE and at(img, 5, 110) == WHITE   # picture right of and under the corner
    assert at(img, 100, 50) == WHITE
    row = np.array(img)[boxkit.mm(14), :, :]                       # just under the strip the stairs still reach right
    assert (row == RED).all(axis=1).sum() > boxkit.mm(60)


def test_cloud_edge_and_pixel_edge():
    img = blank()
    boxkit.cloud_edge(img, BLUE, 20, puff_mm=5, cloud=RED)
    assert at(img, 50, 5) == BLUE and at(img, 50, 70) == WHITE
    assert (np.array(img)[boxkit.mm(20)] == RED).all(axis=1).mean() > 0.8
    with pytest.raises(ValueError):
        boxkit.cloud_edge(img, BLUE, 20, side="left")
    img = blank()
    boxkit.pixel_edge(img, RED, 8, cell_mm=4, rough=2, side="left")
    assert at(img, 2, 40) == RED and at(img, 60, 40) == WHITE
    reach = [(np.array(img)[boxkit.mm(y), :, :] == RED).all(axis=1).sum() for y in range(2, 78, 4)]
    assert min(reach) >= boxkit.mm(7.5) and max(reach) > min(reach)
    with pytest.raises(ValueError):
        boxkit.pixel_edge(img, RED, 8, side="right")


def dull_scene() -> Image.Image:
    rng = np.random.default_rng(1)
    a = np.zeros((120, 160, 3))
    a[:, :80] = (150, 130, 120)          # a dull warm grey
    a[:, 80:] = (90, 110, 140)           # a dull blue
    a[:40, :40] = (250, 250, 250)        # a white area
    a[80:, 120:] = (240, 200, 30)        # a strong yellow (minifigure)
    a += rng.normal(0, 4, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def saturation(a: np.ndarray) -> np.ndarray:
    a = a.astype(float)
    return (a.max(axis=2) - a.min(axis=2)) / np.maximum(a.max(axis=2), 1)


def test_retail_grade_adds_colour_keeps_whites_and_does_not_clip():
    img = dull_scene()
    out = np.asarray(boxkit.retail_grade(img))
    before = np.asarray(img)
    gain = saturation(out[:, 40:120]).mean() / saturation(before[:, 40:120]).mean()
    assert 1.06 < gain < 1.3                                                    # dull colours gain, but no neon
    assert out[5:35, 5:35].mean() >= 248                                                       # whites stay white
    assert (out[:, 40:150] >= 254).mean() < 0.01 and (out <= 2).mean() < 0.01                  # no clipped areas
    yellow_before, yellow_after = saturation(before[85:, 125:]).mean(), saturation(out[85:, 125:]).mean()
    assert yellow_after < yellow_before * 1.08                                                  # skin/yellow guarded
    assert np.asarray(boxkit.retail_grade(img, 0)).tolist() == before.tolist()


def test_retail_grade_leaves_no_halo_at_a_hard_edge():
    a = np.full((200, 300, 3), 90.0)
    a[:, 150:] = 200.0                                                          # a mid-grey step, like hair on a wall
    out = np.asarray(boxkit.retail_grade(Image.fromarray(a.astype(np.uint8)))).astype(float)
    dark, light = out[:, 100:140], out[:, 160:200]
    near_dark, near_light = out[:, 146:150], out[:, 150:154]
    assert abs(near_dark.mean() - dark.mean()) < 3 and abs(near_light.mean() - light.mean()) < 3


def test_retail_grade_keeps_alpha_and_paste_render_grades_by_default():
    pic = Image.new("RGBA", (40, 30), (120, 110, 100, 255))
    pic.paste((0, 0, 0, 0), (0, 0, 10, 30))
    out = boxkit.retail_grade(pic)
    assert out.mode == "RGBA" and out.getpixel((5, 5))[3] == 0 and out.getpixel((30, 5))[3] == 255
    plain = blank()
    graded = blank()
    boxkit.paste_render(plain, Image.new("RGB", (40, 30), (120, 140, 170)), (10, 10, 50, 40), grade=0)
    boxkit.paste_render(graded, Image.new("RGB", (40, 30), (120, 140, 170)), (10, 10, 50, 40))
    assert saturation(np.asarray(graded)[None, boxkit.mm(25):boxkit.mm(26), boxkit.mm(30)])[0, 0] > \
        saturation(np.asarray(plain)[None, boxkit.mm(25):boxkit.mm(26), boxkit.mm(30)])[0, 0]


def test_wordmark_default_is_clean_white_with_a_short_soft_shadow():
    img = Image.new("RGB", (blank().width, blank().height), BLUE)
    box = boxkit.wordmark(img, "SUNNY", (10, 40), 16)
    a = np.asarray(img).astype(int)
    letters = a[box[1]:box[3], box[0]:box[2]]
    white = (letters == 255).all(axis=2)
    assert white.mean() > 0.3
    cap = (np.nonzero(white.any(axis=1))[0][[0, -1]] @ (-1, 1)) / boxkit.mm(1)
    assert 15 < cap < 17                                              # capitals about the asked height
    soft = ~white & ~(letters == BLUE).all(axis=2)
    dark = (letters.sum(axis=2) < sum(BLUE) - 60) & soft
    assert not dark[:, : boxkit.mm(0.3)].any()                        # no keyline: nothing dark at the left edge
    below = a[box[3] + 1, box[0]:box[2]]
    assert (below.sum(axis=1) < sum(BLUE) - 10).any()                 # a shadow just under the letters
    assert (below.sum(axis=1) > sum(BLUE) - 120).all()                # and only a soft one
    assert (a[box[3] + boxkit.mm(2)] == BLUE).all()                   # short: nothing further off


def test_wordmark_outline_option_adds_a_dark_keyline():
    img = Image.new("RGB", (blank().width, blank().height), BLUE)
    box = boxkit.wordmark(img, "SUNNY", (10, 40), 16, outline=(10, 40, 105))
    letters = np.asarray(img).astype(int)[box[1]:box[3], box[0]:box[2]]
    assert (letters == 255).all(axis=2).mean() > 0.2
    assert (np.abs(letters - (10, 40, 105)) <= 3).all(axis=2).mean() > 0.05
