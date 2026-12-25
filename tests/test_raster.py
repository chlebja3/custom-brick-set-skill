import numpy as np
import pytest

import instructions
from legoset import raster


def at(x=0.0, y=0.0, z=0.0):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def opaque_width(img):
    a = np.array(img)[..., 3]
    cols = np.flatnonzero((a > 200).any(0))
    return cols[-1] - cols[0] + 1


def test_render_box_silhouette_size(lib):
    img, _ = raster.render([("box2x2.dat", "4", at())], lib, yaw=0, pitch=0, px_ldu=2.0)
    assert abs(opaque_width(img) - 80) <= 4


def test_transparent_background(lib):
    img, _ = raster.render([("box2x2.dat", "4", at())], lib, yaw=30, pitch=25)
    a = np.array(img)
    assert img.mode == "RGBA"
    assert a[0, 0, 3] == 0 and a[-1, -1, 3] == 0
    assert a[..., 3].max() == 255


def test_registered_boxes_same_size(lib):
    one = [("box2x2.dat", "4", at())]
    two = one + [("plate1x1.dat", "1", at(0, -40, 0))]
    box = raster.bounds(two, lib, 30, 25)
    a, box_a = raster.render(one, lib, box=box)
    b, box_b = raster.render(two, lib, box=box)
    assert a.size == b.size
    assert np.array_equal(box_a, box_b)
    assert a.size != raster.render(one, lib)[0].size


def test_new_parts_drawn_last_with_highlight(lib):
    parts = [("box2x2.dat", "4", at()), ("plate1x1.dat", "1", at(60, 0, 0))]
    plain = np.array(raster.render(parts, lib, new={1})[0])
    lit = np.array(raster.render(parts, lib, new={1}, highlight=True)[0])
    red = lambda a: ((a[..., 0] > 240) & (a[..., 1] < 20) & (a[..., 3] > 200)).sum()
    assert red(plain) == 0 and red(lit) > 50


def test_translucent_colour_uses_alpha(lib):
    img, _ = raster.render([("plate1x1.dat", "47", at())], lib, yaw=0, pitch=0)
    a = np.array(img)[..., 3]
    assert 150 < a[a.shape[0] // 2, a.shape[1] // 2] < 220   # two layers of 50% glass


def test_unknown_colour_fails_with_code(lib):
    with pytest.raises(KeyError, match="9999"):
        raster.render([("box2x2.dat", "9999", at())], lib)


def test_direct_colour_code(lib):
    img, _ = raster.render([("box2x2.dat", "0x2FF8000", at())], lib, yaw=0, pitch=0)
    a = np.array(img)
    assert a[..., 3].max() == 255
    centre = a[a.shape[0] // 2, a.shape[1] // 2]
    assert centre[0] > 150 and centre[0] > 1.5 * centre[1] and centre[2] < 40
    assert raster.colour_of({}, "0x2ff8000")["rgb"] == (255, 128, 0)
    with pytest.raises(KeyError):
        raster.colour_of({}, "99")


def test_booklet_highlight_is_thick_at_any_dpi(lib):
    parts = [("box2x2.dat", "4", at()), ("plate1x1.dat", "1", at(60, 0, 0))]
    red = lambda a: ((a[..., 0] > 240) & (a[..., 1] < 20) & (a[..., 3] > 200)).sum()
    for dpi in (150, 300):
        px = dpi / 25.4
        lit = np.array(raster.render(parts, lib, px_ldu=0.5 * px, new={1}, highlight=True,
                                     hi_px=instructions.HIGHLIGHT_MM * px, line_px=instructions.LINE_MM * px)[0])
        ring = red(lit) / px ** 2                                    # mm² of red outline
        assert ring > 0.4 * 2 * (20 * 0.5) * instructions.HIGHLIGHT_MM, dpi    # about the plate's outline x the width


def test_mild_perspective_keeps_centre_and_enlarges_near_parts(lib):
    centre = np.array([5.0, -3.0, 10.0])
    pts = np.array([[5.0, -3.0, 10.0], [25.0, -3.0, -90.0], [25.0, -3.0, 110.0]])
    got = raster.project(pts, (500, centre))
    assert np.allclose(got[0], centre) and np.allclose(got[:, 2], pts[:, 2])           # depth stays
    assert got[1, 0] - 5 > 20 > got[2, 0] - 5                                          # near bigger, far smaller
    assert raster.project(pts, None) is pts
    parts = [("box2x2.dat", "4", at()), ("box2x2.dat", "4", at(0, 0, 200))]
    persp = (600, raster.view(-35, 32) @ np.array([0, 0, 100.0]))
    box = raster.bounds(parts, lib, -35, 32, persp)
    img, used = raster.render(parts, lib, -35, 32, 1.0, box=box, persp=persp)
    assert np.array_equal(used, box) and not np.allclose(box, raster.bounds(parts, lib, -35, 32))
