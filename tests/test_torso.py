from pathlib import Path

import numpy as np

from legoset import torso
from legoset.ldraw import Library
from legoset.mpd import Model

FIXTURES = Path(__file__).parent / "fixtures"


def at(x: float, y: float = 0, z: float = 0) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def test_kinds_by_title(lib):
    names = ("9003.dat", "9005.dat", "3818.dat", "3819.dat", "9017.dat", "3820.dat", "9018.dat", "9001.dat", "9006.dat",
             "plate1x1.dat")
    assert [torso.kind(lib, p) for p in names] == ["torso", "torso", "arm", "arm", "arm", "hand", "hand", "", "", ""]


def test_accessories_named_like_hands_or_arms_are_not(lib):
    # "Minifig Hand Hook", "Minifig Hand Truck" (an accessory), "Minifig Arm Pterodactyl Wing", and an accessory
    # whose title starts like a left arm
    assert [torso.kind(lib, p) for p in ("9013.dat", "9014.dat", "9015.dat", "9016.dat")] == ["", "", "", ""]


def test_custom_print_is_its_base_kind(tmp_path):
    (tmp_path / "parts").mkdir()
    (tmp_path / "parts" / "myprint.dat").write_text("0 myprint - custom print from photo\n0 !BASE 9003.dat\n"
                                                     "1 16 0 0 0 1 0 0 0 1 0 0 0 1 9003.dat\n")
    lib = Library([tmp_path, FIXTURES / "ldraw"])
    assert torso.kind(lib, "myprint.dat") == "torso"


def test_arms_attach_at_the_shoulder_and_hands_at_the_wrist(lib):
    items = [("9003.dat", at(0), "a"), ("9003.dat", at(100), "a"),
             ("3818.dat", at(84.448, 9), "a"),        # right shoulder of the second torso
             ("3818.dat", at(90, 9), "a"),            # 5.5 LDU off any shoulder: stays a part
             ("3820.dat", at(300), "a"),
             ("3819.dat", at(15.552, 9), "b"),        # another group
             None]
    assert torso.attach(lib, items) == {2: 1}
    assert torso.units(lib, items) == [[1, 2]]


def test_two_figures_close_together_keep_their_own_arms(lib):
    model = Model.load(FIXTURES / "pair.mpd")
    steps = model.steps(lib)
    assert len(steps) == 1                                    # the arms-and-hands step is gone
    new = steps[0]["new"]
    assert [[(new[k][0], new[k][1]) for k in unit] for unit in steps[0]["units"]] == [
        [("9003.dat", "4"), ("3818.dat", "4"), ("3819.dat", "4"), ("3820.dat", "14"), ("3820.dat", "14")],
        [("9003.dat", "1"), ("9017.dat", "1"), ("3819.dat", "1"), ("3820.dat", "0"), ("3820.dat", "0")]]


def test_regroup_moves_arms_into_torso_step(lib):
    chunks = [["legs", "torso"], ["arm", "hand"], ["head"]]
    refs = {"legs": ("9004.dat", at(0, 32)), "torso": ("9003.dat", at(0)), "arm": ("3818.dat", at(-15.552, 9)),
            "hand": ("3820.dat", at(-20.5, 27.89, -9.898)), "head": ("9002.dat", at(0, -24))}
    got = torso.regroup(chunks, lib, lambda item: (*refs[item], None))
    assert got == [["legs", "torso", "arm", "hand"], [], ["head"]]
