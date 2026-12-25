"""The example set examples/park end to end. Needs a real LDraw library: set LDRAW_DIR to its folder (the one
holding parts/ and p/); without it the whole module is skipped, as on CI."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest
from PIL import Image
from pypdf import PdfReader

from conftest import ROOT, SKILL_DIR

LDRAW_DIR = os.environ.get("LDRAW_DIR")
if not LDRAW_DIR:
    pytest.skip("LDRAW_DIR is not set; the example needs an LDraw library", allow_module_level=True)

import build_check  # noqa: E402  (after the skip, so CI without a library never builds anything)
import minifig_parts  # noqa: E402
import preflight  # noqa: E402
import studio_pack  # noqa: E402
from legoset import project  # noqa: E402
from legoset.ldraw import library  # noqa: E402
from legoset.mpd import Model  # noqa: E402
import parts  # noqa: E402
from catalog import Catalog  # noqa: E402
from parts import bom, model_pieces, piece_count, torso_notes  # noqa: E402
from test_catalog import FakeOpener  # noqa: E402

TOOLS = SKILL_DIR / "tools"
SIDES = ("front", "back", "left", "right", "top", "bottom")


def run(script: Path, *args: str) -> str:
    env = {**os.environ, "SKILL_DIR": str(SKILL_DIR)}
    out = subprocess.run([sys.executable, str(script), *args], check=True, capture_output=True, text=True, env=env)
    return out.stdout


@pytest.fixture(scope="module")
def park(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("install")
    (root / "tools").mkdir()
    (root / "tools" / "settings.json").write_text(json.dumps({"ldraw": LDRAW_DIR, "root": str(root)}))
    shutil.copytree(ROOT / "examples" / "park", root / "projects" / "park")
    return root / "projects" / "park"


def test_parts_and_piece_count(park):
    data = project.load(park)
    lib = library(park)
    placed = Model.load(park / data["model"]).placements(lib)
    assert model_pieces(placed, lib) == data["pieces"] == 71     # each torso with its arms and hands is one piece
    counts = bom(placed, lib)                                     # the order keeps arms and hands as parts
    assert piece_count(counts) == 79 and counts[("3818.dat", "4")] == counts[("3818.dat", "25")] == 1
    assert counts[("3820.dat", "14")] == 4 and len(torso_notes(placed, lib)) == 2


def test_order_files_with_mocked_rebrickable_answers(park, tmp_path):
    """parts.py on the park with the hand-written API answers in fixtures/rebrickable (never the network). Most park
    parts are not in those fixtures, so they count as unverified and need unverified_ok."""
    root = tmp_path / "orders_root"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text((park.parent.parent / "tools" / "settings.json").read_text())
    (root / "tools" / "rebrickable_key.txt").write_text("MOCKED\n")
    shutil.copytree(park, root / "projects" / "park")
    project_dir = root / "projects" / "park"
    with pytest.raises(SystemExit, match="--unverified-ok"):
        parts.export(project_dir, catalog=Catalog(root, opener=FakeOpener()))
    parts.export(project_dir, catalog=Catalog(root, opener=FakeOpener()), unverified_ok=True)
    quote_items = json.loads((project_dir / "orders" / "quotes.json").read_text())["items"]
    assert quote_items and all("|" in key for key in quote_items)
    items = ElementTree.fromstring((project_dir / "orders" / "bricklink_wanted.xml").read_text()).findall("ITEM")
    assert items and all(i.findtext("COLOR") for i in items)
    assert (project_dir / "orders" / "pick_a_brick_upload.csv").read_text().startswith("elementId,quantity\n")
    assert "## All parts" in (project_dir / "orders" / "parts_report.md").read_text()
    assert project.load(project_dir)["pieces"] == 71


def test_figure_steps_have_no_arm_step(park):
    data = project.load(park)
    lib = library(park)
    steps = Model.load(park / data["model"]).steps(lib)
    assert len(steps) == 26
    figure = [[p[0] for p in s["new"]] for s in steps if s["model"] == "figure_a.ldr"]
    assert figure == [["73200b.dat", "973.dat", "3818.dat", "3819.dat", "3820.dat", "3820.dat"],
                      ["3626cp01.dat", "3901.dat"]]
    assert len(studio_pack.pack_steps(park / data["model"], lib, studio_pack.models_dir(park))) == len(steps)


def test_example_texts_are_marked_as_example(park):
    data = project.load(park)
    assert data["logo"] is None
    assert "example" in data["texts"]["small_print"].lower()


def test_fit(park):
    out = run(TOOLS / "fit_check.py", str(park))
    assert "Everything fits in the box" in out


@pytest.mark.parametrize("style, pages", [("end_flaps", 2), ("push_tab", 2), ("lid_base", 4)])
def test_box_art_net_and_preview(park, style, pages):
    data = project.load(park)
    data["box"]["style"] = style
    data["print"] = {"perforation": True}
    project.save(park, data)
    if not (park / "art" / "front.png").exists():
        for script in ("compose_front.py", "compose_back.py", "compose_sides.py"):
            run(park / "scripts" / script)
    assert all((park / "art" / f"{side}.png").exists() for side in SIDES)
    run(TOOLS / "box_net.py", str(park))
    run(TOOLS / "box_preview.py", str(park))
    assert "Everything fits in the box" in run(TOOLS / "fit_check.py", str(park))
    assert len(PdfReader(park / "print" / "box.pdf").pages) == pages
    assert (park / "print" / "box.pdf").stat().st_size > 10_000
    assert (park / "print" / "preview_3d.jpg").stat().st_size > 10_000


def test_box_geometry_textures(park):
    """The viewer's textures of the real example art stay small enough for the browser."""
    test_box_art_net_and_preview(park, "end_flaps", 2)
    run(TOOLS / "box_net.py", str(park), "--geometry")
    out = park / "studio" / "box"
    textures = sorted(out.glob("*.jpg"))
    assert len(textures) == 4 and len(list(out.glob("*.json"))) == 3
    for path in textures:
        assert max(Image.open(path).size) <= 2048 and path.stat().st_size < 600_000, path.name


