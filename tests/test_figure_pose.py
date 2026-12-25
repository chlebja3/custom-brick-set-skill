"""Seated figures and the turn of a held item (minifig_parts pose / hold) on real parts (needs LDRAW_DIR)."""
import json
import os
from pathlib import Path

import numpy as np
import pytest

LDRAW_DIR = os.environ.get("LDRAW_DIR")
if not LDRAW_DIR:
    pytest.skip("LDRAW_DIR is not set; posed figures need an LDraw library", allow_module_level=True)

import build_check  # noqa: E402
import minifig_parts as mp  # noqa: E402
import parts  # noqa: E402
from legoset.ldraw import base_part, library, parse_ref  # noqa: E402
from legoset.mpd import Model  # noqa: E402

SAM = {"hair": ["62810", 70], "head": ["3626c", 14], "torso": ["973", 4], "legs": ["73200bp01", 1],
       "accessory": ["3899", 15], "pose": "sitting"}


def make_project(tmp_path: Path, figures: dict) -> Path:
    root = tmp_path / "install"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"ldraw": LDRAW_DIR, "root": str(root)}))
    project = root / "projects" / "p"
    (project / "model").mkdir(parents=True)
    (project / "project.json").write_text(json.dumps({"model": "model/set.mpd"}))
    (project / "model" / "figures.json").write_text(json.dumps(figures))
    return project


def test_plain_legs_sit_in_the_librarys_own_sitting_form(tmp_path):
    project = make_project(tmp_path, {})
    lib = library(project)
    assert mp.sitting_legs(lib, "73200b", project / "model" / "parts") == "73200b-f2.dat"
    assert not (project / "model" / "parts").exists()


def test_printed_legs_sit_as_a_posed_copy_of_the_real_part(tmp_path):
    """No sitting form in the library: a copy with the legs turned forward at the hips, ordered as the real part."""
    project = make_project(tmp_path, {})
    lib = library(project)
    name = mp.sitting_legs(lib, "73200bp01.dat", project / "model" / "parts")
    assert name == "73200bp01-sitting.dat" and base_part(name, lib) == "73200bp01.dat"
    refs = [parse_ref(raw.split()) for raw in lib.lines(name) if raw.startswith("1 ")]
    legs = {sub: m for _, m, sub in refs if sub.startswith(("3816", "3817"))}
    assert len(legs) == 2 and all(np.allclose(m[:3, :3] @ [0, 1, 0], [0, 0, -1]) for m in legs.values())
    assert build_check._kind(lib, name)[1] == "legs"
    placements = [(name, "1", np.eye(4), ("main.ldr",))]
    assert parts.bom(placements, lib) == {("73200bp01.dat", "1"): 1}


def test_legs_without_separate_legs_cannot_sit(tmp_path):
    project = make_project(tmp_path, {})
    with pytest.raises(SystemExit, match="cannot sit"):
        mp.sitting_legs(library(project), "36036", project / "model" / "parts")


def test_seated_cup_turns_out_of_the_thighs(tmp_path):
    """A cup held by its handle hangs into a seated figure's thighs and below the seat; hold_options finds a turn
    about the clip's axis that runs into nothing, and the plain grip scores worse."""
    project = make_project(tmp_path, {"sam": SAM})
    lib = library(project)
    options = mp.hold_options(lib, SAM, project / "model" / "parts")
    plain = next(share for share, spin, slide in options if spin == 0 and slide == 0)
    best, spin, slide = options[0]
    assert plain > 0.05 and best == 0 and spin != 0
    held = mp.figure(lib, {**SAM, "hold": {"spin": spin, "slide": slide}}, project / "model" / "parts")[-1][2]
    assert np.allclose(held, mp.GRIP_M @ mp.hold_turn({"spin": spin, "slide": slide}) @ mp.held(lib, "3899.dat"))


def scene_model(project: Path, lib, spec: dict) -> Path:
    """A chair (round brick and seat), a desk top in front of the knees and the figure on the seat."""
    lines = ["0 FILE main.ldr", "1 71 0 8 0 1 0 0 0 1 0 0 0 1 91405.dat",
             "1 0 0 -24 0 1 0 0 0 1 0 0 0 1 3941.dat", "1 0 0 -32 0 1 0 0 0 1 0 0 0 1 4079.dat",
             "1 16 0 -13 8 1 0 0 0 1 0 0 0 1 sam.ldr",
             "1 19 0 -56 -80 1 0 0 0 1 0 0 0 1 3958.dat", "1 19 0 -32 -80 1 0 0 0 1 0 0 0 1 3941.dat", "",
             "0 FILE sam.ldr", *mp.figure_lines(lib, spec, project / "model" / "parts"), ""]
    path = project / "model" / "set.mpd"
    path.write_text("\n".join(lines))
    return path


def overlaps(path: Path, lib) -> list:
    return [p["text"] for p in build_check.check_model(path, lib) if p["kind"] == "overlap"]


def test_hold_command_clears_the_chair_and_the_desk(tmp_path, capsys):
    """With --model the seat and the desk near the hand count too; the stored turn passes build_check."""
    project = make_project(tmp_path, {"sam": SAM})
    lib = library(project)
    path = scene_model(project, lib, SAM)
    assert any("Cup" in text for text in overlaps(path, lib))
    mp.main([str(project), "hold", "sam", "--model"])
    spec = json.loads((project / "model" / "figures.json").read_text())["sam"]
    assert set(spec["hold"]) == {"spin", "slide"}
    assert "copy the lines" in capsys.readouterr().out
    ldr = (project / "renders" / "figures" / "sam.ldr").read_text()
    assert "73200bp01-sitting.dat" in ldr
    text = path.read_text().split("0 FILE sam.ldr")[0] + "0 FILE sam.ldr\n" + ldr
    path.write_text(text)
    assert overlaps(path, lib) == []
    assert "73200bp01-sitting.dat" in {part for part, _, _, _ in Model.load(path).placements(lib)}


def test_hold_needs_a_held_item_and_the_figure_in_the_model(tmp_path):
    project = make_project(tmp_path, {"sam": {k: v for k, v in SAM.items() if k != "accessory"}, "kim": SAM})
    with pytest.raises(SystemExit, match="holds nothing"):
        mp.main([str(project), "hold", "sam"])
    (project / "model" / "set.mpd").write_text("0 FILE main.ldr\n1 71 0 8 0 1 0 0 0 1 0 0 0 1 91405.dat\n")
    with pytest.raises(SystemExit, match="no sub-build kim.ldr"):
        mp.main([str(project), "hold", "kim", "--model"])
