"""review.py: the photo side by side with the model, and close-ups of every place where things meet."""
import json
import os
import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

import review
from conftest import ROOT
from legoset.ldraw import Library, library
from legoset.mpd import Model
from minifig_parts import figure, ldraw_line, matrix

FIXTURE_LDRAW = Path(__file__).parent / "fixtures" / "ldraw"
LDRAW_DIR = os.environ.get("LDRAW_DIR")
SPEC = {"hair": ["9001", 0], "head": ["9002", 14], "torso": ["9003", 4], "legs": ["9004", 1], "accessory": ["9011", 71]}


def line(part: str, x: float = 0, y: float = 0, z: float = 0, colour: str = "4") -> str:
    return f"1 {colour} {x:g} {y:g} {z:g} 1 0 0 0 1 0 0 0 1 {part}"


def make_project(root: Path, ldraw: Path, model_lines: list) -> Path:
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"ldraw": str(ldraw)}))
    proj = root / "projects" / "test"
    (proj / "model").mkdir(parents=True)
    (proj / "photos").mkdir()
    (proj / "project.json").write_text(json.dumps({"model": "model/set.mpd"}))
    (proj / "model" / "set.mpd").write_text("\n".join(model_lines) + "\n")
    Image.new("RGB", (600, 400), (150, 200, 140)).save(proj / "photos" / "scene.jpg")
    return proj


def scene(lib: Library, blocker: bool = False) -> list:
    """A figure (its fixture legs are short) holding a mug on a floor block, a cat block, a loose small plate and optionally a block before the face."""
    lines = ["0 FILE main.ldr", "0 Test scene", line("box2x2.dat", 0, 0, 0, "2"), line("box2x2.dat", 80, 0, 0, "2"),
             "1 16 0 20 0 1 0 0 0 1 0 0 0 1 fig.ldr", line("9031.dat", 80, 0, 0, "71"),
             line("plate1x1.dat", -60, -8, 60, "14")]
    if blocker:
        lines.append(line("box2x2.dat", 0, -84, -60, "1"))
    lines += ["0 FILE fig.ldr", "0 Figure"]
    lines += [ldraw_line(part, colour, matrix((0, -72, 0)) @ m) for part, colour, m in figure(lib, SPEC)]
    return lines


@pytest.fixture
def proj(tmp_path, lib) -> Path:
    return make_project(tmp_path, FIXTURE_LDRAW, scene(lib))


def test_camera_angles(tmp_path):
    cam = tmp_path / "cam.json"
    cam.write_text(json.dumps({"eye": [0, 0, -500], "at": [0, 0, 0]}))
    assert np.allclose(review.camera_angles(cam), (0, 0))
    cam.write_text(json.dumps({"eye": [500, -500, 0], "at": [0, 0, 0]}))      # from the right side, from above
    assert np.allclose(review.camera_angles(cam), (90, 45))
    assert review.view_words(90, 45) == "from the right side, from above"
    assert review.view_words(-30, 5) == "from the front left, at eye level"


def test_render_is_not_mirrored(lib):
    """Seen from the front (yaw 0), a part at -x is on the left of the picture, as in a photo taken from the front."""
    red = ("plate1x1.dat", "4", matrix((-60, 0, 0)))
    blue = ("plate1x1.dat", "1", matrix((60, 0, 0)))
    img = np.asarray(review.render_view([red, blue], lib, 0, 0, 200)).astype(int)
    reds = np.argwhere((img[..., 0] > 150) & (img[..., 2] < 80))[:, 1]
    blues = np.argwhere((img[..., 2] > 150) & (img[..., 0] < 80))[:, 1]
    assert reds.mean() < blues.mean()
    img = np.asarray(review.render_view([red, blue], lib, 180, 0, 200)).astype(int)     # from the back: swapped
    reds = np.argwhere((img[..., 0] > 150) & (img[..., 2] < 80))[:, 1]
    blues = np.argwhere((img[..., 2] > 150) & (img[..., 0] < 80))[:, 1]
    assert reds.mean() > blues.mean()


def test_photo_compare(proj):
    review.main([str(proj), "photo-compare", "--photo", "photos/scene.jpg", "--yaw", "20", "--pitch", "15"])
    out = proj / "renders" / "review" / "photo_scene_set.png"
    img = Image.open(out)
    assert img.height == 400 + review.BAND + review.GAP
    assert img.width > 600 + 2 * review.GAP                       # the photo, then the model beside it
    with pytest.raises(SystemExit, match="--yaw"):
        review.main([str(proj), "photo-compare", "--photo", "photos/scene.jpg"])
    with pytest.raises(SystemExit, match="not both"):
        review.main([str(proj), "photo-compare", "--photo", "photos/scene.jpg", "--camera", "c.json", "--yaw", "3"])