def test_box_print_fallbacks(park):
    """The copy-shop job files, the dimensioned net and the A4 fallback of the real example art."""
    test_box_art_net_and_preview(park, "end_flaps", 2)
    out = run(TOOLS / "box_net.py", str(park), "--dimensioned", "--a4")
    assert "too big" not in out                                 # every side of the example fits A4
    jobs = sorted(p.name for p in (park / "print").glob("[AB]_*.pdf"))
    assert jobs == ["A_box_CARD_350g_2pcs.pdf", "B_template_PAPER_80g_1pc.pdf"]
    assert len(list((park / "print" / "dimensioned").glob("net_*.png"))) == 5
    assert sorted(p.name for p in (park / "print" / "a4").iterdir()) == [
        "box_panels_A4.pdf", "net_template_A4_1to1.pdf", "net_template_A4_tiles.png"]


@pytest.mark.parametrize("style", ["end_flaps", "lid_base"])
def test_instructions_and_preflight(park, style):
    test_box_art_net_and_preview(park, style, 4 if style == "lid_base" else 2)
    if not (park / "print" / "instructions.pdf").exists():
        out = run(TOOLS / "instructions.py", str(park), "--dpi", "100", "--a4")
        assert "Booklet of" in out and "sheet 1: outside" in out          # the hand-binding nesting order
        assert len(list((park / "print" / "a4").glob("booklet_A4_*.pdf"))) == 3
    assert (park / "print" / "instructions.pdf").exists() and (park / "print" / "instructions_imposed.pdf").exists()
    # the booklet was built at a draft 100 dpi on purpose, so only that sharpness complaint may remain; the model
    # itself can be built (test_the_park_can_be_built), so no "set.mpd:" line
    problems = preflight.check(park)
    assert problems
    assert all("only 100 dpi" in p for p in problems)
    assert not any(p.startswith("set.mpd: ") for p in problems)


def test_the_park_can_be_built(park):
    """No parts inside each other and nothing floating: the hedge stands along the back edge, off the path."""
    assert build_check.check(park) == []


