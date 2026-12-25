import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import studio_pack
from conftest import SKILL_DIR
from legoset.ldraw import Library, norm
from legoset.mpd import Model

FIXTURES = Path(__file__).parent / "fixtures"


def sections_of(path: Path) -> dict:
    """{FILE name: [lines]} of a packed file, plus the lines before the first FILE under ""."""
    out, cur = {"": []}, ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        t = raw.split(None, 2)
        if t[:2] == ["0", "FILE"]:
            cur = t[2]
            assert cur not in out, f"duplicate FILE {cur}"
            out[cur] = []
        else:
            out[cur].append(raw)
    return out


def refs_of(lines: list) -> list:
    return [" ".join(raw.split()[14:]) for raw in lines if raw.split()[:1] == ["1"]]


def test_pack_contains_every_reference(lib, tmp_path):
    got = studio_pack.pack(FIXTURES / "simple.mpd", lib, tmp_path)
    packed = sections_of(got["path"])
    names = [n for n in packed if n]
    assert names[:2] == ["main.ldr", "tree.ldr"]          # the model's own sections first, main first
    assert {"plate1x1.dat", "box2x2.dat", "s/cube.dat"} <= set(names)
    for name, lines in packed.items():
        for ref in refs_of(lines):
            assert ref in packed, (name, ref)
    assert refs_of(packed["box2x2.dat"]) == ["s/cube.dat"]     # S\Cube.DAT normalised so the reference matches
    assert packed["s/cube.dat"][:2] == ["0 Cube (unit)", "0 Name: s\\cube.dat"]   # original header kept
    assert got["parts"] == 5 and got["files"] == len(names) and got["bytes"] == got["path"].stat().st_size
    assert got["path"].parent == tmp_path and got["path"].name.startswith("simple-")


def assert_root_first(path: Path, main: str) -> None:
    """LDrawLoader takes only a FILE on line 0 as the model: line 0 names main, its colours precede its parts."""
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == f"0 FILE {main}"
    packed = sections_of(path)
    assert packed[""] == []
    body = packed[main]
    n_colours = sum(1 for raw in body if raw.startswith("0 !COLOUR"))
    assert n_colours and all(raw.startswith("0 !COLOUR") for raw in body[:n_colours])
    assert not any(raw.startswith("0 !COLOUR") for name, lines in packed.items() if name != main for raw in lines)


def test_pack_colours_from_ldconfig(lib, tmp_path):
    path = studio_pack.pack(FIXTURES / "simple.mpd", lib, tmp_path)["path"]
    assert_root_first(path, "main.ldr")
    colours = [raw for raw in sections_of(path)["main.ldr"] if raw.startswith("0 !COLOUR")]
    config = [raw for raw in (FIXTURES / "ldraw" / "LDConfig.ldr").read_text().splitlines() if raw.startswith("0 !COLOUR")]
    assert colours == config


def test_pack_is_cached_by_hash(lib, tmp_path):
    model = tmp_path / "m.mpd"
    model.write_text((FIXTURES / "simple.mpd").read_text())
    first = studio_pack.pack(model, lib, tmp_path / "out")
    os.utime(first["path"], (1, 1))
    again = studio_pack.pack(model, lib, tmp_path / "out")
    assert again["path"] == first["path"] and first["path"].stat().st_mtime == 1
    model.write_text(model.read_text().replace("1 4 0 0 0", "1 14 0 0 0"))
    changed = studio_pack.pack(model, lib, tmp_path / "out")
    assert changed["path"] != first["path"] and changed["path"].exists()
    assert changed["index"] == changed["path"].with_suffix(".index.json") and changed["index"].exists()


def test_pack_missing_part_names_part_and_submodel(lib, tmp_path):
    model = tmp_path / "bad.mpd"
    model.write_text("0 FILE main.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 sub.ldr\n"
                     "0 FILE sub.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 nosuch.dat\n")
    with pytest.raises(FileNotFoundError, match=r"nosuch\.dat.*sub\.ldr"):
        studio_pack.pack(model, lib, tmp_path / "out")
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").iterdir())


