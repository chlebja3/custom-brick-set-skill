from pathlib import Path

import numpy as np
import pytest

from legoset.ldraw import Library

FIXTURE = Path(__file__).parent / "fixtures" / "ldraw"


def test_bbox_box2x2(lib):
    assert np.allclose(lib.bbox("box2x2.dat"), [[-20, 0, -20], [20, 24, 20]])


def test_colour_inherit_16(lib):
    assert {f[0] for f in lib.faces("box2x2.dat")} == {"4"}
    assert {f[0] for f in lib.faces("plate1x1.dat")} == {"16"}


def test_backslash_and_case_in_refs(lib):
    # box2x2 refers to "S\Cube.DAT"
    assert len(lib.faces("BOX2X2.dat")) == 6


def test_unknown_part_raises_with_name(lib):
    with pytest.raises(FileNotFoundError, match="nope.dat"):
        lib.faces("nope.dat")


def test_texmap_only_front_faces(lib):
    front, back = lib.faces("textured.dat")
    assert front[2] == "textures/face.png" and front[3].shape == (4, 2)
    assert back[2] is None and back[3] is None
    assert np.allclose(front[3], [[0, 0], [1, 0], [1, 1], [0, 1]])


def test_project_parts_shadow_library(lib, tmp_path):
    (tmp_path / "parts").mkdir()
    (tmp_path / "parts" / "plate1x1.dat").write_text("0 Custom\n3 4 0 0 0 1 0 0 0 1 0\n")
    shadow = Library([tmp_path, FIXTURE])
    assert len(shadow.faces("plate1x1.dat")) == 1
    assert shadow.title("plate1x1.dat") == "Custom"
    assert len(lib.faces("plate1x1.dat")) == 6


def test_edges(lib):
    hard, cond = lib.edges("box2x2.dat")
    assert hard.shape == (1, 2, 3) and cond.shape == (1, 4, 3)
    assert np.allclose(hard[0], [[-20, 0, -20], [20, 0, -20]])


def test_title_category_colours_texture(lib):
    assert lib.title("box2x2.dat") == "Brick 2 x 2"
    assert lib.category("box2x2.dat") == "Brick"
    assert lib.category("plate1x1.dat") == "Plate"
    colours = lib.colours()
    assert colours["4"]["rgb"] == (0xC9, 0x1A, 0x09)
    assert colours["4"]["edge"] == (0x33, 0x33, 0x33)
    assert colours["4"]["alpha"] == 255 and colours["47"]["alpha"] == 128
    assert lib.texture_path("textures/face.png").exists()


def _write_part(root: Path, name: str, text: str) -> None:
    (root / "parts").mkdir(exist_ok=True)
    (root / "parts" / name).write_text(text)


def test_texmap_next_fallback_and_hidden_geometry(tmp_path):
    """NEXT textures one line; FALLBACK geometry is skipped; `0 !:` geometry is read (the TEXMAP spec)."""
    front = "4 16 0 20 0 20 20 0 20 0 0 0 0 0"
    _write_part(tmp_path, "next.dat", "0 Next\n0 !TEXMAP NEXT PLANAR 0 0 0 20 0 0 0 20 0 a.png\n"
                f"{front}\n{front}\n")
    _write_part(tmp_path, "fallback.dat", "0 Fallback\n0 !TEXMAP START PLANAR 0 0 0 20 0 0 0 20 0 a.png\n"
                f"0 !: {front}\n0 !TEXMAP FALLBACK\n3 16 0 0 0 1 0 0 0 1 0\n0 !TEXMAP END\n")
    lib = Library([tmp_path])
    assert [f[2] for f in lib.faces("next.dat")] == ["a.png", None]
    faces = lib.faces("fallback.dat")
    assert len(faces) == 1 and faces[0][2] == "a.png"


def test_texmap_cylindrical_and_spherical(tmp_path):
    """The picture's middle lands where p3 (cylinder) or p2 (sphere) says, upright, its right to the viewer's right."""
    quad = "4 16 -1 -9 -10 1 -9 -10 1 -11 -10 -1 -11 -10"          # a small face at the front (-z), wound outward
    _write_part(tmp_path, "cyl.dat", f"0 Cyl\n0 !TEXMAP START CYLINDRICAL 0 0 0 0 -20 0 0 0 -10 180 c.png\n{quad}\n")
    _write_part(tmp_path, "sph.dat", f"0 Sph\n0 !TEXMAP START SPHERICAL 0 -10 0 0 -10 -10 10 -10 0 180 90 s.png\n{quad}\n")
    lib = Library([tmp_path])
    for part in ("cyl.dat", "sph.dat"):
        (face,) = lib.faces(part)
        assert face[2] in ("c.png", "s.png")
        assert np.allclose(face[3].mean(0), [0.5, 0.5], atol=0.02)
        assert face[3][1][0] > face[3][0][0]                     # +x is further right on the picture
        assert face[3][3][1] > face[3][0][1]                     # higher up (-y) is higher on the picture (v up)


def test_texmap_reaches_referenced_parts_and_mirrors(tmp_path):
    """A print wrapping a part (a shirt over a torso) textures the referenced part's faces; a mirroring placement
    turns the facing test round, so the picture still lands on the outside."""
    _write_part(tmp_path, "body.dat", "0 Body\n4 16 0 20 0 20 20 0 20 0 0 0 0 0\n")
    _write_part(tmp_path, "print.dat", "0 Print\n0 !TEXMAP START PLANAR 0 0 0 20 0 0 0 20 0 p.png\n"
                "1 16 0 0 0 1 0 0 0 1 0 0 0 1 body.dat\n0 !TEXMAP END\n")
    _write_part(tmp_path, "mirror.dat", "0 Mirror\n0 !TEXMAP START PLANAR 0 0 0 20 0 0 0 20 0 p.png\n"
                "1 16 20 0 0 -1 0 0 0 1 0 0 0 1 body.dat\n0 !TEXMAP END\n")
    lib = Library([tmp_path])
    assert lib.faces("print.dat")[0][2] == "p.png"
    assert lib.faces("mirror.dat")[0][2] == "p.png"
