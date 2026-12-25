"""build_check.py on small made-up models. Needs a real LDraw library (LDRAW_DIR), like test_example."""
import json
import os
from pathlib import Path

import numpy as np
import pytest

LDRAW_DIR = os.environ.get("LDRAW_DIR")
if not LDRAW_DIR:
    pytest.skip("LDRAW_DIR is not set; the build check needs an LDraw library", allow_module_level=True)

import build_check  # noqa: E402
import preflight  # noqa: E402
from legoset.ldraw import Library  # noqa: E402
from legoset.voxels import MIN_OVERLAP, overlap, solid  # noqa: E402
from minifig_parts import GRIP_M, HAND_L_M, figure, grip, held, holdable, ldraw_line, matrix  # noqa: E402


def line(part: str, x: float = 0, y: float = 0, z: float = 0, colour: str = "4", rot: str = "1 0 0 0 1 0 0 0 1") -> str:
    return f"1 {colour} {x:g} {y:g} {z:g} {rot} {part}"


@pytest.fixture(scope="module")
def ldraw() -> Library:
    return Library([LDRAW_DIR])


def problems(tmp_path: Path, ldraw: Library, *lines: str, extra: str = "") -> list:
    path = tmp_path / "model.mpd"
    path.write_text("0 FILE main.ldr\n" + "\n".join(lines) + "\n" + extra)
    return build_check.check_model(path, ldraw)


def test_brick_on_brick(tmp_path, ldraw):
    assert problems(tmp_path, ldraw, line("3001.dat"), line("3001.dat", y=-24)) == []


def test_plate_on_studs(tmp_path, ldraw):
    assert problems(tmp_path, ldraw, line("3001.dat"), line("3020.dat", y=-8), line("3024.dat", x=10, y=-16, z=10)) == []


def test_round_plates_on_studs_and_bricks_stacked_off_grid(tmp_path, ldraw):
    assert problems(tmp_path, ldraw, line("3001.dat"), line("6141.dat", x=-30, y=-8, z=-10),
                    line("4073.dat", x=30, y=-8, z=-10), line("3001.dat", x=20, y=-24, z=20)) == []


def test_round_plate_under_a_brick_hits_its_tubes(tmp_path, ldraw):
    """A 1 x 1 round plate in the hollow underside of a brick: the brick's thin tubes go into it."""
    found = problems(tmp_path, ldraw, line("3001.dat"), line("4073.dat", x=30, y=-8, z=10),
                     line("3001.dat", x=20, y=-24, z=20))
    assert [(p["kind"], [q["line"] for q in p["parts"]]) for p in found] == [("overlap", [3, 4])]


def test_tiles_side_by_side(tmp_path, ldraw):
    assert problems(tmp_path, ldraw, line("3068b.dat"), line("3068b.dat", x=40), line("3068b.dat", z=40)) == []


def test_bricks_half_a_stud_inside_each_other(tmp_path, ldraw):
    found = problems(tmp_path, ldraw, line("3001.dat"), line("3001.dat", x=10, colour="1"))
    assert [p["kind"] for p in found] == ["overlap"]
    assert found[0]["parts"] == [
        {"submodel": "main.ldr", "line": 2, "part": "3001.dat", "colour": 4, "n": 1},
        {"submodel": "main.ldr", "line": 3, "part": "3001.dat", "colour": 1, "n": 2}]
    assert "inside each other" in found[0]["text"] and "line 3" in found[0]["text"]


def test_every_copy_of_a_submodel_counts(tmp_path, ldraw):
    found = problems(tmp_path, ldraw, line("wall.ldr", colour="16"), line("wall.ldr", x=10, colour="16"),
                     extra="0 FILE wall.ldr\n" + line("3001.dat", colour="16") + "\n")
    assert len(found) == 1 and found[0]["kind"] == "overlap"
    assert [(p["submodel"], p["line"], p["n"]) for p in found[0]["parts"]] == [("wall.ldr", 5, 1), ("wall.ldr", 5, 2)]


def test_slope_next_to_and_on_a_brick(tmp_path, ldraw):
    assert problems(tmp_path, ldraw, line("3003.dat"), line("3039.dat", x=40), line("3039.dat", y=-24, z=10),
                    line("3040.dat", x=-30, z=0, rot="0 0 1 0 1 0 -1 0 0")) == []