def test_pack_missing_library_subfile_names_the_part(lib, tmp_path):
    root = tmp_path / "lib"
    (root / "parts").mkdir(parents=True)
    (root / "parts" / "broken.dat").write_text("0 Broken\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 gone.dat\n")
    lib.roots.insert(0, root)
    model = tmp_path / "m.ldr"
    model.write_text("1 4 0 0 0 1 0 0 0 1 0 0 0 1 broken.dat\n")
    with pytest.raises(FileNotFoundError, match=r"gone\.dat.*broken\.dat"):
        studio_pack.pack(model, lib, tmp_path / "out")


def test_brick_index_lines(lib):
    index = studio_pack.brick_index(FIXTURES / "simple.mpd", lib)
    source = (FIXTURES / "simple.mpd").read_text().splitlines()
    assert [e["n"] for e in index] == [1, 2, 3, 4, 5]
    assert [(e["submodel"], e["line"]) for e in index] == [
        ("main.ldr", 3), ("tree.ldr", 8), ("tree.ldr", 9), ("main.ldr", 5), ("main.ldr", 6)]
    for e in index:
        assert norm(source[e["line"] - 1].split()[-1]) == e["part"]
    assert index[0] == {"n": 1, "submodel": "main.ldr", "line": 3, "part": "plate1x1.dat", "colour": "4",
                        "colour_name": "Red", "title": "Plate 1 x 1"}
    assert index[2]["colour"] == "1" and index[2]["colour_name"] == "Blue"     # 16 inherits the submodel's colour
    placed = Model.load(FIXTURES / "simple.mpd").placements(lib)
    assert [e["part"] for e in index] == [p[0] for p in placed]


def test_pack_writes_index_beside(lib, tmp_path):
    got = studio_pack.pack(FIXTURES / "simple.mpd", lib, tmp_path)
    assert json.loads(got["index"].read_text()) == studio_pack.brick_index(FIXTURES / "simple.mpd", lib)


def test_pack_steps_cumulative(lib, tmp_path):
    paths = studio_pack.pack_steps(FIXTURES / "steps.mpd", lib, tmp_path)
    steps = Model.load(FIXTURES / "steps.mpd").steps(lib)
    assert len(paths) == len(steps) == 4
    indices = [json.loads(p.with_suffix(".index.json").read_text()) for p in paths]
    # steps 0, 1 build sub.ldr, then main's two steps; new parts flagged
    assert [[(e["part"], e["new"]) for e in idx] for idx in indices] == [
        [("plate1x1.dat", True)],
        [("plate1x1.dat", False), ("plate1x1.dat", True)],
        [("plate1x1.dat", True), ("plate1x1.dat", True), ("plate1x1.dat", True)],
        [("plate1x1.dat", False), ("plate1x1.dat", False), ("plate1x1.dat", False), ("box2x2.dat", True)]]
    assert [(e["submodel"], e["line"]) for e in indices[3]] == [("main", 3), ("sub.ldr", 8), ("sub.ldr", 10), ("main", 6)]
    for path, idx in zip(paths, indices):
        assert_root_first(path, studio_pack.STEP_FILE)
        packed = sections_of(path)
        for name, lines in packed.items():
            for ref in refs_of(lines):
                assert ref in packed, (path.name, ref)
        assert sum(1 for name in packed if name.endswith(".dat")) >= 1
    assert "box2x2.dat" not in sections_of(paths[0])       # only what the step needs


