import numpy as np
import pytest
from PIL import Image

import minifig_textures as mt
from legoset.ldraw import Library
from parts import base_part

BOX = "0 box\n4 4 -10 0 -5 10 0 -5 10 20 -5 -10 20 -5\n4 4 -10 0 5 -10 20 5 10 20 5 10 0 5\n"


@pytest.fixture
def project(tmp_path):
    parts = tmp_path / "model" / "parts"
    (parts / "s").mkdir(parents=True)
    (parts / "s" / "3626cs02.dat").write_text("0 stud\n")
    (parts / "mybase.dat").write_text(BOX)
    return tmp_path / "model", Library([tmp_path / "model"])


@pytest.fixture
def photo(tmp_path):
    img = Image.new("RGB", (200, 160), (242, 205, 55))
    for x in (60, 100):
        for dx in range(6):
            for dy in range(6):
                img.putpixel((x + dx, 60 + dy), (0, 0, 0))
    path = tmp_path / "photo.png"
    img.save(path)
    return path


def test_head_part_loads_and_has_texture_on_front_only(project, photo):
    model, lib = project
    path = mt.make_head("Head_Test", photo, (20, 10, 180, 150), model / "parts")
    assert path.name == "head_test.dat"
    faces = lib.faces("head_test.dat")
    textured = [f for f in faces if f[2]]
    assert textured and len(textured) < len(faces)
    assert all(f[2] == "head_test.png" for f in textured)
    assert all(f[0] == "14" for f in faces)
    assert np.mean([f[1][:, 2].mean() for f in textured]) < 0
    assert lib.texture_path("head_test.png").exists()
    assert max(Image.open(lib.texture_path("head_test.png")).size) == 512
    with pytest.raises(ValueError):
        mt.make_head("x", photo, (0, 0, 300, 160), model / "parts")


def test_print_wraps_base_and_bbox_matches_base(project, photo):
    model, lib = project
    path = mt.make_print("Print_Front", "mybase.dat", photo, (0, 0, 200, 160), "front", lib, model / "parts")
    text = path.read_text()
    assert b"\r\n" in path.read_bytes()
    tex = [l for l in text.splitlines() if "!TEXMAP START" in l][0].split()
    p = np.array([float(v) for v in tex[4:13]]).reshape(3, 3)
    box = lib.bbox("mybase.dat")
    assert p[0].tolist() == [box[0][0], box[0][1], box[0][2]]
    assert p[1].tolist() == [box[1][0], box[0][1], box[0][2]]
    assert p[2].tolist() == [box[0][0], box[1][1], box[0][2]]
    faces = lib.faces("print_front.dat")
    assert sum(1 for f in faces if f[2] == "print_front.png") == 1
    back = mt.make_print("print_back", "mybase.dat", photo, (0, 0, 200, 160), "back", lib, model / "parts")
    tex = [l for l in back.read_text().splitlines() if "!TEXMAP START" in l][0].split()
    p = np.array([float(v) for v in tex[4:13]]).reshape(3, 3)
    assert p[0].tolist() == [box[1][0], box[0][1], box[1][2]]
    assert p[1].tolist() == [box[0][0], box[0][1], box[1][2]]
    assert [f[2] for f in lib.faces("print_back.dat")].count("print_back.png") == 1
    with pytest.raises(ValueError):
        mt.make_print("x", "mybase.dat", photo, (0, 0, 200, 160), "side", lib, model / "parts")


def test_base_comment_written(project, photo):
    model, lib = project
    mt.make_head("head_a", photo, (0, 0, 200, 160), model / "parts")
    mt.make_print("print_a", "mybase.dat", photo, (0, 0, 200, 160), "front", lib, model / "parts")
    assert base_part("head_a.dat", lib) == "3626c.dat"
    assert base_part("print_a.dat", lib) == "mybase.dat"


@pytest.fixture
def drawing(tmp_path):
    img = Image.new("RGBA", (100, 80), (0, 0, 0, 0))
    for x in range(40, 60):
        for y in range(30, 50):
            img.putpixel((x, y), (250, 200, 170, 255))      # a pale blush: the photo filter drops it
    path = tmp_path / "drawing.png"
    img.save(path)
    return path


def test_drawn_head_keeps_colours_and_fills_transparency_with_yellow(project, drawing):
    model, lib = project
    mt.make_head("drawn", drawing, None, model / "parts", drawn=True)
    tex = np.asarray(Image.open(lib.texture_path("drawn.png")).convert("RGB")).astype(int)
    assert tex.shape[1] == 512                                    # whole image without a crop
    assert tuple(tex[5, 5]) == mt.YELLOW
    assert np.abs(tex[tex.shape[0] // 2, tex.shape[1] // 2] - (250, 200, 170)).max() < 3
    mt.make_head("filtered", drawing, None, model / "parts")
    tex = np.asarray(Image.open(lib.texture_path("filtered.png")).convert("RGB"))
    assert tuple(tex[tex.shape[0] // 2, tex.shape[1] // 2]) == mt.YELLOW


def test_print_with_transparency_needs_fill(project, drawing):
    model, lib = project
    with pytest.raises(ValueError, match="transparent"):
        mt.make_print("torso_drawn", "mybase.dat", drawing, None, "front", lib, model / "parts")
    red = mt.parse_colour("#C91A09")
    mt.make_print("torso_drawn", "mybase.dat", drawing, None, "front", lib, model / "parts", red)
    tex = np.asarray(Image.open(lib.texture_path("torso_drawn.png")).convert("RGB"))
    assert tuple(tex[0, 0]) == red                                 # not black


def test_cli_drawn_head_without_crop(project, drawing, tmp_path):
    mt.main([str(tmp_path), "head", "cli_face", str(drawing), "--drawn"])
    assert (tmp_path / "model" / "parts" / "cli_face.dat").is_file()
    assert (tmp_path / "model" / "parts" / "textures" / "cli_face.png").is_file()