def test_figures_and_spots(proj):
    lib = library(proj)
    placed = Model.load(proj / "model" / "set.mpd").placements(lib)
    figs = review.figures(lib, placed)
    assert len(figs) == 1
    fig = figs[0]
    assert review.figure_label(fig) == "fig.ldr"
    assert placed[fig["head"]][0] == "9002.dat" and placed[fig["legs"]][0] == "9004.dat"
    assert set(fig["hands"]) == {"right", "left"}
    spots = {s["title"]: s for s in review.spots(lib, placed, figs)}
    hand = spots["fig.ldr: right hand"]
    assert [placed[i][0] for i in hand["parts"]] == ["3820.dat", "9011.dat"]      # the held mug
    assert "fig.ldr: left hand" not in spots                                       # holds and touches nothing
    assert spots["fig.ldr: feet or seat"]["lines"] == ["on: Brick 2 x 2 (Green)"]
    assert any(t.startswith("Animal: Animal Cat Test Block") for t in spots)
    assert "Small item in the main model at x -60, z 60" in spots


def test_closeups_write_sheets(proj, capsys):
    review.main([str(proj), "closeups"])
    out = capsys.readouterr().out
    sheet = Image.open(proj / "renders" / "review" / "closeups_set.png")
    assert sheet.height == review.BAND + 4 * (review.TILE + review.GAP)          # hand, feet, cat, small plate
    assert (proj / "renders" / "review" / "faces_set.png").exists()
    assert "the default view" in out and "1. fig.ldr: 100% of the head seen, visible" in out


def test_closeups_flag_a_hidden_face(tmp_path, lib, capsys):
    proj = make_project(tmp_path, FIXTURE_LDRAW, scene(lib, blocker=True))
    review.main([str(proj), "closeups", "--yaw", "0", "--pitch", "0"])
    assert "PARTLY HIDDEN" in capsys.readouterr().out


def test_closeups_flag_a_face_turned_away(proj, capsys):
    review.main([str(proj), "closeups", "--yaw", "180", "--pitch", "10"])
    assert "FACE TURNED AWAY" in capsys.readouterr().out


@pytest.mark.skipif(not LDRAW_DIR, reason="needs a real LDraw library (LDRAW_DIR)")
def test_park_example(tmp_path, capsys):
    root = tmp_path / "install"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"ldraw": LDRAW_DIR}))
    proj = root / "projects" / "park"
    shutil.copytree(ROOT / "examples" / "park", proj)
    Image.new("RGB", (900, 600), (150, 200, 140)).save(proj / "photos" / "scene.jpg")
    review.main([str(proj), "closeups"])
    out = capsys.readouterr().out
    assert "renders/cam_hero.json: from the front right" in out
    for text in ("figure_a.ldr: feet or seat", "figure_b.ldr: feet or seat", "Animal: Animal Cat Sitting"):
        assert text in out
    assert "figure_a.ldr: 100% of the head seen, visible" in out
    review.main([str(proj), "photo-compare", "--photo", "photos/scene.jpg", "--camera", "renders/cam_hero.json"])
    assert Image.open(proj / "renders" / "review" / "photo_scene_set.png").height == 600 + review.BAND + review.GAP


# ---------------------------------------------------------------------- look: is a picture good enough to show?