def test_cli_prints_packed_paths(tmp_path):
    root = tmp_path / "install"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"ldraw": str(FIXTURES / "ldraw"), "root": str(root)}))
    project = root / "projects" / "p"
    (project / "model").mkdir(parents=True)
    (project / "project.json").write_text(json.dumps({"model": "model/set.mpd"}))
    (project / "model" / "set.mpd").write_text((FIXTURES / "simple.mpd").read_text())
    out = subprocess.run([sys.executable, str(SKILL_DIR / "tools" / "studio_pack.py"), str(project),
                          str(project / "model" / "set.mpd")], capture_output=True, text=True, check=True)
    got = json.loads(out.stdout)
    assert got["file"].startswith("studio/models/set-") and got["file"].endswith(".ldr")
    assert got["index"] == got["file"][:-4] + ".index.json"
    assert (project / got["file"]).is_file() and got["parts"] == 5
    bad = subprocess.run([sys.executable, str(SKILL_DIR / "tools" / "studio_pack.py"), str(project),
                          str(FIXTURES / "cycle.mpd")], capture_output=True, text=True)
    assert bad.returncode != 0 and "cycle" in bad.stderr and "Traceback" not in bad.stderr


def test_pack_steps_follow_torso_units(lib, tmp_path):
    paths = studio_pack.pack_steps(FIXTURES / "figure.mpd", lib, tmp_path)
    assert len(paths) == len(Model.load(FIXTURES / "figure.mpd").steps(lib)) == 4
    first = json.loads(paths[0].with_suffix(".index.json").read_text())
    assert [(e["part"], e["new"]) for e in first] == [("9004.dat", True), ("9003.dat", True), ("3818.dat", True),
                                                       ("3819.dat", True), ("3820.dat", True), ("3820.dat", True)]
    second = json.loads(paths[1].with_suffix(".index.json").read_text())
    assert [e["part"] for e in second if e["new"]] == ["9002.dat"]


def test_pack_steps_colour_sub_builds_like_their_placement(lib, tmp_path):
    path = tmp_path / "scooter.mpd"
    path.write_text("0 FILE main.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 scooter.ldr\n"
                    "0 FILE scooter.ldr\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n1 1 0 -8 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n")
    paths = studio_pack.pack_steps(path, lib, tmp_path / "out")
    first = json.loads(paths[0].with_suffix(".index.json").read_text())
    assert [(e["colour"], e["line"]) for e in first] == [("4", 4), ("1", 5)]
    assert "1 4 0 0 0 1 0 0 0 1 0 0 0 1 plate1x1.dat" in sections_of(paths[0])[studio_pack.STEP_FILE]


def test_pack_copies_print_pictures(lib, tmp_path):
    """A printed part's picture goes beside the packed file (textures/<name>-<hash>.png) and the TEXMAP line names it,
    so the page can draw the print."""
    files = {"main.ldr": [(1, "1 14 0 0 0 1 0 0 0 1 0 0 0 1 textured.dat")]}
    got = studio_pack.pack_files("main.ldr", files, lib, tmp_path, "printed")
    lines = [raw for raw in got["path"].read_text().splitlines() if "!TEXMAP START" in raw]
    assert len(lines) == 1
    name = lines[0].split()[-1]
    assert name.startswith("textures/face-") and name.endswith(".png")
    assert (got["path"].parent / name).read_bytes() == lib.texture_path("textures/face.png").read_bytes()
    again = studio_pack.pack_files("main.ldr", files, lib, tmp_path, "printed")
    assert again["path"] == got["path"]


def test_pack_fails_on_a_missing_picture(tmp_path):
    root = tmp_path / "lib"
    (root / "parts").mkdir(parents=True)
    (root / "parts" / "p.dat").write_text("0 P\n0 !TEXMAP START PLANAR 0 0 0 1 0 0 0 1 0 gone.png\n0 !TEXMAP END\n")
    files = {"main.ldr": [(1, "1 14 0 0 0 1 0 0 0 1 0 0 0 1 p.dat")]}
    with pytest.raises(FileNotFoundError, match="gone.png"):
        studio_pack.pack_files("main.ldr", files, Library([root]), tmp_path / "out", "x")
