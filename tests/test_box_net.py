import json
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageColor
from pypdf import PdfReader

import boxkit
import box_net

LANDSCAPE = {"w": 170, "h": 150, "d": 50}
PORTRAIT = {"w": 150, "h": 170, "d": 50}
SIDES = ("front", "back", "left", "right", "top", "bottom")
DPI = 150
MM_TO_PT = 72 / 25.4


def project_of(box: dict) -> dict:
    return {"box": box, "print_dpi": DPI}


def marked_sides(box: dict) -> dict:
    """Every side as a white image with a solid blob of its own colour at the top centre (the 'arrow')."""
    project = project_of(box)
    sides = {}
    for n, side in enumerate(SIDES):
        img = boxkit.canvas(project, side)
        colour = (10 + 40 * n, 200 - 30 * n, 20 * n + 5)
        w, h = img.size
        img.paste(colour, (w // 2 - boxkit.mm(5), boxkit.mm(boxkit.BLEED + 3), w // 2 + boxkit.mm(5), boxkit.mm(boxkit.BLEED + 13)))
        sides[side] = img
    return sides


def colour_of(side: str) -> tuple:
    n = SIDES.index(side)
    return (10 + 40 * n, 200 - 30 * n, 20 * n + 5)


def fold(lay: dict, up_net: dict) -> dict:
    """Fold the net in 3D (x right, y up, z towards the viewer of the front) and return where each side's up points."""
    landscape = lay["ring"][1] == "top"
    ex, ey, n = ((0, 1, 0), (1, 0, 0), (0, 0, 1)) if landscape else ((1, 0, 0), (0, -1, 0), (0, 0, 1))
    ex, ey, n = map(np.array, (ex, ey, n))
    frames = {}
    for name in lay["ring"]:
        frames[name] = (ex, ey, n)
        ex, n = -n, ex
    fex, fey, fn = frames[lay["ring"][0]]
    frames[lay["ends"][0]] = (fex, fn, -fey)
    frames[lay["ends"][1]] = (fex, -fn, fey)
    return {k: up_net[k][0] * frames[k][0] + up_net[k][1] * frames[k][1] for k in frames}


@pytest.mark.parametrize("box", [LANDSCAPE, PORTRAIT])
def test_every_panel_upright_after_fold(box):
    lay = box_net.layout(box)
    img = box_net.artwork(lay, marked_sides(box), DPI)
    pixels = np.array(img)
    up_net = {}
    for side, panel in lay["panels"].items():
        x, y, w, h = (round(v * boxkit.PX_PER_MM) for v in panel["rect"])
        region = pixels[y:y + h, x:x + w]
        ys, xs = np.nonzero((region == colour_of(side)).all(axis=2))
        assert len(ys) > 100, side
        dx, dy = xs.mean() - w / 2, ys.mean() - h / 2
        # the blob sits at the top centre of the upright side, so it lies along 'up' from the middle of the panel
        up_net[side] = (np.sign(dx) if abs(dx) > abs(dy) else 0, np.sign(dy) if abs(dy) >= abs(dx) else 0)
    world = fold(lay, up_net)
    expected = {"front": (0, 1, 0), "back": (0, 1, 0), "left": (0, 1, 0), "right": (0, 1, 0),
                "top": (0, 0, -1), "bottom": (0, 0, 1)}
    for side, up in world.items():
        assert tuple(int(v) for v in up) == expected[side], side


def test_landscape_170x150x50_page_size():
    lay = box_net.layout(LANDSCAPE)
    assert lay["page"] == (12 + 14 + 2 * 150 + 2 * 50 + 12, 2 * (12 + 18 + 50) + 170) == (438, 330)
    assert lay["ends"] == ("left", "right")
    assert lay["ring"] == ("front", "top", "back", "bottom")


def test_portrait_box_ends_are_top_bottom():
    lay = box_net.layout(PORTRAIT)
    assert lay["ends"] == ("top", "bottom")
    assert lay["ring"] == ("front", "right", "back", "left")
    assert lay["page"] == (12 + 14 + 2 * 150 + 2 * 50 + 12, 2 * (12 + 18 + 50) + 170)
    assert all(p["turn"] == 0 for p in lay["panels"].values())


def test_square_box_opens_left_right():
    assert box_net.layout({"w": 150, "h": 150, "d": 50})["ends"] == ("left", "right")


def test_cut_outline_dimensions():
    lay = box_net.layout(LANDSCAPE)
    polygon, creases = box_net.outline(lay, lay["ring"])
    pts = np.array(polygon)
    assert np.ptp(pts[:, 0]) == pytest.approx(14 + 300 + 100 - box_net.SLIM)
    assert np.ptp(pts[:, 1]) == pytest.approx(330 - 2 * 12)
    assert pts[:, 0].min() == 12
    # one vertical crease per ring panel, spanning the ring height
    vertical = [c for c in creases if c[0][0] == c[1][0]]
    assert len(vertical) == 4
    assert all(abs(c[1][1] - c[0][1]) == 170 for c in vertical)


def test_two_panel_piece_has_own_glue_flap():
    lay = box_net.layout(LANDSCAPE)
    polygon, _ = box_net.outline(lay, ("back", "bottom"))
    xs = [p[0] for p in polygon]
    assert min(xs) == lay["x"]["back"] - box_net.GLUE


def test_sra3_split_into_two_pieces():
    lay = box_net.layout(LANDSCAPE)
    assert box_net.split(lay, box_net.SHEETS["SRA3"]) == [("front", "top"), ("back", "bottom")]


def test_whole_net_kept_when_it_fits():
    lay = box_net.layout(LANDSCAPE)
    assert box_net.split(lay, (500, 400)) == [lay["ring"]]


def test_panel_too_big_for_sheet_errors():
    lay = box_net.layout(LANDSCAPE)
    with pytest.raises(SystemExit, match="needs a sheet of at least"):
        box_net.split(lay, (250, 250))


def make_project(tmp_path: Path, box: dict) -> Path:
    (tmp_path / "project.json").write_text(json.dumps(project_of(box)))
    (tmp_path / "art").mkdir()
    for side, img in marked_sides(box).items():
        img.save(tmp_path / "art" / f"{side}.png")
    return tmp_path


def test_main_writes_pdf_at_project_dpi(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    box_net.main([str(tmp_path)])
    reader = PdfReader(tmp_path / "print" / "box.pdf")
    assert len(reader.pages) == 2
    page = reader.pages[0]
    assert float(page.mediabox.width) == pytest.approx(438 * MM_TO_PT, abs=0.5)
    assert float(page.mediabox.height) == pytest.approx(330 * MM_TO_PT, abs=0.5)
    assert page.images[0].image.size == (round(438 * DPI / 25.4), round(330 * DPI / 25.4))
    assert (tmp_path / "print" / "box_preview.png").is_file()


def test_main_sheet_writes_parts(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    box_net.main([str(tmp_path), "--sheet", "SRA3"])
    parts = PdfReader(tmp_path / "print" / "box_SRA3_parts.pdf")
    assert len(parts.pages) == 4          # two pieces, art then lines
    assert float(parts.pages[0].mediabox.width) == pytest.approx(238 * MM_TO_PT, abs=0.5)


def test_main_rejects_wrong_art_size(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    Image.new("RGB", (100, 100)).save(tmp_path / "art" / "front.png")
    with pytest.raises(SystemExit, match="front"):
        box_net.main([str(tmp_path)])


def solid_sides(box: dict) -> dict:
    return {side: Image.new("RGB", boxkit.canvas(project_of(box), side).size, colour_of(side)) for side in SIDES}


def test_split_piece_raster_bleed_and_blanks():
    lay = box_net.layout(LANDSCAPE)
    piece = ("front", "top")
    pix = np.array(box_net.artwork(lay, solid_sides(LANDSCAPE), DPI, piece))
    left = box_net.extent(lay, piece)[0]

    def at(x_mm: float, y_mm: float) -> tuple:
        return tuple(pix[round(y_mm * boxkit.PX_PER_MM), round((x_mm - left) * boxkit.PX_PER_MM)])

    mid = (lay["y0"] + lay["y1"]) / 2
    cut = lay["x"]["top"] + lay["widths"]["top"]
    assert at(cut - 5, mid) == colour_of("top")
    assert at(cut + 1.5, mid) == colour_of("top")           # bleed beyond the cut is the piece's own art
    assert at(cut + 5, mid) == (255, 255, 255)              # the neighbouring panel is not painted
    assert at(lay["x"]["front"] - box_net.GLUE / 2, mid) == (255, 255, 255)     # bare paper for glue
    assert at(1, mid) == (255, 255, 255)
    assert at(lay["x"]["front"] + 5, mid) == colour_of("front")


def test_second_piece_has_no_neighbour_art():
    lay = box_net.layout(LANDSCAPE)
    piece = ("back", "bottom")
    pix = np.array(box_net.artwork(lay, solid_sides(LANDSCAPE), DPI, piece))
    colours = {tuple(c) for c in pix.reshape(-1, 3)[::97]}
    assert colour_of("top") not in colours and colour_of("front") not in colours
    assert colour_of("back") in colours and colour_of("bottom") in colours


def test_main_sheet_that_fits_writes_no_parts(tmp_path, capsys):
    make_project(tmp_path, {"w": 120, "h": 100, "d": 30})
    box_net.main([str(tmp_path), "--sheet", "SRA3"])
    assert "The whole net fits SRA3" in capsys.readouterr().out
    assert not list((tmp_path / "print").glob("*parts*"))


def mm_box(box) -> tuple:
    """A pypdf rectangle as (left, bottom, right, top) in mm, PDF coordinates (origin bottom-left)."""
    return tuple(float(v) / MM_TO_PT for v in (box.left, box.bottom, box.right, box.top))


def test_trim_and_bleed_boxes(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    box_net.main([str(tmp_path)])
    reader = PdfReader(tmp_path / "print" / "box.pdf")
    trim = (12, 330 - 318, 425.5, 330 - 12)
    for page in reader.pages:
        assert mm_box(page.mediabox) == pytest.approx((0, 0, 438, 330), abs=0.05)
        assert mm_box(page.trimbox) == pytest.approx(trim, abs=0.05)
        bleed = (trim[0] - 3, trim[1] - 3, trim[2] + 3, trim[3] + 3)
        assert mm_box(page.bleedbox) == pytest.approx(bleed, abs=0.05)


def test_crop_marks_outside_bleed():
    x0, y0, x1, y1 = trim = (12, 12, 425.5, 318)
    b = box_net.BLEED
    marks = box_net.crop_marks(trim)
    assert len(marks) == 8
    for (xa, ya), (xb, yb) in marks:
        assert np.hypot(xb - xa, yb - ya) == pytest.approx(6)
        assert all(0 <= x <= 438 and 0 <= y <= 330 for x, y in ((xa, ya), (xb, yb)))
        # a straight segment lies outside the bleed rectangle when both ends sit beyond the same edge of it
        assert (max(xa, xb) < x0 - b or min(xa, xb) > x1 + b or max(ya, yb) < y0 - b or min(ya, yb) > y1 + b)


OLD_OUTLINE = [(26, 80), (26.5, 79), (26.5, 30), (27.5, 29), (29.5, 18), (35.5, 12), (166.5, 12), (172.5, 18),
               (174.5, 29), (175.5, 30), (175.5, 79), (176, 80), (176, 80), (177, 79), (178, 52), (184, 44), (218, 44),
               (224, 52), (225, 79), (226, 80), (226, 80), (376, 80), (376, 80), (377, 79), (378, 52), (384, 44),
               (417.5, 44), (423.5, 52), (424.5, 79), (425.5, 80), (425.5, 250), (424.5, 251), (423.5, 278),
               (417.5, 286), (384, 286), (378, 278), (377, 251), (376, 250), (376, 250), (226, 250), (226, 250),
               (225, 251), (224, 278), (218, 286), (184, 286), (178, 278), (177, 251), (176, 250), (176, 250),
               (175.5, 251), (175.5, 300), (174.5, 301), (172.5, 312), (166.5, 318), (35.5, 318), (29.5, 312),
               (27.5, 301), (26.5, 300), (26.5, 251), (26, 250), (12, 242), (12, 88)]


def flat(points) -> list:
    """pytest.approx takes flat sequences only (pytest 9 rejects nested ones)."""
    return [v for point in points for v in point]


def test_nets_matches_old_outline():
    pieces = box_net.nets(project_of(LANDSCAPE), None)
    assert len(pieces) == 1
    piece = pieces[0]
    assert len(piece["cut"]) == len(OLD_OUTLINE)
    assert flat(piece["cut"]) == pytest.approx(flat(OLD_OUTLINE))
    assert piece["page"] == (438, 330)
    assert piece["trim"] == pytest.approx((12, 12, 425.5, 318))
    assert piece["perfs"] == []
    assert len(piece["creases"]) == 12
    assert {p["side"] for p in piece["panels"]} == set(SIDES)


def test_split_pieces_have_own_trim(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    box_net.main([str(tmp_path), "--sheet", "SRA3"])
    parts = PdfReader(tmp_path / "print" / "box_SRA3_parts.pdf")
    sizes = []
    for page in parts.pages:
        x0, y0, x1, y1 = mm_box(page.trimbox)
        sizes.append((round(x1 - x0, 2), round(y1 - y0, 2)))
    assert sizes == [(213.5, 306), (213.5, 242)] * 2       # art pages, then line pages


def test_old_project_defaults(tmp_path):
    old = {"version": "0.1.0", "box": LANDSCAPE, "print_dpi": DPI}
    explicit = {**old, "box": {**LANDSCAPE, "style": "end_flaps"}, "print": {"perforation": None}}
    assert box_net.nets(old, None) == box_net.nets(explicit, None)
    make_project(tmp_path, LANDSCAPE)
    box_net.main([str(tmp_path)])
    assert len(PdfReader(tmp_path / "print" / "box.pdf").pages) == 2


def test_bad_style_rejected():
    bad = {"box": {**LANDSCAPE, "style": "flip"}, "print_dpi": DPI}
    with pytest.raises(SystemExit, match="end_flaps.*push_tab.*lid_base"):
        box_net.nets(bad, None)


def lid_base(box: dict) -> dict:
    return {"box": {**box, "style": "lid_base"}, "print_dpi": DPI, "theme": {"band": "#2e8b57"}}


def on_outline(point: tuple, polygon: list) -> bool:
    p = np.array(point, float)
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        a, b = np.array(a, float), np.array(b, float)
        t = np.clip(np.dot(p - a, b - a) / max(np.dot(b - a, b - a), 1e-12), 0, 1)
        if np.linalg.norm(a + t * (b - a) - p) < 1e-6:
            return True
    return False


def simple_closed(polygon: list) -> bool:
    """At least three distinct corners, no zero-length edge, and no two non-neighbouring edges cross or touch."""
    pts = [np.array(p, float) for p in polygon]
    n = len(pts)
    edges = [(pts[i], pts[(i + 1) % n]) for i in range(n)]
    if n < 3 or any(np.linalg.norm(b - a) < 1e-9 for a, b in edges):
        return False

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            (a, b), (c, d) = edges[i], edges[j]
            d1, d2, d3, d4 = cross(c, d, a), cross(c, d, b), cross(a, b, c), cross(a, b, d)
            if abs(d1) < 1e-9 and abs(d2) < 1e-9:       # collinear: they meet when their extents overlap
                lo, hi = np.maximum(np.minimum(a, b), np.minimum(c, d)), np.minimum(np.maximum(a, b), np.maximum(c, d))
                if (lo <= hi + 1e-9).all():
                    return False
            elif d1 * d2 <= 0 and d3 * d4 <= 0:
                return False
    return True


def panel(piece: dict, side: str) -> dict:
    return next(p for p in piece["panels"] if p["side"] == side)


@pytest.mark.parametrize("box", [LANDSCAPE, PORTRAIT])
def test_lid_base_sizes(box):
    lid, base = box_net.nets(lid_base(box), None)
    assert (lid["name"], base["name"]) == ("lid", "base")
    w, h, d = box["w"], box["h"], box["d"]
    a, c = box_net.ALLOWANCE, box_net.CALIPER
    long_shrink, short_shrink = 2 * (a + 2 * c), 2 * (a + c)     # the long axis also has the lid's corner flaps
    shrink_w, shrink_h = (long_shrink, short_shrink) if w >= h else (short_shrink, long_shrink)
    assert panel(lid, "front")["rect"][2:] == pytest.approx((w, h))
    assert panel(base, "back")["rect"][2:] == pytest.approx((w - shrink_w, h - shrink_h))
    assert (long_shrink, short_shrink) == pytest.approx((3.6, 2.8))
    walls = {p["side"]: p["rect"][2:] for p in lid["panels"] if p["side"] != "front"}
    expected = {"top": (w, d), "bottom": (w, d), "left": (d, h), "right": (d, h)}
    assert walls.keys() == expected.keys()
    assert flat(walls[k] for k in sorted(walls)) == pytest.approx(flat(expected[k] for k in sorted(expected)))
    base_walls = sorted(tuple(p["rect"][2:]) for p in base["panels"] if p["side"] == "plain")
    assert min(min(r) for r in base_walls) == pytest.approx(d - box_net.CALIPER) == pytest.approx(49.6)
    for piece in (lid, base):
        assert simple_closed(piece["cut"]), piece["name"]
        for a, b in piece["creases"]:
            assert on_outline(a, piece["cut"]) and on_outline(b, piece["cut"]), (piece["name"], a, b)
        xs, ys = zip(*piece["cut"])
        assert piece["trim"] == pytest.approx((min(xs), min(ys), max(xs), max(ys)))
        assert all(0 < x < piece["page"][0] and 0 < y < piece["page"][1] for x, y in piece["cut"])
        assert piece["perfs"] == [] and piece["labels"] == []
        assert len(piece["flaps"]) == 4
        long_walls = [p for p in piece["panels"] if p.get("hinge") and max(p["rect"][2:]) == pytest.approx(max(w, h) - (
            0 if piece is lid else long_shrink))]
        assert {f["wall"] for f in piece["flaps"]} == {piece["panels"].index(p) for p in long_walls}
        for flap in piece["flaps"]:
            wall = piece["panels"][flap["wall"]]
            assert min(wall["rect"][2:]) - 1 - 1e-9 <= max(abs(np.subtract(*flap["hinge"]))) < min(wall["rect"][2:])
            assert all(on_outline(p, piece["cut"]) for p in flap["polygon"] if not any(
                np.allclose(p, q) for q in flap["hinge"]))


@pytest.mark.parametrize("box", [LANDSCAPE, PORTRAIT, {"w": 160, "h": 160, "d": 50}])
def test_lid_base_clearance_is_the_allowance_on_both_axes(box):
    """Inside the lid: one board per side, plus one more at each end of the axis whose short walls get the long
    walls' corner flaps folded inside them. The base's outside leaves ALLOWANCE per side to that on both axes."""
    lid, base = box_net.nets(lid_base(box), None)
    c = box_net.CALIPER
    lid_w, lid_h = panel(lid, "front")["rect"][2:]
    flapped_x = any(lid["panels"][f["wall"]]["rect"][2] > lid["panels"][f["wall"]]["rect"][3] for f in lid["flaps"])
    inside = (lid_w - (4 if flapped_x else 2) * c, lid_h - (2 if flapped_x else 4) * c)
    base_w, base_h = panel(base, "back")["rect"][2:]
    assert ((inside[0] - base_w) / 2, (inside[1] - base_h) / 2) == pytest.approx((box_net.ALLOWANCE,) * 2)


def test_lid_base_art_mapping():
    lid, base = box_net.nets(lid_base(LANDSCAPE), None)
    assert sorted(p["side"] for p in lid["panels"]) == sorted(["front", "top", "bottom", "left", "right"])
    assert sorted(p["side"] for p in base["panels"]) == ["back", "plain", "plain", "plain", "plain"]
    assert all(p["fill"] == "#2e8b57" for p in base["panels"] if p["side"] == "plain")
    plain = box_net.nets({"box": {**LANDSCAPE, "style": "lid_base"}}, None)[1]
    assert all(p["fill"] == "white" for p in plain["panels"] if p["side"] == "plain")
    for piece, centre in ((lid, "front"), (base, "back")):      # every wall hangs on the centre panel by a crease
        x, y, w, h = panel(piece, centre)["rect"]
        corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        for wall in piece["panels"]:
            if wall["side"] == centre:
                assert "hinge" not in wall
                continue
            a, b = wall["hinge"]
            assert any(np.allclose(a, c) for c in corners) and any(np.allclose(b, c) for c in corners)
            assert any(np.allclose(sorted((a, b)), sorted(crease)) for crease in piece["creases"])


def fold_lid(piece: dict, up_net: dict) -> dict:
    """World 'up' of every lid panel after folding: the front lies face up (page x -> world x, page y -> world -y),
    each wall folds away from the viewer about its hinge, so the page direction away from the front -> world -z."""
    x, y, w, h = panel(piece, "front")["rect"]
    world = {}
    for side, (ux, uy) in up_net.items():
        px, py, pw, ph = panel(piece, side)["rect"]
        ex, ey = np.array((1, 0, 0)), np.array((0, -1, 0))      # world image of page +x and page +y
        if py + ph <= y:
            ey = np.array((0, 0, 1))        # wall above: page -y goes away from the front -> -z
        elif py >= y + h:
            ey = np.array((0, 0, -1))
        elif px + pw <= x:
            ex = np.array((0, 0, 1))
        elif px >= x + w:
            ex = np.array((0, 0, -1))
        world[side] = ux * ex + uy * ey
    return world


@pytest.mark.parametrize("box", [LANDSCAPE, PORTRAIT])
def test_lid_art_upright_after_fold(box):
    """The closed lid shows the art exactly like the other styles (same world 'up' per side as the end-flap box)."""
    lid, base = box_net.nets(lid_base(box), None)
    pixels = np.array(box_net.artwork_of(lid_base(box), lid, marked_sides(box), DPI))
    up_net = {}
    for p in lid["panels"]:
        x, y, w, h = (round(v * boxkit.PX_PER_MM) for v in p["rect"])
        region = pixels[y:y + h, x:x + w]
        ys, xs = np.nonzero((region == colour_of(p["side"])).all(axis=2))
        assert len(ys) > 100, p["side"]
        dx, dy = xs.mean() - w / 2, ys.mean() - h / 2
        up_net[p["side"]] = (np.sign(dx) if abs(dx) > abs(dy) else 0, np.sign(dy) if abs(dy) >= abs(dx) else 0)
    expected = {"front": (0, 1, 0), "left": (0, 1, 0), "right": (0, 1, 0), "top": (0, 0, -1), "bottom": (0, 0, 1)}
    assert {k: tuple(int(v) for v in u) for k, u in fold_lid(lid, up_net).items()} == expected
    art = np.array(box_net.artwork_of(lid_base(box), base, marked_sides(box), DPI))
    x, y, w, h = (round(v * boxkit.PX_PER_MM) for v in panel(base, "back")["rect"])
    assert ((art[y:y + h, x:x + w] == colour_of("back")).all(axis=2)).sum() > 100
    wx, wy, ww, wh = (round(v * boxkit.PX_PER_MM) for v in next(p for p in base["panels"] if p["side"] == "plain")["rect"])
    assert tuple(art[wy + wh // 2, wx + ww // 2]) == (0x2e, 0x8b, 0x57)


def test_lid_base_sheet():
    pieces = box_net.nets(lid_base(LANDSCAPE), box_net.SHEETS["SRA3"])
    assert [p["name"] for p in pieces] == ["lid", "base"]
    with pytest.raises(SystemExit, match="too big for this sheet"):
        box_net.nets(lid_base({"w": 300, "h": 250, "d": 60}), box_net.SHEETS["SRA3"])


def test_lid_base_flaps_must_fit_the_short_walls():
    with pytest.raises(SystemExit, match="lid_base"):
        box_net.nets(lid_base({"w": 170, "h": 60, "d": 50}), None)
    assert box_net.nets(lid_base({"w": 170, "h": 100, "d": 50}), None)


def test_lid_base_main_writes_two_pieces(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    data = json.loads((tmp_path / "project.json").read_text())
    data["box"]["style"] = "lid_base"
    (tmp_path / "project.json").write_text(json.dumps(data))
    box_net.main([str(tmp_path), "--sheet", "SRA3"])
    reader = PdfReader(tmp_path / "print" / "box.pdf")
    lid, base = box_net.nets(data, None)
    assert len(reader.pages) == 4
    for page, piece in zip(reader.pages, [lid, base] * 2):
        assert mm_box(page.mediabox)[2:] == pytest.approx(piece["page"], abs=0.05)
        x0, y0, x1, y1 = piece["trim"]
        assert mm_box(page.trimbox) == pytest.approx((x0, piece["page"][1] - y1, x1, piece["page"][1] - y0), abs=0.05)
    assert not list((tmp_path / "print").glob("*parts*"))


@pytest.mark.parametrize("box", [LANDSCAPE, PORTRAIT])
def test_push_tab_perforation_inside_lids(box):
    piece = box_net.nets({"box": {**box, "style": "push_tab"}}, None)[0]
    assert len(piece["perfs"]) == 2
    ends = box_net.layout(box)["ends"]
    lids = [p["rect"] for p in piece["panels"] if p["side"] in ends]
    assert len(lids) == 2
    for line in piece["perfs"]:
        x, y, w, h = next(r for r in lids if r[1] - 1e-6 <= line[len(line) // 2][1] <= r[1] + r[3] + 1e-6)
        assert all(x - 1e-6 <= px <= x + w + 1e-6 and y - 1e-6 <= py <= y + h + 1e-6 for px, py in line)
        (xa, ya), (xb, yb) = line[0], line[-1]
        free = y if abs(ya - y) < 1e-6 else y + h
        assert ya == pytest.approx(free) and yb == pytest.approx(free)
        assert abs(xb - xa) == pytest.approx(box_net.PUSH_TAB)
        assert (xa + xb) / 2 == pytest.approx(x + w / 2)
        assert all(np.hypot(bx - ax, by - ay) <= 2 for (ax, ay), (bx, by) in zip(line, line[1:]))
        assert max(abs(py - free) for _, py in line) == pytest.approx(box_net.PUSH_TAB / 2, abs=0.1)
    assert box_net.nets({"box": {**box, "style": "end_flaps"}}, None)[0]["perfs"] == []


def test_push_tab_pdf_legend(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    data = json.loads((tmp_path / "project.json").read_text())
    data["box"]["style"] = "push_tab"
    (tmp_path / "project.json").write_text(json.dumps(data))
    box_net.main([str(tmp_path)])
    assert len(PdfReader(tmp_path / "print" / "box.pdf").pages) == 2


@pytest.mark.parametrize("box", [{"w": 170, "h": 150, "d": 11}, {"w": 170, "h": 23, "d": 50}])
def test_push_tab_too_small_lid_rejected(box):
    with pytest.raises(SystemExit, match="push_tab needs end lids at least 24 mm wide and 12 mm deep"):
        box_net.nets({"box": {**box, "style": "push_tab"}}, None)
    assert box_net.nets({"box": {**box, "style": "end_flaps"}}, None)
    assert box_net.nets({"box": {"w": 170, "h": 24, "d": 12, "style": "push_tab"}}, None)


STYLES = ("end_flaps", "push_tab", "lid_base")
FIXTURES = Path(__file__).parent / "fixtures"
FACE_UP = {"front": (0, 1, 0), "back": (0, 1, 0), "left": (0, 1, 0), "right": (0, 1, 0), "top": (0, 0, -1),
           "bottom": (0, 0, 1)}
OUTWARD = {"front": (0, 0, 1), "back": (0, 0, -1), "left": (-1, 0, 0), "right": (1, 0, 0), "top": (0, 1, 0),
           "bottom": (0, -1, 0)}


def hinge_rotation(hinge: list, degrees: float) -> np.ndarray:
    """4x4 rotation by `degrees` (right hand) about the axis from hinge[0] to hinge[1], in the flat net frame:
    x = page x, y = page y (down), z = x cross y (into the page, away from the printed side)."""
    a, b = (np.array([*p, 0.0]) for p in hinge)
    u = (b - a) / np.linalg.norm(b - a)
    t = np.radians(degrees)
    k = np.array([[0, -u[2], u[1]], [u[2], 0, -u[0]], [-u[1], u[0], 0]])
    r = np.eye(3) + np.sin(t) * k + (1 - np.cos(t)) * k @ k
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = r, a - r @ a
    return m


def fold_closed(geo: dict) -> dict:
    """World matrix (net frame -> box frame) of every panel: placement @ parent's fold @ own hinge rotation."""
    out = {}
    for piece in geo["pieces"]:
        local = {}
        for p in piece["panels"]:       # parents come first
            local[p["id"]] = np.eye(4) if p["parent"] is None else (
                local[p["parent"]] @ hinge_rotation(p["hinge"], p["closed_angle"]))
        place = np.array(piece["placement"])
        out[piece["name"]] = {k: place @ m for k, m in local.items()}
    return out


def centre_of(rect: list) -> np.ndarray:
    x, y, w, h = rect
    return np.array([x + w / 2, y + h / 2, 0, 1])


def expected_centres(box: dict, style: str) -> dict:
    """Where the centre of every visible panel ends up on the closed box (x right, y up, z towards the front)."""
    a, b, c = box["w"] / 2, box["h"] / 2, box["d"] / 2
    faces = {"front": (0, 0, c), "back": (0, 0, -c), "left": (-a, 0, 0), "right": (a, 0, 0), "top": (0, b, 0),
             "bottom": (0, -b, 0)}
    if style != "lid_base":
        return {"net": faces}
    bw, bh, bd = (v / 2 for v in box_net.box_lid_base.base_size(box))
    base = {"back": (0, 0, -c), "wall_top": (0, bh, -c + bd), "wall_bottom": (0, -bh, -c + bd),
            "wall_left": (-bw, 0, -c + bd), "wall_right": (bw, 0, -c + bd)}
    return {"lid": {k: v for k, v in faces.items() if k != "back"}, "base": base}


def art_up(turn: float) -> np.ndarray:
    """Page direction of the art's 'up' after PIL rotate(turn) (counter-clockwise on screen; page y points down)."""
    t = np.radians(turn)
    return np.array([-np.sin(t), -np.cos(t), 0])


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("box", [LANDSCAPE, PORTRAIT])
def test_geometry_folds_closed(style, box):
    project = project_of(box)
    geo = json.loads(json.dumps(box_net.geometry(project, style)))
    assert geo["style"] == style
    pieces = box_net.nets({**project, "box": {**box, "style": style}}, None)
    assert [p["name"] for p in geo["pieces"]] == [p["name"] for p in pieces]
    world = fold_closed(geo)
    expected = expected_centres(box, style)
    a, b, c = box["w"] / 2, box["h"] / 2, box["d"] / 2
    for piece, net in zip(geo["pieces"], pieces):
        assert piece["texture"] == f"{style}_{piece['name']}.jpg"
        assert piece["page"] == pytest.approx(net["page"])
        ids = [p["id"] for p in piece["panels"]]
        assert len(set(ids)) == len(ids)
        assert [p["parent"] for p in piece["panels"]].count(None) == 1 and piece["panels"][0]["parent"] is None
        assert piece["panels"][0]["kind"] == "face"
        for n, p in enumerate(piece["panels"]):
            assert p["kind"] in ("face", "wall", "lid", "tuck", "dust", "glue", "flap")
            assert (p["hinge"] is None) == (p["parent"] is None)
            if p["parent"] is not None:
                assert p["parent"] in ids[:n] and p["closed_angle"] == 90
        turns = {q["side"]: q["turn"] for q in net["panels"] if q["side"] != "plain"}
        assert set(expected[piece["name"]]) <= set(ids)
        for p in piece["panels"]:
            m = world[piece["name"]][p["id"]]
            x, y, w, h = p["rect"]
            for corner in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)):      # nothing sticks out of the box
                q = m @ np.array([*corner, 0, 1])
                assert (np.abs(q[:3]) <= np.array([a, b, c]) + 0.5).all(), (piece["name"], p["id"], q)
            if p["id"] not in expected[piece["name"]]:
                continue
            want = np.array(expected[piece["name"]][p["id"]])
            assert (m @ centre_of(p["rect"]))[:3] == pytest.approx(want, abs=0.5), (piece["name"], p["id"])
            outward = m[:3, :3] @ np.array([0, 0, -1])      # the printed side faces away from the box
            assert outward == pytest.approx(OUTWARD[p["id"].removeprefix("wall_")], abs=1e-9), (piece["name"], p["id"])
            if p["id"] in turns:
                assert m[:3, :3] @ art_up(turns[p["id"]]) == pytest.approx(FACE_UP[p["id"]], abs=1e-9), p["id"]
    lift = geo["assembled"]["lid_offset"]
    if style == "lid_base":
        assert lift[:2] == [0, 0] and lift[2] > box["d"]
    else:
        assert lift is None


def test_geometry_shows_the_real_art_with_the_logo(tmp_path):
    """The studio runs on the user's own machine: its 3D box shows the print art (logo included), never the logo-free
    _preview art, which is for what is shared."""
    make_project(tmp_path, LANDSCAPE)
    data = json.loads((tmp_path / "project.json").read_text())
    for side, img in solid_sides(LANDSCAPE).items():
        img.save(tmp_path / "art" / f"{side}.png")
        Image.new("RGB", img.size, (0, 0, 255)).save(tmp_path / "art" / f"{side}_preview.png")
    for logo in ("my_mark.png", None):
        data["logo"] = logo
        (tmp_path / "project.json").write_text(json.dumps(data))
        for flags in (["--geometry"], ["--draft"]):
            box_net.main([str(tmp_path), *flags])
            for style in STYLES:
                geo = json.loads((tmp_path / "studio" / "box" / f"{style}.json").read_text())
                for piece in geo["pieces"]:
                    tex = Image.open(tmp_path / "studio" / "box" / piece["texture"]).convert("RGB")
                    root = piece["panels"][0]
                    x, y, w, h = root["rect"]
                    sx, sy = tex.width / piece["page"][0], tex.height / piece["page"][1]
                    pixel = tex.getpixel((round((x + w / 2) * sx), round((y + h / 2) * sy)))
                    assert np.abs(np.subtract(pixel, colour_of(root["id"]))).max() < 12, (style, logo, flags, pixel)


def textures(out: Path) -> dict:
    """{style: [texture file names]} as the geometry JSONs name them."""
    return {path.stem: [p["texture"] for p in json.loads(path.read_text())["pieces"]] for path in out.glob("*.json")}


def test_geometry_texture_size(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    box_net.main([str(tmp_path), "--geometry"])
    out = tmp_path / "studio" / "box"
    for style in STYLES:
        geo = json.loads((out / f"{style}.json").read_text())
        plain = json.loads(json.dumps(box_net.geometry(json.loads((tmp_path / "project.json").read_text()), style)))
        for piece, want in zip(geo["pieces"], plain["pieces"]):
            path = out / piece["texture"]
            assert path.name.startswith(want["texture"].removesuffix(".jpg") + "-")
            tex = Image.open(path)
            assert tex.format == "JPEG" and max(tex.size) <= 2048 and path.stat().st_size < 600_000
            assert tex.width / tex.height == pytest.approx(piece["page"][0] / piece["page"][1], rel=0.01)
            piece["texture"] = want["texture"]
        assert geo == plain
    assert max(Image.open(next(out.glob("end_flaps_net-*.jpg"))).size) == 2048   # 438 mm at 150 dpi is larger, so shrunk
    named = textures(out)
    assert sorted(p.name for p in out.iterdir()) == sorted(["end_flaps.json", "push_tab.json", "lid_base.json",
                                                            *(name for names in named.values() for name in names)])
    assert [len(named[s]) for s in STYLES] == [1, 1, 2]


def test_redrawn_box_gets_new_texture_names_and_old_ones_go(tmp_path):
    """The open studio page loads textures by name: a redrawn side must give the pieces that show it new names (their
    content hash), unchanged pieces keep theirs, and nothing stale is left behind."""
    make_project(tmp_path, LANDSCAPE)
    out = tmp_path / "studio" / "box"
    box_net.main([str(tmp_path), "--geometry"])
    before = textures(out)
    box_net.main([str(tmp_path), "--geometry"])
    assert textures(out) == before                           # same art: same names, nothing rewritten
    Image.new("RGB", Image.open(tmp_path / "art" / "front.png").size, (250, 10, 10)).save(tmp_path / "art" / "front.png")
    box_net.main([str(tmp_path), "--geometry"])
    after = textures(out)
    assert after["end_flaps"] != before["end_flaps"] and after["push_tab"] != before["push_tab"]
    assert after["lid_base"][0] != before["lid_base"][0]      # the lid carries the front
    assert sorted(p.name for p in out.glob("*.jpg")) == sorted(n for names in after.values() for n in names)
    assert not list(out.glob(".*"))                           # no temporary files left


@pytest.mark.parametrize("style", STYLES)
def test_geometry_cut_and_perforations(style):
    """Every piece carries its cut outline (the viewer masks the panel rects with it) and, for push_tab, one
    perforation half circle inside each end lid."""
    project = project_of(LANDSCAPE)
    styled = {**project, "box": {**project["box"], "style": style}}
    geo = json.loads(json.dumps(box_net.geometry(project, style)))
    for piece, net in zip(geo["pieces"], box_net.nets(styled, None)):
        assert np.array(piece["cut"]) == pytest.approx(np.array(net["cut"]), abs=1e-3) and len(piece["cut"]) > 4
        lids = [p["rect"] for p in piece["panels"] if p["kind"] == "lid"]
        if style != "push_tab":
            assert piece["perfs"] == []
            continue
        assert len(piece["perfs"]) == len(lids) == 2
        for line, (x, y, w, h) in zip(piece["perfs"], lids):
            assert all(x - 1e-6 <= px <= x + w + 1e-6 and y - 1e-6 <= py <= y + h + 1e-6 for px, py in line)


def test_geometry_skips_styles_the_box_cannot_have(tmp_path, capsys):
    box = {"w": 170, "h": 150, "d": 11}         # lids too shallow for the push-tab half circle
    make_project(tmp_path, box)
    out = tmp_path / "studio" / "box"
    out.mkdir(parents=True)
    (out / "push_tab.json").write_text("{}")    # stale, from an earlier box size
    box_net.main([str(tmp_path), "--geometry"])
    assert sorted(p.name for p in out.glob("*.json")) == ["end_flaps.json", "lid_base.json"]
    assert "no push_tab" in capsys.readouterr().out


def fixture_geometry(style: str) -> tuple[dict, dict]:
    """The geometry of the fixture project and the closed-fold centre of every panel (box frame, mm), the pair the
    viewer's JS fold is checked against."""
    geo = json.loads(json.dumps(box_net.geometry(project_of(LANDSCAPE), style)))
    world = fold_closed(geo)
    centres = {piece["name"]: {p["id"]: [round(float(v), 4) for v in (world[piece["name"]][p["id"]] @ centre_of(p["rect"]))[:3]]
                               for p in piece["panels"]} for piece in geo["pieces"]}
    return geo, centres


@pytest.mark.parametrize("style", STYLES)
def test_geometry_fixture_up_to_date(style):
    """The committed fixtures (copied by the viewer's tests) match today's geometry. After a deliberate change,
    regenerate them: UPDATE_FIXTURES=1 python -m pytest tests/test_box_net.py -k fixture_up_to_date"""
    geo, centres = fixture_geometry(style)
    paths = FIXTURES / f"box_geometry_{style}.json", FIXTURES / f"box_geometry_{style}_centres.json"
    if os.environ.get("UPDATE_FIXTURES"):
        for path, data in zip(paths, (geo, centres)):
            path.write_text(json.dumps(data, indent=1) + "\n")
    assert json.loads(paths[0].read_text()) == geo
    saved = json.loads(paths[1].read_text())
    assert saved.keys() == centres.keys()
    for name in saved:
        assert saved[name].keys() == centres[name].keys()
        for k in saved[name]:
            assert saved[name][k] == pytest.approx(centres[name][k], abs=1e-3)


def panel_centre_pixel(project_dir: Path, style: str, side: str) -> tuple:
    """The colour at the centre of `side`'s panel in the studio texture of `style` (one-piece styles)."""
    geo = json.loads((project_dir / "studio" / "box" / f"{style}.json").read_text())
    piece = geo["pieces"][0]
    tex = Image.open(project_dir / "studio" / "box" / piece["texture"]).convert("RGB")
    x, y, w, h = next(p["rect"] for p in piece["panels"] if p["id"] == side)
    sx, sy = tex.width / piece["page"][0], tex.height / piece["page"][1]
    return tex.getpixel((round((x + w / 4) * sx), round((y + h / 4) * sy)))


def test_draft_without_any_art_shows_blank_sides(tmp_path, capsys, monkeypatch):
    published = []
    monkeypatch.setattr(box_net.studio_data, "publish", lambda project, tab, content: published.append((tab, content)))
    (tmp_path / "project.json").write_text(json.dumps(project_of(LANDSCAPE)))
    assert box_net.main([str(tmp_path), "--draft"]) == 0
    assert not (tmp_path / "print").exists()           # no print files in a draft
    assert sorted(p.name for p in (tmp_path / "studio" / "box").glob("*.json")) == \
        ["end_flaps.json", "lid_base.json", "push_tab.json"]
    [(tab, content)] = published
    assert tab == "box" and content["missing"] == list(SIDES) and content["draft"] is True
    assert content["size"] == [170, 150, 50] and set(content["styles"]) == set(STYLES)
    pixel = panel_centre_pixel(tmp_path, "end_flaps", "front")
    assert np.abs(np.subtract(pixel, ImageColor.getrgb(box_net.DRAFT_FILL))).max() < 12
    assert "no art yet for front, back" in capsys.readouterr().out


def test_draft_mixes_art_and_blanks_and_scales_wrong_sizes(tmp_path, capsys, monkeypatch):
    published = []
    monkeypatch.setattr(box_net.studio_data, "publish", lambda project, tab, content: published.append(content))
    make_project(tmp_path, LANDSCAPE)
    for side, img in solid_sides(LANDSCAPE).items():
        img.save(tmp_path / "art" / f"{side}.png")
    (tmp_path / "art" / "left.png").unlink()
    (tmp_path / "art" / "top.png").unlink()
    Image.new("RGB", (300, 200), colour_of("front")).save(tmp_path / "art" / "front.png")     # wrong size
    assert box_net.main([str(tmp_path), "--draft"]) == 0
    assert published[0]["missing"] == ["left", "top"]
    assert "front.png is 300x200 px" in capsys.readouterr().out
    assert np.abs(np.subtract(panel_centre_pixel(tmp_path, "end_flaps", "front"), colour_of("front"))).max() < 12
    assert np.abs(np.subtract(panel_centre_pixel(tmp_path, "end_flaps", "back"), colour_of("back"))).max() < 12
    assert not (tmp_path / "print").exists()


def test_draft_refuses_print_options(tmp_path):
    (tmp_path / "project.json").write_text(json.dumps(project_of(LANDSCAPE)))
    with pytest.raises(SystemExit, match="--draft writes only"):
        box_net.main([str(tmp_path), "--draft", "--sheet", "SRA3"])


def test_full_geometry_lists_no_missing_sides(tmp_path, monkeypatch):
    published = []
    monkeypatch.setattr(box_net.studio_data, "publish", lambda project, tab, content: published.append(content))
    make_project(tmp_path, LANDSCAPE)
    box_net.main([str(tmp_path), "--geometry"])
    assert published[-1]["missing"] == [] and published[-1]["draft"] is False