def test_minifig_with_hands_and_accessory(tmp_path, ldraw):
    spec = {"hair": ["3901", "70"], "head": ["3626cp01", "14"], "torso": ["973", "4"], "legs": ["73200b", "1"],
            "accessory": ["3837", "0"]}
    body = [ldraw_line(part, colour, m) for part, colour, m in figure(ldraw, spec)]
    # a 6 x 6 plate under the feet (the legs end 40 LDU below the hips)
    assert problems(tmp_path, ldraw, line("3958.dat", y=72, colour="2"), line("fig.ldr", colour="16"),
                    extra="0 FILE fig.ldr\n" + "\n".join(body) + "\n") == []


@pytest.mark.parametrize("top", ["6254", "15470"])
def test_minifig_holding_an_ice_cream(tmp_path, ldraw, top):
    """The cone in the hand and the scoops or the swirl on its stud (accessory_top): nothing overlaps or floats."""
    spec = {"head": ["3626cp01", "14"], "torso": ["973", "4"], "legs": ["73200b", "1"],
            "accessory": ["11610", "19"], "accessory_top": [top, "15"]}
    body = [ldraw_line(part, colour, m) for part, colour, m in figure(ldraw, spec)]
    assert problems(tmp_path, ldraw, line("3958.dat", y=72, colour="2"), line("fig.ldr", colour="16"),
                    extra="0 FILE fig.ldr\n" + "\n".join(body) + "\n") == []


def test_floating_brick(tmp_path, ldraw):
    found = problems(tmp_path, ldraw, line("3001.dat"), line("3001.dat", x=120, y=-60))
    assert [(p["kind"], p["parts"][0]["line"]) for p in found] == [("floating", 3)]
    assert "touches no other part" in found[0]["text"]


def test_floating_minifig_counts_once(tmp_path, ldraw):
    spec = {"head": ["3626cp01", "14"], "torso": ["973", "4"], "legs": ["73200b", "1"]}
    body = [ldraw_line(part, colour, m) for part, colour, m in figure(ldraw, spec)]
    found = problems(tmp_path, ldraw, line("3958.dat", y=72, colour="2"), line("fig.ldr", y=-100, colour="16"),
                     extra="0 FILE fig.ldr\n" + "\n".join(body) + "\n")
    assert [p["kind"] for p in found] == ["floating"]
    assert len(found[0]["parts"]) == len(body) and "minifigure" in found[0]["text"]


def test_cli_exit_code_and_json(tmp_path, capsys):
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "settings.json").write_text(json.dumps({"ldraw": LDRAW_DIR}))
    proj = tmp_path / "proj"
    (proj / "model").mkdir(parents=True)
    (proj / "project.json").write_text(json.dumps({"model": "model/set.mpd"}))
    (proj / "model" / "set.mpd").write_text("0 FILE main.ldr\n" + line("3001.dat") + "\n" + line("3001.dat", y=-24) + "\n")
    (proj / "model" / "bad.mpd").write_text("0 FILE main.ldr\n" + line("3001.dat") + "\n" + line("3001.dat", x=10) + "\n")
    assert build_check.main([str(proj)]) == 0
    assert "can be built" in capsys.readouterr().out
    assert build_check.main([str(proj), "--model", "model/bad.mpd", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)[0]["kind"] == "overlap"


def test_preflight_lists_build_problems(tmp_path):
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "settings.json").write_text(json.dumps({"ldraw": LDRAW_DIR}))
    proj = tmp_path / "proj"
    (proj / "model").mkdir(parents=True)
    (proj / "project.json").write_text(json.dumps({"box": {"w": 170, "h": 150, "d": 50}, "model": "model/set.mpd"}))
    (proj / "model" / "set.mpd").write_text("0 FILE main.ldr\n" + line("3001.dat") + "\n" + line("3001.dat", y=-24) + "\n")
    problems, passed = preflight.report(proj)
    assert preflight.CHECKS["buildable"] in passed and not any("set.mpd" in p for p in problems)
    (proj / "model" / "set.mpd").write_text("0 FILE main.ldr\n" + line("3001.dat") + "\n" + line("3001.dat", x=10) + "\n")
    problems, passed = preflight.report(proj)
    assert preflight.CHECKS["buildable"] not in passed
    assert [p for p in problems if p.startswith("set.mpd: ")] and all("inside each other" in p for p in problems
                                                                        if p.startswith("set.mpd: "))


FIGURE = {"hair": ["3901", "70"], "head": ["3626cp01", "14"], "torso": ["973", "4"], "legs": ["73200b", "1"]}
FLOOR = line("3958.dat", y=72, colour="2")              # a 6 x 6 plate under the feet of a figure at the origin


