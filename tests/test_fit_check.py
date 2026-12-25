import json

import numpy as np
import pytest

import box_net
import fit_check
import instructions
from legoset.ldraw import Library

BOX = {"w": 170, "h": 150, "d": 50}
BOOKLET = {"w": 156, "h": 141, "pages": 24}


def make_lib(tmp_path, sizes_mm):
    parts = tmp_path / "parts"
    parts.mkdir(exist_ok=True)
    for name, size in sizes_mm.items():
        x, y, z = (v / 0.4 for v in size)
        (parts / name).write_text(f"0 {name}\n3 16 0 0 0 {x} {y} 0 {x} {y} {z}\n")
    return Library([tmp_path])


def place(part, path=("main.ldr",)):
    return (part, "4", np.eye(4), path)


def test_booklet_size_170x150():
    assert fit_check.booklet_size(170, 150) == (156, 141)


@pytest.mark.parametrize("w,h", [(260, 190), (400, 400), (251, 330)])
def test_booklet_of_a_big_box_still_fits_a_sheet(w, h):
    page_w, page_h = fit_check.booklet_size(w, h)
    assert page_w <= w - 14 and page_h <= h - 9
    instructions.pick_sheet(page_w, page_h)


def test_small_parts_fit(tmp_path):
    lib = make_lib(tmp_path, {"brick.dat": (16, 8, 10)})
    result = fit_check.fit([place("brick.dat")] * 100, lib, BOX, BOOKLET, [])
    assert result["ok"] and result["problems"] == []
    assert result["loose_cm3"] == pytest.approx(100 * 16 * 8 * 10 / 1000)
    assert result["needed_cm3"] == pytest.approx(result["loose_cm3"] / 0.45)
    assert result["longest_mm"] == pytest.approx(16)
    assert result["flat_layer_mm"] == pytest.approx(24 / 4 * 0.3 + 0.5)


def test_small_box_fails_with_problem_text(tmp_path):
    lib = make_lib(tmp_path, {"brick.dat": (16, 8, 10)})
    box = {"w": 60, "h": 60, "d": 30}
    result = fit_check.fit([place("brick.dat")] * 2000, lib, box, {"w": 40, "h": 40, "pages": 24}, [])
    assert not result["ok"]
    text = " ".join(result["problems"])
    assert "cm³" in text and "deeper box" in text and "fit.flat" in text


def test_flat_plate_wider_than_box_is_problem(tmp_path):
    lib = make_lib(tmp_path, {"plate.dat": (200, 200, 3.2)})
    result = fit_check.fit([place("plate.dat", ("main.ldr", "court.ldr"))], lib, BOX, BOOKLET, ["Court.ldr"])
    assert not result["ok"]
    assert any("plate.dat" in p and "wider" in p for p in result["problems"])
    assert result["loose_cm3"] == 0
    assert result["flat_layer_mm"] == pytest.approx(3.2 + 24 / 4 * 0.3 + 0.5)


def test_flat_parts_stack_and_are_not_loose(tmp_path):
    lib = make_lib(tmp_path, {"plate.dat": (128, 128, 3.2)})
    result = fit_check.fit([place("plate.dat", ("main.ldr", "court.ldr"))] * 3, lib, BOX, BOOKLET, ["court.ldr"])
    assert result["ok"] and result["loose_cm3"] == 0
    assert result["flat_layer_mm"] == pytest.approx(3 * 3.2 + 2.3)
    assert result["free_cm3"] == pytest.approx(169 * 149 * (49 - result["flat_layer_mm"]) / 1000)


def test_too_long_loose_part_is_problem(tmp_path):
    lib = make_lib(tmp_path, {"rod.dat": (300, 2, 2)})
    result = fit_check.fit([place("rod.dat")], lib, BOX, BOOKLET, [])
    assert not result["ok"]
    assert any("longest" in p and "300" in p for p in result["problems"])


def test_booklet_too_big_is_problem(tmp_path):
    lib = make_lib(tmp_path, {"brick.dat": (16, 8, 10)})
    result = fit_check.fit([place("brick.dat")], lib, BOX, {"w": 200, "h": 100, "pages": 24}, [])
    assert not result["ok"] and any("booklet" in p for p in result["problems"])


