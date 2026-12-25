"""build_check.py on thin and hollow parts and on studs, with the small fixture library (no LDraw library needed)."""
from pathlib import Path

import build_check
from legoset import voxels
from legoset.ldraw import Library

CUP = "9050.dat"            # open-topped, walls 1 LDU thick: no deep inside at all
STUDDED = "9051.dat"        # a solid plate with one stud on top
BLOCK = "9052.dat"          # a solid block, no hole underneath
HOLED = "9053.dat"          # the same block with a hole for a stud


def line(part: str, x: float = 0, y: float = 0, z: float = 0, colour: str = "4") -> str:
    return f"1 {colour} {x:g} {y:g} {z:g} 1 0 0 0 1 0 0 0 1 {part}"


def problems(tmp_path: Path, lib: Library, *lines: str) -> list:
    path = tmp_path / "model.mpd"
    path.write_text("0 FILE main.ldr\n" + "\n".join(lines) + "\n")
    return build_check.check_model(path, lib)


def test_the_cup_has_no_deep_inside(lib):
    cup = voxels.solid(lib, CUP)
    assert not voxels._slab(cup["deep"], [0, 0, 0], cup["shape"]).any()


def test_cup_resting_on_a_brick(tmp_path, lib):
    assert problems(tmp_path, lib, line("box2x2.dat"), line(CUP, colour="15")) == []


def test_cup_dipping_two_ldu_into_a_brick(tmp_path, lib):
    found = problems(tmp_path, lib, line("box2x2.dat"), line(CUP, y=2, colour="15"))
    assert [(p["kind"], [q["part"] for q in p["parts"]]) for p in found] == [("overlap", ["box2x2.dat", CUP])]
    assert "Container Thin-Walled Test (15) in the main model, line 3 sticks into Brick 2 x 2 (Red)" in found[0]["text"]


def test_cup_grazing_half_an_ldu_into_a_brick(tmp_path, lib):
    assert problems(tmp_path, lib, line("box2x2.dat"), line(CUP, y=0.5, colour="15")) == []


def test_cup_wall_through_the_side_of_a_brick(tmp_path, lib):
    """The cup stands beside the brick with one wall pushed 3 LDU into it."""
    found = problems(tmp_path, lib, line("box2x2.dat"), line(CUP, x=25, y=24, colour="15"))
    assert [p["kind"] for p in found] == ["overlap"] and "sticks into" in found[0]["text"]


def test_block_on_a_stud_with_no_hole_for_it(tmp_path, lib):
    found = problems(tmp_path, lib, line(STUDDED), line(BLOCK, colour="2"))
    assert [(p["kind"], [q["part"] for q in p["parts"]]) for p in found] == [("overlap", [STUDDED, BLOCK])]
    assert found[0]["text"].startswith("The studs or tubes of Plate 2 x 2 with One Stud Test (Red)")
    assert "has no hole for them" in found[0]["text"]


def test_block_with_a_hole_on_the_stud(tmp_path, lib):
    assert problems(tmp_path, lib, line(STUDDED), line(HOLED, colour="2")) == []