def figure_lines(ldraw: Library, spec: dict, shift: np.ndarray = None) -> list:
    shift = np.eye(4) if shift is None else shift
    return [ldraw_line(part, colour, shift @ m) for part, colour, m in figure(ldraw, spec)]


def test_loose_cup_pushed_into_a_torso(tmp_path, ldraw):
    found = problems(tmp_path, ldraw, FLOOR, *figure_lines(ldraw, FIGURE), line("3899.dat", y=4, z=-14, colour="15"))
    assert [p["kind"] for p in found] == ["overlap"]
    assert {p["part"] for p in found[0]["parts"]} == {"973.dat", "3899.dat"}


def test_cup_floating_next_to_a_figure(tmp_path, ldraw):
    found = problems(tmp_path, ldraw, FLOOR, *figure_lines(ldraw, FIGURE), line("3899.dat", x=40, y=0, colour="15"))
    assert [(p["kind"], [q["part"] for q in p["parts"]]) for p in found] == [("floating", ["3899.dat"])]


def test_cup_on_a_table_does_not_hold_up_a_floating_figure(tmp_path, ldraw):
    table = [line("3001.dat", x=80, y=48, colour="6"), line("3001.dat", x=80, y=24, colour="6"),
             line("3899.dat", x=60, y=0, colour="15")]      # a cup on a two-brick table beside the figure
    found = problems(tmp_path, ldraw, FLOOR, *table, *figure_lines(ldraw, FIGURE, matrix((0, -40, 0))))
    assert [p["kind"] for p in found] == ["floating"] and "minifigure" in found[0]["text"]
    assert "3899.dat" not in {q["part"] for q in found[0]["parts"]}


@pytest.mark.parametrize("item", ["87994.dat", "3957a.dat"])     # a bar and an antenna: held, not titled Minifig
def test_held_item_not_titled_minifig(tmp_path, ldraw, item):
    held_line = ldraw_line(item, "0", GRIP_M @ held(ldraw, item))
    assert problems(tmp_path, ldraw, FLOOR, *figure_lines(ldraw, FIGURE), held_line) == []


def test_item_in_the_hand_body_not_the_clip_is_reported(tmp_path, ldraw):
    """An item through the wrist instead of the clip overlaps the hand: only the clip is exempt."""
    wrong = ldraw_line("87994.dat", "0", HAND_L_M @ matrix((0, -6, 0)))
    found = problems(tmp_path, ldraw, FLOOR, *figure_lines(ldraw, FIGURE), wrong)
    assert found and all(p["kind"] == "overlap" for p in found)
    assert "3820.dat" in {q["part"] for p in found for q in p["parts"]}


def test_sub_build_in_the_air_is_one_problem(tmp_path, ldraw):
    found = problems(tmp_path, ldraw, line("3958.dat", colour="2"), line("tower.ldr", y=-8, colour="16"),
                     extra="0 FILE tower.ldr\n" + line("3001.dat", y=-24) + "\n" + line("3001.dat", y=-48) + "\n")
    assert [(p["kind"], len(p["parts"])) for p in found] == [("floating", 2)]
    assert "These 2 parts hold together" in found[0]["text"]


def test_roof_with_chimney_over_walls(tmp_path, ldraw):
    walls = [line("3001.dat", x=-40, y=-24, colour="1"), line("3001.dat", x=40, y=-24, colour="1")]
    roof = [line("3958.dat", y=-56, colour="4"), line("3005.dat", x=10, y=-80, z=10, colour="4")]   # 8 LDU above the walls
    found = problems(tmp_path, ldraw, line("3958.dat", colour="2"), *walls, *roof)
    assert [(p["kind"], sorted(q["line"] for q in p["parts"])) for p in found] == [("floating", [5, 6])]


def test_two_copies_of_one_line_are_numbered(tmp_path, ldraw):
    found = problems(tmp_path, ldraw, line("wall.ldr", colour="16"), line("wall.ldr", x=10, colour="16"),
                     extra="0 FILE wall.ldr\n" + line("3001.dat", colour="16") + "\n")
    assert "line 5 (#1)" in found[0]["text"] and "line 5 (#2)" in found[0]["text"]


def test_moved_parts_are_named_after_their_new_number(ldraw):
    assert ldraw.title("6246a.dat").startswith("~Moved to")
    assert build_check._title(ldraw, "6246a.dat") == build_check._title(ldraw, "55298.dat")


