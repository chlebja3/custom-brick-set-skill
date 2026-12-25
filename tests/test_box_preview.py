import json

import numpy as np
import pytest
from PIL import Image

import boxkit
import box_preview

BOX = {"w": 170, "h": 150, "d": 50}
COLOURS = {"front": (200, 20, 20), "back": (20, 20, 200), "left": (20, 140, 20), "right": (200, 200, 20),
           "top": (20, 200, 200), "bottom": (100, 100, 100)}


def faces() -> dict:
    return {side: Image.new("RGB", (60, 50), colour) for side, colour in COLOURS.items()}


def dominant(img: Image.Image, colour: tuple) -> float:
    """Share of pixels close to a colour (the studio light and sheen shift it a little)."""
    close = np.abs(np.asarray(img).astype(int) - np.array(colour)).max(axis=2) < 45
    return close.mean()


def test_vertical_edges_stay_vertical():
    img = box_preview.view(faces(), BOX, -18, 6, 2500)
    pixels = np.asarray(img).astype(int)
    red = (pixels[..., 0] - pixels[..., 1] > 120) & (pixels[..., 2] < 80)
    rows = np.where(red.any(axis=1))[0]
    span = rows.max() - rows.min()
    top, bottom = rows.min() + span // 5, rows.max() - span // 5      # clear of the slanted top and bottom edges
    left = [int(np.where(red[row])[0].min()) for row in (top, bottom)]
    assert abs(left[0] - left[1]) <= 1


def test_back_view_shows_back_face():
    front = box_preview.view(faces(), BOX, -18, 6, 2500)
    back = box_preview.view(faces(), BOX, 162, 6, 2500)
    assert dominant(back, COLOURS["back"]) > 0.15 > dominant(front, COLOURS["back"])
    assert dominant(front, COLOURS["front"]) > 0.15 > dominant(back, COLOURS["front"])


def test_sheet_gap_one_pixel_no_crash():
    shots = [box_preview.view(faces(), BOX, yaw, 6, 2500) for yaw in (-18, 162)]
    out = box_preview.sheet(shots)
    plain = box_preview.sheet(shots, gap=0)
    assert out.width == plain.width + 1
    assert out.height == box_preview.CELL[1]


def project_dir(tmp_path, logo) -> tuple:
    box = {"w": 100, "h": 100, "d": 100}
    project = {"box": box, "print_dpi": 150, "logo": logo}
    (tmp_path / "project.json").write_text(json.dumps(project))
    (tmp_path / "art").mkdir()
    boxkit.set_dpi(150)
    size = (boxkit.mm(100 + 2 * boxkit.BLEED),) * 2
    return project, size


def write_art(tmp_path, size, name, colour):
    Image.new("RGB", size, colour).save(tmp_path / "art" / f"{name}.png")


def test_logo_project_reads_preview_variant(tmp_path):
    project, size = project_dir(tmp_path, "logo.png")
    for side in box_preview.VISIBLE:
        write_art(tmp_path, size, side, (255, 0, 0))
        write_art(tmp_path, size, f"{side}_preview", (0, 0, 255))
    assert box_preview.load_faces(tmp_path, project, False)["front"].getpixel((5, 5)) == (0, 0, 255)
    assert box_preview.load_faces(tmp_path, project, True)["front"].getpixel((5, 5)) == (255, 0, 0)
    assert box_preview.load_faces(tmp_path, project, False)["front"].size == tuple(n - 2 * boxkit.mm(boxkit.BLEED) for n in size)


def test_logo_project_without_preview_variant_stops(tmp_path):
    project, size = project_dir(tmp_path, "logo.png")
    for side in box_preview.VISIBLE:
        write_art(tmp_path, size, side, (255, 0, 0))
    with pytest.raises(SystemExit, match=r"front_preview\.png.*--with-logo"):
        box_preview.load_faces(tmp_path, project, False)


def test_project_without_logo_reads_final_art_and_writes_jpg(tmp_path):
    project, size = project_dir(tmp_path, None)
    for side in box_preview.VISIBLE:
        write_art(tmp_path, size, side, (255, 0, 0))
    assert box_preview.main([str(tmp_path)]) == 0
    out = Image.open(tmp_path / "print" / "preview_3d.jpg")
    assert out.format == "JPEG" and out.height == box_preview.CELL[1]


def test_lid_base_view_looks_down_at_the_front():
    lying = box_preview.view(faces(), {**BOX, "style": "lid_base"}, *box_preview.LYING_VIEW)
    standing = box_preview.view(faces(), BOX, -18, 6, 2500)
    assert dominant(lying, COLOURS["front"]) > 0.15
    assert dominant(lying, COLOURS["bottom"]) > 0.01 > dominant(standing, COLOURS["bottom"])   # near wall: the bottom
    assert dominant(lying, COLOURS["back"]) < 0.001


def test_lid_base_seam_is_darker():
    box = {**BOX, "style": "lid_base"}
    with_seam = np.asarray(box_preview.view(faces(), box, *box_preview.LYING_VIEW)).astype(int)
    without = np.asarray(box_preview.view(faces(), box, *box_preview.LYING_VIEW, seam=False)).astype(int)
    darker = (without - with_seam).sum(axis=2) > 60
    assert darker.sum() > 300                  # a visible line along the floor, around the near walls
    rows = np.where(darker.any(axis=1))[0]
    red = np.abs(with_seam - np.array(COLOURS["front"])).max(axis=2) < 45
    assert rows.min() > np.where(red.any(axis=1))[0].mean()       # below the front (the lid top), at the floor


def test_lid_base_loads_bottom_face(tmp_path):
    project, size = project_dir(tmp_path, None)
    project["box"]["style"] = "lid_base"
    for side in ("front", "back", "left", "right", "top", "bottom"):
        write_art(tmp_path, size, side, (255, 0, 0))
    assert set(box_preview.load_faces(tmp_path, project, False)) == {"front", "left", "right", "top", "bottom"}
    (tmp_path / "project.json").write_text(json.dumps(project))
    assert box_preview.main([str(tmp_path)]) == 0
    assert Image.open(tmp_path / "print" / "preview_3d.jpg").height == box_preview.CELL[1]