def test_cli_exit_codes(tmp_path, capsys):
    root = tmp_path / "install"
    (root / "tools").mkdir(parents=True)
    ldraw = tmp_path / "ldraw"
    (ldraw / "parts").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"ldraw": str(ldraw)}))
    proj = root / "projects" / "a"
    (proj / "model" / "parts").mkdir(parents=True)
    make_lib(proj / "model", {"brick.dat": (16, 8, 10)})
    (proj / "model" / "set.mpd").write_text("0 FILE set.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 brick.dat\n")
    data = {"box": BOX, "booklet": None, "model": "model/set.mpd", "fit": {"flat": []}}
    (proj / "project.json").write_text(json.dumps(data))
    assert fit_check.main([str(proj)]) == 0
    assert "fits" in capsys.readouterr().out.lower()
    data["box"] = {"w": 20, "h": 20, "d": 10}
    data["booklet"] = {"w": 10, "h": 10}
    (proj / "project.json").write_text(json.dumps(data))
    assert fit_check.main([str(proj), "--pages", "8"]) == 1


def test_flat_can_name_a_part_instead_of_a_submodel(tmp_path):
    lib = make_lib(tmp_path, {"plate.dat": (128, 128, 3.2), "brick.dat": (16, 8, 10)})
    path = ("main.ldr", "court.ldr")
    result = fit_check.fit([place("plate.dat", path), place("brick.dat", path)], lib, BOX, BOOKLET, ["Plate.dat"])
    assert result["flat_layer_mm"] == pytest.approx(3.2 + 24 / 4 * 0.3 + 0.5)
    assert result["loose_cm3"] == pytest.approx(16 * 8 * 10 / 1000)


def test_flat_layer_thicker_than_box_is_problem(tmp_path):
    lib = make_lib(tmp_path, {"plate.dat": (100, 100, 3.2)})
    result = fit_check.fit([place("plate.dat")] * 20, lib, BOX, BOOKLET, ["plate.dat"])
    assert not result["ok"]
    assert any("thick" in p and "part name" in p for p in result["problems"])


def test_thick_loose_part_is_problem(tmp_path):
    lib = make_lib(tmp_path, {"block.dat": (40, 40, 40), "plate.dat": (100, 100, 20)})
    result = fit_check.fit([place("block.dat"), place("plate.dat")] * 1, lib, BOX, BOOKLET, ["plate.dat"])
    assert not result["ok"]
    assert any("at least 40 mm thick" in p for p in result["problems"])


@pytest.mark.parametrize("box", [BOX, {**BOX, "w": 150, "h": 170}])
def test_lid_base_fit_inner(box):
    """end_flaps keeps its old inner size (outer minus WALL_MM); lid_base uses the base: lid outer minus the
    allowance and two board thicknesses per side (lid wall + base wall), and on the long axis two more per side (the
    corner flaps of lid and base), depth minus lid top and base bottom."""
    a, c = box_net.ALLOWANCE, box_net.CALIPER
    assert fit_check.inner_size(BOX, "end_flaps") == pytest.approx((169, 149, 49))
    assert fit_check.inner_size(BOX, "push_tab") == fit_check.inner_size(BOX, "end_flaps")
    w, h, d = fit_check.inner_size(box, "lid_base")
    long_, short = 2 * (a + 4 * c), 2 * (a + 2 * c)
    shrink = (long_, short) if box["w"] >= box["h"] else (short, long_)
    assert (w, h, d) == pytest.approx((box["w"] - shrink[0], box["h"] - shrink[1], 50 - 2 * c))
    lid, base = box_net.nets({"box": {**box, "style": "lid_base"}}, None)
    bw, bh = next(p for p in base["panels"] if p["side"] == "back")["rect"][2:]
    flaps_x = bw >= bh
    assert (w, h) == pytest.approx((bw - (4 if flaps_x else 2) * c, bh - (2 if flaps_x else 4) * c))


def test_fit_uses_the_base_of_a_lid_base_box(tmp_path):
    lib = make_lib(tmp_path, {"plate.dat": (167, 100, 3.2)})
    placements = [place("plate.dat", ("main.ldr", "court.ldr"))]
    assert fit_check.fit(placements, lib, BOX, BOOKLET, ["court.ldr"])["ok"]
    result = fit_check.fit(placements, lib, {**BOX, "style": "lid_base"}, BOOKLET, ["court.ldr"])
    assert not result["ok"] and "165 x 146 mm" in result["problems"][0]