HELD = {"head": ["3626c", "14"], "torso": ["973", "4"], "legs": ["3815c01", "1"]}


@pytest.mark.parametrize("item", [
    "11610.dat",      # ice cream cone: by its shaft, below the rim
    "33009-f1.dat",   # closed book: by its spine, pages out of the clip
    "30162.dat",      # binoculars: one eyepiece tube
    "3899.dat",       # cup: its side handle, the body out of the clip
    "3837.dat",       # shovel: the handle through the origin
    "55298.dat",      # screwdriver
    "33057.dat",      # turkey leg: the bone, moved along it off its end; the meat out of the clip
    "37776.dat",      # lantern: its top handle, the body hanging below
    "4529.dat",       # saucepan: its long handle, the pan out of the clip and upright
    "37702.dat",      # suitcase: its top handle, hanging below the hand
    "11640.dat",      # guitar: by its neck, turned so the body clears the legs
])
def test_real_accessories_are_held_without_collision(ldraw, item):
    """Real accessories in a real figure's right hand: holdable, the grip on the clip's axis, and no part of the
    figure deep inside the accessory (the voxel overlap build_check uses, without its exemption for the hand)."""
    assert holdable(ldraw, item) == ""
    parts = figure(ldraw, dict(HELD, accessory=[item, "1"]))
    m = next(m for p, _, m in parts if p == item)
    centre = (m @ np.r_[grip(ldraw, item)[0], 1])[:3]
    assert np.allclose(centre, GRIP_M[:3, 3], atol=1e-6)
    item_placed = {"solid": solid(ldraw, item), "m": m, "inv": np.linalg.inv(m[:3, :3])}
    for part, _, pm in parts:
        if part != item:
            other = {"solid": solid(ldraw, part), "m": pm, "inv": np.linalg.inv(pm[:3, :3])}
            assert overlap(item_placed, other) < MIN_OVERLAP, part


@pytest.mark.parametrize("item, why", [
    ("43702.dat", "nothing bar-like"),         # basketball
    ("33054.dat", "nothing bar-like"),         # mug whose handle is not drawn as a bar
    ("79743.dat", "inside"),                   # cupcake: no bar, the hand would be in it
    ("62698-f3.dat", "inside"),                # closed laptop
    ("35860.dat", "inside"),                   # double layer cake
])
def test_real_accessories_the_hand_cannot_hold(ldraw, item, why):
    assert why in holdable(ldraw, item)


FIXTURES = Path(__file__).parent / "fixtures"


def test_held_cup_dipping_into_the_floor(ldraw):
    """A tester's seated figure: the cup in its hand goes 2.4 LDU below the top of the floor plate (and into a leg)."""
    found = build_check.check_model(FIXTURES / "seated_cup.mpd", ldraw)
    pairs = {frozenset(q["part"] for q in p["parts"]) for p in found}
    assert {p["kind"] for p in found} == {"overlap"}
    assert frozenset({"3899.dat", "91405.dat"}) in pairs and frozenset({"3899.dat", "3816.dat"}) in pairs


def test_cat_standing_on_studs(ldraw):
    """An animal with no holes underneath, standing on a round plate: the plate's studs go into its legs."""
    found = build_check.check_model(FIXTURES / "cat_on_studs.mpd", ldraw)
    assert [(p["kind"], {q["part"] for q in p["parts"]}) for p in found] == [("overlap", {"4032.dat", "13786p02.dat"})]
    assert found[0]["text"].startswith("The studs or tubes of Plate 2 x 2 Round")
    assert "no hole for them" in found[0]["text"]


def test_seated_figure_and_cups_on_dishes_can_be_built(ldraw):
    """Seated legs on a seat's studs, an ice cream in the hand, dishes on 2 x 2 studs with cups on them."""
    assert build_check.check_model(FIXTURES / "seated_table.mpd", ldraw) == []


@pytest.mark.parametrize("item", ["3899.dat", "30162.dat", "87994.dat"])
def test_held_item_pushed_into_the_hand(tmp_path, ldraw, item):
    """An item 3 LDU off the clip's axis, into the hand, is reported; in the clip it is not."""
    off = ldraw_line(item, "0", GRIP_M @ matrix((0, 0, 3)) @ held(ldraw, item))
    found = problems(tmp_path, ldraw, FLOOR, *figure_lines(ldraw, FIGURE), off)
    assert [p["kind"] for p in found] == ["overlap"] and "3820.dat" in {q["part"] for q in found[0]["parts"]}