def bricks(w: int = 400, h: int = 300, bg: tuple | None = None, gain: float = 1.0, cast: tuple = (0, 0, 0),
           noise: float = 0.0, blur: float = 0.0, box: tuple = (100, 60, 300, 250)) -> Image.Image:
    """A synthetic render: five shaded blocks (red, grey, white, yellow, dark grey) on a transparent background (or
    on `bg`), made brighter (gain), tinted (cast), grainy (noise) or soft (blur)."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0) if bg is None else (*bg, 255))
    draw = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    step = (x1 - x0) // 5
    for i, colour in enumerate([(180, 30, 30), (150, 150, 150), (215, 215, 212), (230, 190, 20), (60, 60, 60)]):
        top = y0 + (i % 2) * 20
        draw.rectangle([x0 + i * step, top, x0 + (i + 1) * step - 4, y1], fill=colour)
        draw.rectangle([x0 + i * step, top, x0 + (i + 1) * step - 4, top + 12], fill=tuple(min(255, v + 25) for v in colour))
    pixels = np.asarray(img).astype(float)
    rgb = pixels[..., :3] * gain + np.array(cast) + np.random.default_rng(1).normal(0, noise, pixels[..., :3].shape)
    pixels[..., :3] = np.clip(rgb, 0, 255)
    out = Image.fromarray(pixels.astype(np.uint8), "RGBA")
    if blur:
        out = out.filter(ImageFilter.GaussianBlur(blur))
    return out if bg is None else out.convert("RGB")


def look_at(tmp_path: Path, img: Image.Image, *args: str) -> tuple:
    """(exit code, printed text) of review.py look on the picture."""
    path = tmp_path / "shot.png"
    img.save(path)
    try:
        review.main(["look", str(path), *args])
        code = 0
    except SystemExit as stop:
        code = stop.code
    return code, path


def test_look_good_picture(tmp_path, capsys):
    code, path = look_at(tmp_path, bricks(), "--final")
    out = capsys.readouterr().out
    assert code == 0, out
    assert "WARNING" not in out and "Nothing measurable looks off" in out
    assert "measured on the subject (alpha channel)" in out and "Subject touches the edges: none." in out
    sheet = Image.open(tmp_path / "shot_look.png")
    assert sheet.width > 2 * review.LOOK_HEIGHT * 4 // 3 and str(tmp_path / "shot_look.png") in out
    code, _ = look_at(tmp_path, bricks(bg=(235, 240, 250)))          # the same on a plain light background
    out = capsys.readouterr().out
    assert code == 0 and "plain background" in out, out


@pytest.mark.parametrize("img, args, words", [
    (bricks(gain=1.6), (), "is blown out"),
    (bricks(gain=0.25), (), "too dark"),
    (bricks(cast=(18, 0, -18)), (), "look yellow/warm"),
    (bricks(box=(250, 60, 420, 250)), (), "touches the right edge"),
    (bricks(box=(180, 130, 230, 170)), (), "small in the frame"),
    (bricks(blur=4), (), "soft or blurry"),
    (bricks(bg=(128, 128, 128)), (), "grey studio void"),
    (bricks(noise=8), ("--final",), "grainy"),
])
def test_look_warns(tmp_path, capsys, img, args, words):
    code, _ = look_at(tmp_path, img, *args)
    out = capsys.readouterr().out
    assert code == 1
    warnings = [line for line in out.splitlines() if line.startswith("WARNING")]
    assert any(words in line for line in warnings), out


def test_look_grain_warns_only_for_finals(tmp_path, capsys):
    code, _ = look_at(tmp_path, bricks(noise=8))
    out = capsys.readouterr().out
    assert code == 0 and "a draft may be grainy" in out, out


def test_look_light_fringe(tmp_path, capsys):
    img = bricks(bg=None)
    pixels = np.asarray(img).copy()
    ring = np.zeros(pixels.shape[:2], bool)
    ring[56:58, 96:304] = True                                          # a soft white edge left from a cut-out
    pixels[ring] = (255, 255, 255, 120)
    code, _ = look_at(tmp_path, Image.fromarray(pixels, "RGBA"))
    assert code == 1 and "light fringe (halo)" in capsys.readouterr().out


def test_look_box_side(tmp_path, capsys):
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "project.json").write_text(json.dumps({"box": {"w": 230, "h": 170, "d": 60}}))
    side = Image.new("RGB", (929, 693), (40, 120, 200))                  # 236 x 176 mm with bleed at 100 dpi
    ImageDraw.Draw(side).text((400, 300), "Sunny Park", fill="white")
    code, _ = look_at(tmp_path, side, "--box-side", "front", "--project", str(proj))
    out = capsys.readouterr().out
    assert code == 0 and "differ by 0.0%; 100 dpi" in out and "cyan line" in out, out
    ImageDraw.Draw(side).rectangle([100, 100, 300, 200], fill=(255, 0, 255))
    code, _ = look_at(tmp_path, side.resize((800, 800)), "--box-side", "front", "--project", str(proj))
    out = capsys.readouterr().out
    assert code == 1 and "magenta placeholder is still" in out and "does not have the proportions" in out, out
    assert "Blown-out highlights: 0.0%" in out                         # magenta is no blown-out highlight
    with pytest.raises(SystemExit, match="needs --project"):
        review.main(["look", str(tmp_path / "shot.png"), "--box-side", "front"])


def test_help_lists_look(capsys):
    with pytest.raises(SystemExit):
        review.main(["--help"])
    usage = capsys.readouterr().out.split("\n\n")[0]
    assert "photo-compare,closeups" in usage and "look IMAGE" in usage