def test_pack_for_the_studio(park):
    data = project.load(park)
    got = studio_pack.pack(park / data["model"], library(park), studio_pack.models_dir(park))
    assert got["bytes"] < 15_000_000 and got["parts"] == len(Model.load(park / data["model"]).placements(library(park)))
    names, refs = set(), set()
    for raw in got["path"].read_text(encoding="utf-8").splitlines():
        t = raw.split()
        if t[:2] == ["0", "FILE"]:
            names.add(" ".join(t[2:]))
        elif t[:1] == ["1"]:
            refs.add(" ".join(t[14:]))
    assert refs <= names
    assert got["path"].read_text(encoding="utf-8").startswith("0 FILE ")      # LDrawLoader's root is line 0
    assert any(n.startswith("48/") or n.startswith("s/") for n in names)


def test_figures_shortlist_for_the_studio(park):
    out = run(TOOLS / "minifig_parts.py", str(park), "shortlist")
    assert "Walker, Gardener" in out
    people = json.loads((park / "studio" / "manifest.json").read_text())["tabs"]["figures"]["people"]
    assert set(people) == {"Walker", "Gardener"}
    for person in people.values():
        assert (park / person["photo"]).stat().st_size < 150_000
        assert all((park / c["file"]).is_file() for slot in person["slots"].values() for c in slot if not c.get("empty"))
        assert person["slots"]["extra"][0]["id"] == "X0"                       # nothing in hand, for everyone


def test_preview_lines_match_the_example_figures(park):
    """The LDraw lines preview writes beside a figure's picture are the example model's figure sub-build."""
    spec = {"hair": ["3901", "70"], "head": ["3626cp01", "14"], "torso": ["973", "4"], "legs": ["73200b", "1"]}
    text = (ROOT / "examples" / "park" / "model" / "set.mpd").read_text().split("0 FILE figure_a.ldr")[1]
    model = {t for t in text.split("0 FILE")[0].splitlines() if t.startswith("1 ")}
    assert set(minifig_parts.figure_lines(library(park), spec)) == model


@pytest.mark.parametrize("part, grip", [
    ("30162.dat", (6, 0, -0.5)),       # binoculars: no bar along y, so the middle of one eyepiece tube (along z)
    ("3837.dat", (0, 0, 0)),           # shovel: the handle runs through the origin
    ("3899.dat", (0, 11, 20)),         # cup: the middle of its side handle
    ("79736.dat", (0, -20, 20)),       # watering can: the middle of its top handle
])
def test_park_extras_are_held_by_their_bar(park, part, grip):
    """The real parts of the example's extras: where the hand holds them."""
    assert np.allclose(minifig_parts.grip_point(library(park), part), grip)


def test_box_art_uses_the_blender_renders(park):
    """The example's box is made from the committed Blender renders, not from raster previews."""
    out = "".join(run(park / "scripts" / s) for s in ("compose_front.py", "compose_back.py", "compose_sides.py"))
    assert "Blender render" in out and "raster preview" not in out
    for name in ("hero", "back", "left", "right", "figure_a", "figure_b", "play_bench", "play_cat", "play_lamp"):
        assert f"{name}: Blender render" in out


def test_box_art_falls_back_to_raster_without_renders(park):
    copy = park.parent / "park_without_renders"            # in the same install, so it finds the LDraw library
    shutil.copytree(park, copy, ignore=shutil.ignore_patterns("art", "print", "studio"))
    for path in (copy / "renders").glob("*.*"):
        if path.suffix in (".jpg", ".png"):
            path.unlink()
    out = "".join(run(copy / "scripts" / s) for s in ("compose_front.py", "compose_back.py", "compose_sides.py"))
    assert ": Blender render" not in out
    for name in ("hero", "back", "left", "right", "figure_a", "figure_b", "play_bench", "play_cat", "play_lamp"):
        assert f"{name}: raster preview" in out
    for side in ("front", "back", "left", "right", "top", "bottom"):
        assert Image.open(copy / "art" / f"{side}.png").size == Image.open(park / "art" / f"{side}.png").size
