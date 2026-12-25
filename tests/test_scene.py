import json
from pathlib import Path

import numpy as np

import ldraw_scene
from legoset.ldraw import Library

FIX = Path(__file__).parent / "fixtures"


def test_meshes_dedup_by_part_colour(lib, tmp_path):
    data = ldraw_scene.export_scene(FIX / "simple.mpd", tmp_path / "s.json", lib)
    assert len(data["inst"]) == 5
    keys = {k for k, _, _ in data["inst"]}
    assert set(data["meshes"]) == keys
    assert len(keys) == 4
    assert json.loads((tmp_path / "s.json").read_text()) == data


def test_inst_matrices_roundtrip(lib, tmp_path):
    data = ldraw_scene.export_scene(FIX / "simple.mpd", tmp_path / "s.json", lib)
    got = sorted((s, tuple(np.array(m)[:3, 3])) for _, m, s in data["inst"])
    assert got == sorted([("main.ldr", (0, 0, 0)), ("main.ldr", (0, -8, 80)), ("main.ldr", (0, -8, 40)),
                          ("tree.ldr", (40, 0, 0)), ("tree.ldr", (60, 0, 0))])


def test_colours_only_used(lib, tmp_path):
    data = ldraw_scene.export_scene(FIX / "simple.mpd", tmp_path / "s.json", lib)
    used = {m for me in data["meshes"].values() for m in me["m"]}
    assert set(data["colors"]) == used
    assert "47" not in data["colors"]
    assert data["colors"]["4"] == "#C91A09"


def test_textures_listed_and_exist(lib, tmp_path):
    mpd = tmp_path / "t.mpd"
    mpd.write_text("0 FILE t.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 textured.dat\n")
    data = ldraw_scene.export_scene(mpd, tmp_path / "s.json", lib)
    assert data["textures"] == ["textures/face.png"]
    assert (Path(data["texture_dir"]) / "textures/face.png").is_file()
    mesh = next(iter(data["meshes"].values()))
    assert "textures/face.png" in mesh["m"] and "4" in mesh["m"]


def test_seam_shrinks_listed_submodels_only(lib, tmp_path):
    base = ldraw_scene.export_scene(FIX / "simple.mpd", tmp_path / "a.json", lib)
    seam = ldraw_scene.export_scene(FIX / "simple.mpd", tmp_path / "b.json", lib, seam_models=["tree.ldr"], seam=0.5)
    assert len(seam["inst"]) == 5
    span = lambda d, k: np.ptp(np.array(d["meshes"][k]["v"]), axis=0)
    assert sorted(set(seam["meshes"]) - set(base["meshes"])) == ["plate1x1.dat|1|True", "plate1x1.dat|2|True"]
    assert np.allclose(span(base, "plate1x1.dat|2|False") - span(seam, "plate1x1.dat|2|True"), 1.0)


def test_hide_omits_submodel(lib, tmp_path):
    data = ldraw_scene.export_scene(FIX / "simple.mpd", tmp_path / "s.json", lib, hide=["tree.ldr"])
    assert {s for _, _, s in data["inst"]} == {"main.ldr"}


def test_cli_uses_project_settings(lib, tmp_path):
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "settings.json").write_text(json.dumps({"ldraw": str(FIX / "ldraw")}))
    proj = tmp_path / "proj"
    (proj / "model").mkdir(parents=True)
    (proj / "model" / "set.mpd").write_text((FIX / "simple.mpd").read_text())
    ldraw_scene.main([str(proj)])
    assert (proj / "renders" / "scene.json").is_file()


def test_textures_from_mixed_roots_are_copied_next_to_json(lib, tmp_path):
    mine = tmp_path / "proj" / "model" / "parts"
    (mine / "textures").mkdir(parents=True)
    (mine / "textures" / "mine.png").write_bytes(b"project texture")
    (mine / "custom.dat").write_text(
        "0 Custom\n0 !TEXMAP START PLANAR 0 0 0 20 0 0 0 20 0 textures/mine.png\n4 16 0 20 0 20 20 0 20 0 0 0 0 0\n0 !TEXMAP END\n")
    mpd = tmp_path / "m.mpd"
    mpd.write_text("0 FILE m.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 custom.dat\n1 4 50 0 0 1 0 0 0 1 0 0 0 1 textured.dat\n")
    mixed = Library([mine.parent, *lib.roots])
    out = tmp_path / "out" / "scene.json"
    data = ldraw_scene.export_scene(mpd, out, mixed)
    assert data["textures"] == ["textures/face.png", "textures/mine.png"]
    assert Path(data["texture_dir"]) == out.parent / "textures"
    assert (Path(data["texture_dir"]) / "textures/mine.png").read_bytes() == b"project texture"
    assert (Path(data["texture_dir"]) / "textures/face.png").is_file()


def test_alpha_only_for_translucent_colours(lib, tmp_path):
    mpd = tmp_path / "t.mpd"
    mpd.write_text("0 FILE t.ldr\n1 47 0 0 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n1 4 40 0 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n")
    data = ldraw_scene.export_scene(mpd, tmp_path / "s.json", lib)
    assert data["alpha"] == {"47": 128 / 255}