@pytest.mark.parametrize("name, lines", [
    ("hinge", [line("3937.dat", z=10), line("3938.dat", z=10, colour="1"), line("3001.dat", y=24)]),
    ("bar in a clip", [line("3024.dat", y=8), line("61252.dat"),
                       "1 1 -30 2 -20 0 1 0 -1 0 0 0 0 1 87994.dat"]),
    ("tyre on a rim", [line("4624.dat"), line("3641.dat", colour="0")]),
    ("pin in two technic bricks", [line("3700.dat"), line("3700.dat", z=-20),
                                   line("2780.dat", y=10, z=-10, colour="0", rot="0 0 -1 0 1 0 1 0 0")]),
    ("round bricks and a cone", [line("3001.dat"), line("3062b.dat", x=-30, y=-24, z=10),
                                 line("3062b.dat", x=-30, y=-48, z=10), line("4589.dat", x=-10, y=-24, z=-10)]),
    ("tiles on a plate", [line("3020.dat"), line("3068b.dat", y=-8), line("3070b.dat", x=30, y=-8, z=10)]),
])
def test_real_connections_do_not_stick_in(tmp_path, ldraw, name, lines):
    assert problems(tmp_path, ldraw, *lines) == []


def test_slope_half_a_stud_off_its_brick(tmp_path, ldraw):
    """The studs of the brick go into the thin back wall of the slope: the old deep-overlap test could not see it."""
    found = problems(tmp_path, ldraw, line("3003.dat"), line("3039.dat", y=-24))
    assert [(p["kind"], [q["line"] for q in p["parts"]]) for p in found] == [("overlap", [2, 3])]
    assert "no hole for them" in found[0]["text"]


@pytest.mark.parametrize("item", ["11610.dat", "30162.dat", "3899.dat", "33057.dat", "37776.dat", "37702.dat",
                                  "11640.dat"])
def test_real_accessories_in_the_hand_pass_the_build_check(tmp_path, ldraw, item):
    """As figure() places them, real accessories do not stick into the hand, the arm or the legs (a guitar rests
    against them)."""
    assert problems(tmp_path, ldraw, *figure_lines(ldraw, dict(HELD, accessory=[item, "1"]))) == []


@pytest.mark.parametrize("top, stuck", [(-24, True), (-32, False)])
def test_table_over_a_seated_lap(tmp_path, ldraw, top, stuck):
    """A 4 x 4 round plate as a table top over a seated figure's lap: at seat top + 24 its hollow underside's walls
    and tubes go 4 LDU into the thighs; at + 32 it clears them (and floats here, with nothing under it)."""
    seated = [line("3958.dat", y=8, colour="2"), line("4079.dat"), line("973.dat", y=-53, z=8, colour="14"),
              line("73200b-f2.dat", y=-21, z=8, colour="1"), line("60474.dat", y=top, z=-44, colour="15")]
    found = [p for p in problems(tmp_path, ldraw, *seated) if p["kind"] == "overlap"]
    assert [{q["part"] for q in p["parts"]} for p in found] == ([{"73200b-f2.dat", "60474.dat"}] if stuck else [])


def test_item_in_the_hand_of_a_one_piece_torso_is_held(ldraw):
    """A torso drawn with its arms and hands in one file (76382, its printed versions): the hands found among its
    subfiles hold like separate hands, so a goblet in the clip may rest against the legs as with 973 + 3820."""
    assert build_check.check_model(FIXTURES / "held_by_one_piece_torso.mpd", ldraw) == []


def test_hand_frames_are_found_inside_any_part(ldraw):
    frames = build_check.hand_frames(ldraw, "76382p01.dat")
    assert len(frames) == 2 and np.allclose(frames[0][:3, 3], (-23.69, 26.774, -9.898))
    assert build_check.hand_frames(ldraw, "973.dat") == [] and build_check.hand_frames(ldraw, "3820.dat") == []


def test_part_pushed_into_a_one_piece_torso_still_fails(tmp_path, ldraw):
    """Only what lies in a hand's clip is exempt: a brick through the chest of a one-piece torso is reported."""
    found = problems(tmp_path, ldraw, line("3024.dat", colour="71"), line("76382.dat", y=-72, colour="4"),
                     line("73200b.dat", y=-40, colour="1"), line("3005.dat", y=-50, colour="2"))
    assert any(p["kind"] == "overlap" and {q["part"] for q in p["parts"]} == {"76382.dat", "3005.dat"} for p in found)
