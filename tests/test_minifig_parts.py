import json
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import minifig_parts as mp
from legoset.ldraw import Library, parse_ref
from test_studio_pack import assert_root_first

FIXTURE_LDRAW = Path(__file__).parent / "fixtures" / "ldraw"


@pytest.fixture
def index(lib):
    return mp.build_index(lib)


def test_search_all_words(lib, index):
    assert [r["part"] for r in mp.search(lib, "hair", ["PONY", "hair"], index=index)] == ["9001.dat"]
    assert mp.search(lib, "hair", ["ponytail", "smile"], index=index) == []
    assert mp.search(lib, "head", ["smile"], index=index)[0]["title"] == "Minifig Head with Smile"


def test_kinds_by_title(index):
    kinds = {p: v["kind"] for p, v in index.items()}
    assert kinds["9001.dat"] == "hair"
    assert kinds["9002.dat"] == "head"
    assert kinds["9003.dat"] == "torso"
    assert kinds["9004.dat"] == "legs"
    assert kinds["3818.dat"] == "accessory"
    assert "9006.dat" not in kinds
    assert mp.kind_of("Minifig Headdress Hood", "") == "headwear"
    assert mp.kind_of("Minifig Head", "") == "head"
    assert mp.kind_of("Animal Cat", "") == "animal"


def test_unknown_kind_fails(lib, index):
    with pytest.raises(SystemExit, match="hair"):
        mp.search(lib, "wings", ["x"], index=index)


def test_index_cache(lib, tmp_path):
    cache = tmp_path / "minifig_index.json"
    first = mp.load_index(lib, cache)
    assert cache.is_file() and first == mp.load_index(lib, cache)
    cache.write_text(cache.read_text().replace("Ponytail", "Cached"))
    assert "Cached" in mp.load_index(lib, cache)["9001.dat"]["title"]
    lib.roots.append(tmp_path)
    assert "Cached" not in mp.load_index(lib, cache)["9001.dat"]["title"]


def test_figure_offsets(lib):
    spec = {"hair": ["9001.dat", "70"], "head": ["9002.dat", "14"], "torso": ["9005.dat", "4"],
            "legs": ["9004.dat", "1"], "accessory": ["3820.dat", "0"]}
    placed = {p: (c, m) for p, c, m in mp.figure(lib, spec)}
    assert placed["9002.dat"][1][1, 3] == -24 and placed["9001.dat"][1][1, 3] == -24
    assert placed["9005.dat"][1][1, 3] == 0 and placed["9004.dat"][1][1, 3] == 32
    assert "3818.dat" not in placed        # the torso already carries its arms
    assert np.allclose(placed["3820.dat"][1], mp.GRIP_M)          # no bar: its origin goes to the clip centre


# The right hand's C-clip in the hand's frame, from the !HELP lines of the real 3820.dat: centre and axis direction.
CLIP_CENTRE = np.array([0, -0.8229, -9.8948])
CLIP_AXIS = np.array([0, 0.968148, 0.25038])


def clip_in_figure() -> tuple:
    """(centre, unit axis) of the right hand's clip in figure coordinates."""
    centre = (mp.HAND_R_M @ np.r_[CLIP_CENTRE, 1])[:3]
    axis = mp.HAND_R_M[:3, :3] @ CLIP_AXIS
    return centre, axis / np.linalg.norm(axis)


def test_grip_points(lib):
    assert np.allclose(mp.grip_point(lib, "9010.dat"), 0)            # a bar through the origin: LDraw's convention
    assert np.allclose(mp.grip_point(lib, "9011.dat"), (16, -10, 0))  # a mug: the middle of its side handle
    assert np.allclose(mp.grip_point(lib, "9012.dat"), 0)            # no bar at all: the origin (fallback)
    upright = [[b for b in mp.bars(lib, p) if abs(b[2][1]) > 0.98] for p in ("9010.dat", "9011.dat", "9012.dat")]
    assert [len(b) for b in upright] == [1, 1, 0]                     # too short: no
    assert len(mp.bars(lib, "9011.dat")) == 2                         # the mug's sideways rod is a bar too...
    assert np.allclose(mp.grip(lib, "9011.dat")[1], (0, 1, 0))       # ...but a bar along y wins


def test_cone_is_held_by_its_shaft_below_the_origin(lib):
    """A shaft on the y axis that does not reach the origin (the cone's rim is at the origin): the hand holds the
    shaft, so the cone stands above the hand instead of hanging through it."""
    assert np.allclose(mp.grip_point(lib, "9020.dat"), (0, 26, 0))
    spec = {"head": ["9002.dat", "14"], "torso": ["9005.dat", "4"], "legs": ["9004.dat", "1"],
            "accessory": ["9020.dat", "0"]}
    m = next(m for p, _, m in mp.figure(lib, spec) if p == "9020.dat")
    rim, shaft = (m @ np.r_[0, 0, 0, 1])[:3], (m @ np.r_[0, 26, 0, 1])[:3]
    assert rim[1] < shaft[1] - 10                                    # LDraw -y is up: the rim is above the grip


def test_book_without_a_bar_points_out_of_the_clip(lib):
    """No bar at all: held at the origin (the spine), its pages turned out of the clip's opening, not into the arm."""
    m = mp.matrix(*mp.CLIP) @ mp.held(lib, "9021.dat")
    assert np.allclose((m @ np.r_[0, 0, 0, 1])[:3], CLIP_CENTRE, atol=1e-6)
    pages = mp.matrix(*mp.CLIP)[:3, :3].T @ ((m @ np.r_[0, 0, 30, 1])[:3] - CLIP_CENTRE)
    assert pages[2] < -25 and abs(pages[0]) < 1e-6


def test_accessory_top_sits_on_the_accessory(lib):
    """An accessory_top (the scoops on an ice cream cone) goes on the accessory's origin: the accessory's own matrix,
    raised by how far the top reaches below its origin (3 LDU for the fixture)."""
    spec = {"head": ["9002.dat", "14"], "torso": ["9005.dat", "4"], "legs": ["9004.dat", "1"],
            "accessory": ["9020", "14"], "accessory_top": ["9022", "4"]}
    placed = {p: (c, m) for p, c, m in mp.figure(lib, spec)}
    assert placed["9022.dat"][0] == "4"
    assert np.allclose(placed["9022.dat"][1], placed["9020.dat"][1] @ mp.at(-3))
    del spec["accessory"]
    with pytest.raises(SystemExit, match="accessory_top"):
        mp.figure(lib, spec)


def test_preview_writes_the_figure_as_ldraw_lines(lib, tmp_path):
    """preview writes NAME.ldr beside NAME.png: every part of figure(), the origin under the feet, the top included."""
    spec = {"head": ["9002.dat", "14"], "torso": ["9005.dat", "4"], "legs": ["9004.dat", "1"],
            "accessory": ["9020", "14"], "accessory_top": ["9022", "4"]}
    out = mp.figure_preview(lib, spec, tmp_path / "anna.png")
    lines = out.with_suffix(".ldr").read_text().splitlines()
    assert len(lines) == len(mp.figure(lib, spec))
    refs = {parse_ref(t.split())[2]: parse_ref(t.split())[1] for t in lines}
    assert refs["9005.dat"][1, 3] == -mp.FEET and refs["9004.dat"][1, 3] == mp.LEGS_OFFSET - mp.FEET
    assert np.allclose(refs["9022.dat"], refs["9020.dat"] @ mp.at(-3))


def test_binoculars_are_held_by_one_tube(lib):
    """No bar along y: the hand holds one of the two bar-sized tubes along z, the other tube out of the clip's
    opening. A quarter-round edge in another direction is not a bar."""
    found = mp.bars(lib, "9019.dat")
    assert sorted(round(c[0]) for c, _, _, _ in found) == [-6, 6]
    point, axis = mp.grip(lib, "9019.dat")
    assert abs(point[0]) == 6 and np.allclose(point[1:], (0, 0)) and np.allclose(abs(axis), (0, 0, 1))
    m = mp.matrix(*mp.CLIP) @ mp.held(lib, "9019.dat")             # the part in the hand's frame
    grip = (m @ np.r_[point, 1])[:3]
    assert np.allclose(grip, CLIP_CENTRE, atol=1e-6)
    assert abs((m[:3, :3] @ axis) @ CLIP_AXIS) > 0.99999             # the tube along the clip axis
    other = (mp.matrix(*mp.CLIP) @ mp.held(lib, "9019.dat") @ np.r_[-point[0], 0, point[2], 1])[:3]
    clip_frame = mp.matrix(*mp.CLIP)[:3, :3].T @ (other - CLIP_CENTRE)
    assert clip_frame[2] < -11 and abs(clip_frame[0]) < 0.4 * -clip_frame[2]   # the other tube out of the opening


@pytest.mark.parametrize("part", ["9010.dat", "9011.dat", "9012.dat"])
def test_accessory_grip_lies_on_the_clip_axis(lib, part):
    spec = {"head": ["9002.dat", "14"], "torso": ["9005.dat", "4"], "legs": ["9004.dat", "1"],
            "accessory": [part, "0"]}
    m = next(m for p, _, m in mp.figure(lib, spec) if p == part)
    centre, axis = clip_in_figure()
    grip = (m @ np.r_[mp.grip_point(lib, part), 1])[:3]
    assert np.linalg.norm(grip - centre) < 0.01                      # the grip point sits in the clip's centre
    bar = m[:3, :3] @ np.array([0, 1, 0])                            # the accessory's bar direction (its y axis)
    assert abs(bar @ axis) / np.linalg.norm(bar) > 0.99999           # ...along the clip axis
    for t in (-10, 10):                                              # so the whole bar lies on that axis
        point = (m @ np.r_[mp.grip_point(lib, part) + (0, t, 0), 1])[:3]
        assert np.linalg.norm(np.cross(point - centre, axis)) < 0.01
    assert np.allclose(m[:3, :3] @ m[:3, :3].T, np.eye(3), atol=2e-3)   # not scaled (HAND_R is rounded)


def test_container_body_points_out_of_the_clip(lib):
    held = mp.held(lib, "9011.dat")
    box = lib.bbox("9011.dat")
    body = (mp.matrix(*mp.CLIP) @ held @ np.r_[(box[0] + box[1]) / 2, 1])[:3] - CLIP_CENTRE   # in the hand's frame
    clip = mp.matrix(*mp.CLIP)[:3, :3].T @ body
    assert clip[2] < -10 and abs(clip[0]) < 0.01                     # through the clip's opening (-z), not into the arm


def test_bare_torso_gets_arms_and_hands(lib):
    spec = {"head": ["9002.dat", "14"], "torso": ["9003.dat", "4"], "legs": ["9004.dat", "1"], "hands": "2"}
    parts = mp.figure(lib, spec)
    names = [p for p, _, _ in parts]
    assert names.count("3820.dat") == 2 and "3818.dat" in names and "3819.dat" in names
    assert dict((p, c) for p, c, _ in parts)["3818.dat"] == "4"
    assert dict((p, c) for p, c, _ in parts)["3820.dat"] == "2"
    assert not any(p == "9001.dat" for p in names)


def test_figure_missing_key_fails(lib):
    with pytest.raises(SystemExit, match="legs"):
        mp.figure(lib, {"head": ["9002.dat", "14"], "torso": ["9003.dat", "4"]})


def test_contact_sheet_grid_size(lib, tmp_path):
    out = mp.contact_sheet(lib, ["9001.dat"] * 7, "4", tmp_path / "s.png", cols=3)
    img = Image.open(out)
    assert img.size == (3 * mp.CELL, 3 * (mp.CELL + mp.LABEL))


def test_contact_sheet_has_no_empty_columns(lib, tmp_path):
    """Two parts made a 6-column strip with four empty cells; cropping that by hand cut the parts off."""
    img = Image.open(mp.contact_sheet(lib, ["9001.dat", "9002.dat"], "4", tmp_path / "s.png"))
    assert img.size == (2 * mp.CELL, mp.CELL + mp.LABEL)


@pytest.mark.parametrize("scale", [(10, 60, 10), (60, 8, 10), (20, 20, 70)])
def test_part_picture_shows_any_shape_whole_with_a_margin(tmp_path, scale):
    """A tall sitting cat, a long low crouching one, a deep part: whole, centred, filling the 4:3 frame on one axis."""
    (tmp_path / "parts").mkdir()
    sx, sy, sz = scale
    (tmp_path / "parts" / "shape.dat").write_text(f"0 Shape\n1 16 0 0 0 {sx} 0 0 0 {sy} 0 0 0 {sz} s/cube.dat\n")
    lib = Library([tmp_path, FIXTURE_LDRAW])
    out = mp.part_picture(lib, "shape.dat", "4", tmp_path / "p.png")
    img = Image.open(out)
    assert img.size == mp.PICTURE_SIZE and img.mode == "RGBA"
    x0, y0, x1, y1 = img.getchannel("A").getbbox()
    w, h = mp.PICTURE_SIZE
    mx, my = w * mp.PICTURE_MARGIN, h * mp.PICTURE_MARGIN
    assert x0 >= mx - 2 and y0 >= my - 2 and x1 <= w - mx + 2 and y1 <= h - my + 2      # nothing cut, margin kept
    assert x1 - x0 >= 0.9 * (w - 2 * mx) or y1 - y0 >= 0.9 * (h - 2 * my)                  # as large as fits
    assert abs((x0 + x1) - w) <= 4 and abs((y0 + y1) - h) <= 4                             # centred


def test_figure_preview_writes_png(lib, tmp_path):
    spec = {"head": ["9002.dat", "14"], "torso": ["9005.dat", "4"], "legs": ["9004.dat", "1"]}
    out = mp.figure_preview(lib, spec, tmp_path / "f.png")
    assert out.is_file() and out.stat().st_size > 0


def test_index_cache_sees_new_project_part(lib, tmp_path):
    roots = tmp_path / "proj"
    (roots / "parts").mkdir(parents=True)
    lib.roots.insert(0, roots)
    cache = tmp_path / "idx.json"
    assert "9100.dat" not in mp.load_index(lib, cache)
    (roots / "parts" / "9100.dat").write_text("0 Minifig Hair Bun\n")
    os.utime(roots / "parts", (1, 2e9))
    assert "9100.dat" in mp.load_index(lib, cache)


def test_part_numbers_without_dat_suffix_work(lib):
    spec = {"head": ["9002", "14"], "torso": ["9005", "4"], "legs": ["9004", "1"]}
    assert {p for p, _, _ in mp.figure(lib, spec)} == {"9002.dat", "9005.dat", "9004.dat"}


def shortlist_project(tmp_path: Path) -> Path:
    root = tmp_path / "install"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"ldraw": str(FIXTURE_LDRAW), "root": str(root)}))
    project = root / "projects" / "p"
    (project / "model").mkdir(parents=True)
    (project / "photos").mkdir()
    (project / "photos" / "anna.jpg").write_bytes(b"jpg")
    return project


def good_shortlist() -> dict:
    return {"Anna": {
        "photo": "photos/anna.jpg",
        "slots": {"hair": [{"id": "H1", "part": "9001", "colour": "0", "reason": "dark ponytail"},
                           {"id": "H2", "part": "9001.dat", "colour": 4, "reason": "red version"}],
                  "head": [{"id": "F1", "part": "9002.dat", "colour": "14", "reason": "smile",
                            "standin": "9002.dat"}],
                  "torso": [{"id": "T1", "part": "9003.dat", "colour": "1", "reason": "striped top"},
                            {"id": "T2", "part": "9005.dat", "colour": "4", "reason": "with arms"}],
                  "legs": [{"id": "L1", "part": "9004.dat", "colour": "71", "reason": "grey trousers"}],
                  "extra": [{"id": "X1", "part": "3820.dat", "colour": "2", "reason": "something to hold"}]},
        "pick": {"hair": "H1", "head": "F1", "torso": "T1", "legs": "L1", "extra": "X1"}}}


@pytest.mark.parametrize("change, message", [
    (lambda s: s["Anna"]["slots"]["hair"][0].update(id="F9"), r"Anna.*hair.*F9.*H"),
    (lambda s: s["Anna"]["slots"]["hair"].extend(
        [{"id": f"H{i}", "part": "9001", "colour": "0", "reason": "r"} for i in range(3, 10)]), r"Anna.*hair.*9.*1.?8"),
    (lambda s: s["Anna"]["pick"].update(torso="T7"), r"Anna.*pick.*torso.*T7"),
    (lambda s: s["Anna"].update(photo="photos/missing.jpg"), r"Anna.*photos/missing\.jpg"),
    (lambda s: s["Anna"].pop("photo"), r"Anna.*photo.*description"),
    (lambda s: s["Anna"].update(description="x" * 601), r"Anna.*description.*600"),
    (lambda s: s["Anna"].update(description="  "), r"Anna.*description"),
    (lambda s: s["Anna"]["slots"]["legs"][0].update(part="nosuch"), r"Anna.*L1.*nosuch\.dat"),
    (lambda s: s["Anna"]["slots"]["head"][0].update(standin="nosuch"), r"Anna.*F1.*nosuch\.dat"),
    (lambda s: s["Anna"]["slots"]["head"][0].update(colour="999"), r"Anna.*F1.*999"),
    (lambda s: s["Anna"]["slots"].pop("legs"), r"Anna.*legs"),
    (lambda s: s["Anna"]["slots"]["hair"][1].update(id="H1"), r"Anna.*H1.*twice"),
    (lambda s: s["Anna"].update(facts=["glasses"]), r"Anna.*facts.*object"),
    (lambda s: s["Anna"].update(facts={"seen": ["glasses"]}), r"Anna.*facts.*seen"),
    (lambda s: s["Anna"].update(facts={"photo": "glasses"}), r"Anna.*facts\.photo.*list"),
    (lambda s: s["Anna"].update(facts={"told": ["vet", ""]}), r"Anna.*facts\.told.*text"),
    (lambda s: s["Anna"].update(facts={"told": ["x" * 41]}), r"Anna.*facts\.told.*40"),
    (lambda s: s["Anna"].update(facts={"photo": [f"f{i}" for i in range(9)]}), r"Anna.*facts\.photo.*8"),
])
def test_shortlist_validation(lib, tmp_path, change, message):
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    mp.validate_shortlist(project, lib, data)
    change(data)
    with pytest.raises(SystemExit, match=message):
        mp.validate_shortlist(project, lib, data)


@pytest.mark.parametrize("top, message", [
    ({"part": "9022"}, r"Anna.*X1.*top.*object"),
    ({"part": "9022", "colour": "4", "at": "x"}, r"Anna.*X1.*top.*object"),
    ("9022", r"Anna.*X1.*top.*object"),
    ({"part": "nosuch", "colour": "15"}, r"Anna.*X1.*top.*nosuch\.dat"),
    ({"part": "9022", "colour": "999"}, r"Anna.*X1.*top.*999"),
])
def test_shortlist_extra_top_validation(lib, tmp_path, top, message):
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    data["Anna"]["slots"]["extra"][0]["top"] = {"part": "9022", "colour": 4}
    mp.validate_shortlist(project, lib, data)
    data["Anna"]["slots"]["extra"][0]["top"] = top
    with pytest.raises(SystemExit, match=message):
        mp.validate_shortlist(project, lib, data)


def test_shortlist_top_only_on_extras(lib, tmp_path):
    data = good_shortlist()
    data["Anna"]["slots"]["hair"][0]["top"] = {"part": "9022", "colour": "4"}
    with pytest.raises(SystemExit, match=r"Anna.*H1.*top.*extras"):
        mp.validate_shortlist(shortlist_project(tmp_path), lib, data)


def test_shortlist_packs_the_top_with_its_extra(lib, tmp_path):
    """The top goes into the extra's packed file (so the page's 3D figure and the tile show the whole item), on the
    extra's origin as figure() puts it, and is named in the manifest."""
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    data["Anna"]["slots"]["extra"] = [
        {"id": "X1", "part": "9020", "colour": "14", "reason": "ice cream", "top": {"part": "9022", "colour": "4"},
         "standin": "9020"},
        {"id": "X2", "part": "9011", "colour": "2", "reason": "tea"}]
    mp.validate_shortlist(project, lib, data)
    x0, x1, x2 = mp.pack_shortlist(project, lib, data)["people"]["Anna"]["slots"]["extra"]
    assert x0["id"] == "X0" and x0["file"] is None
    assert x1["top"] == {"part": "9022.dat", "colour": "4", "title": "Minifig Food Scoop on a Stud"}
    assert "top" not in x2
    for file in (x1["file"], x1["standin"]["file"]):
        main = (project / file).read_text().split("0 FILE ")[1]
        refs = {parse_ref(t.split())[2]: (t.split()[1], parse_ref(t.split())[1])
                for t in main.splitlines() if t.startswith("1 ")}
        assert refs["9022.dat"][0] == "4" and np.allclose(refs["9022.dat"][1], refs["9020.dat"][1] @ mp.at(-3))
        assert "0 FILE 9022.dat" in (project / file).read_text()
    spec = {"head": ["9002.dat", "14"], "torso": ["9005.dat", "4"], "legs": ["9004.dat", "1"],
            "accessory": ["9020", "14"], "accessory_top": ["9022", "4"]}
    page = np.array(mp.rig()["at"]["hand"]).reshape(4, 4) @ refs["9022.dat"][1]
    assert np.allclose(page, next(m for p, _, m in mp.figure(lib, spec) if p == "9022.dat"), atol=1e-4)


def test_shortlist_facts_are_optional_and_published(lib, tmp_path):
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    data["Anna"]["facts"] = {"photo": ["Brown bob", "Glasses"], "told": ["Vet"]}
    mp.validate_shortlist(project, lib, data)
    content = mp.pack_shortlist(project, lib, data)
    assert content["people"]["Anna"]["facts"] == {"photo": ["Brown bob", "Glasses"], "told": ["Vet"]}
    del data["Anna"]["facts"]
    assert mp.pack_shortlist(project, lib, data)["people"]["Anna"]["facts"] == {"photo": [], "told": []}


def test_shortlist_without_photo_shows_the_users_own_description(lib, tmp_path):
    """No photo of the person: the user's words, verbatim, stand where the photo would be (a card on the tab)."""
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    del data["Anna"]["photo"]
    data["Anna"]["description"] = "long red hair in two braids, freckles (example)"
    mp.validate_shortlist(project, lib, data)
    anna = mp.pack_shortlist(project, lib, data)["people"]["Anna"]
    assert anna["photo"] is None and anna["description"] == "long red hair in two braids, freckles (example)"
    assert mp.pack_shortlist(project, lib, good_shortlist())["people"]["Anna"]["description"] == ""


def test_shortlist_thumbnails_and_avatar(lib, tmp_path):
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    data["Anna"]["slots"]["head"].append({"id": "F2", "part": "textured.dat", "colour": "14",
                                         "reason": "printed face", "standin": "9002.dat"})
    content = mp.pack_shortlist(project, lib, data)
    anna = content["people"]["Anna"]
    for slot in anna["slots"].values():
        for c in (c for c in slot if c["id"] != "X0"):          # X0, an empty hand, has no file
            assert c["thumb"].startswith("studio/models/figures/") and c["thumb"].endswith(".png")
            with Image.open(project / c["thumb"]) as im:
                assert im.mode == "RGBA" and max(im.size) == mp.THUMB_PX
            assert c["textured"] is (c["id"] == "F2")
    with Image.open(project / anna["avatar"]) as im:
        assert max(im.size) == mp.AVATAR_PX
    thumb = project / anna["slots"]["hair"][0]["thumb"]
    stamp = thumb.stat().st_mtime_ns
    assert mp.pack_shortlist(project, lib, data)["people"]["Anna"]["slots"]["hair"][0]["thumb"] == anna["slots"]["hair"][0]["thumb"]
    assert thumb.stat().st_mtime_ns == stamp                     # cached beside the pack, not drawn again


def test_shortlist_extra_may_be_empty(lib, tmp_path):
    data = good_shortlist()
    data["Anna"]["slots"]["extra"] = []
    del data["Anna"]["pick"]["extra"]
    mp.validate_shortlist(shortlist_project(tmp_path), lib, data)


def test_shortlist_publishes_rig_and_packs(tmp_path):
    project = shortlist_project(tmp_path)
    (project / "model" / "figures_shortlist.json").write_text(json.dumps(good_shortlist()))
    mp.main([str(project), "shortlist"])
    tab = json.loads((project / "studio" / "manifest.json").read_text())["tabs"]["figures"]
    assert tab["status"] == "ready"
    rig = tab["rig"]
    assert rig["at"]["head"] == [1, 0, 0, 0, 0, 1, 0, mp.HEAD_OFFSET, 0, 0, 1, 0, 0, 0, 0, 1]
    assert rig["at"]["legs"][7] == mp.LEGS_OFFSET and rig["at"]["torso"][7] == 0
    assert rig["at"]["hand"] == np.round(mp.GRIP_M, 6).flatten().tolist()
    assert rig["slots"] == {"hair": "head", "head": "head", "torso": "torso", "legs": "legs", "extra": "hand"}
    assert rig["arms"]["right_arm"]["part"] == "3818.dat" and len(rig["arms"]["left_hand"]["matrix"]) == 16
    anna = tab["people"]["Anna"]
    assert anna["photo"] == "photos/anna.jpg" and anna["pick"]["torso"] == "T1"
    h2 = anna["slots"]["hair"][1]
    assert (h2["id"], h2["part"], h2["colour"], h2["reason"], h2["at"]) == ("H2", "9001.dat", "4", "red version", "head")
    assert h2["title"] == "Minifig Hair Ponytail"
    for slot in anna["slots"].values():
        for candidate in (c for c in slot if c["id"] != "X0"):
            text = (project / candidate["file"]).read_text()
            assert candidate["file"].startswith("studio/models/figures/") and "0 !COLOUR" in text
            assert_root_first(project / candidate["file"], "figure.ldr")
    t1, t2 = anna["slots"]["torso"]
    assert "3818.dat" in (project / t1["file"]).read_text() and t1["arms_added"] is True       # bare torso gets arms
    assert t2["arms_added"] is False and "0 FILE 3818.dat" in (project / t2["file"]).read_text()  # its own arms
    t1_main = (project / t1["file"]).read_text().split("0 FILE ")[1]
    assert "1 1 " in t1_main and "1 14 " in t1_main                    # arms in torso colour, yellow hands
    f1 = anna["slots"]["head"][0]
    assert f1["standin"]["part"] == "9002.dat" and (project / f1["standin"]["file"]).is_file()
    assert "standin" not in h2


def test_shortlist_invalid_fails_before_publishing(tmp_path):
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    data["Anna"]["pick"]["hair"] = "H9"
    (project / "model" / "figures_shortlist.json").write_text(json.dumps(data))
    with pytest.raises(SystemExit, match="H9"):
        mp.main([str(project), "shortlist"])
    assert not (project / "studio" / "manifest.json").exists()


def test_page_places_extras_like_the_figure(lib, tmp_path):
    """The page puts an extra's packed file at rig.at.hand; with the grip packed in, that is where figure() puts it."""
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    data["Anna"]["slots"]["extra"] = [{"id": "X1", "part": "9011", "colour": "2", "reason": "tea"}]
    content = mp.pack_shortlist(project, lib, data)
    x1 = content["people"]["Anna"]["slots"]["extra"][1]
    main = (project / x1["file"]).read_text().split("0 FILE ")[1]
    line = next(t.split() for t in main.splitlines() if t.startswith("1 ") and t.rstrip().endswith("9011.dat"))
    page = np.array(content["rig"]["at"]["hand"]).reshape(4, 4) @ parse_ref(line)[1]
    spec = {"head": ["9002.dat", "14"], "torso": ["9005.dat", "4"], "legs": ["9004.dat", "1"], "accessory": ["9011", "2"]}
    assert np.allclose(page, next(m for p, _, m in mp.figure(lib, spec) if p == "9011.dat"), atol=1e-4)


def in_clip_frame(lib, part: str, point) -> np.ndarray:
    """Where a point of the held part ends up in the clip's frame (y along the axis, -z out of the opening)."""
    return (mp.held(lib, part) @ np.r_[point, 1])[:3]


def test_bone_held_with_the_whole_clip_on_it(lib):
    """A bar along y that ends at the origin (a leg drawn with its bone's end there): the grip moves along the bar
    until the whole clip is on it, and the meat beside the bone goes out of the clip's opening, not into the arm."""
    assert np.allclose(mp.grip_point(lib, "9023.dat"), (0, -mp.CLIP_HALF, 0))
    meat = in_clip_frame(lib, "9023.dat", (0, -12, 14))
    assert meat[2] < -10 and abs(meat[0]) < 0.4 * -meat[2]


def test_full_round_bar_beats_a_partial_surface_along_y(lib):
    """A quarter-round surface along y (the half-round top of a roll) is no handle when a bar drawn all round exists."""
    point, axis = mp.grip(lib, "9024.dat")
    assert np.allclose(point, (16, -5, 0)) and np.allclose(abs(axis), (1, 0, 0))


def test_bar_drawn_as_quarters_is_one_round_bar(lib):
    """Four quarter cylinders at one place add up to a full round: a bar along z the clip can close on."""
    found = mp.bars(lib, "9025.dat")
    assert len(found) == 1 and found[0][3] == 1 and np.allclose(abs(found[0][2]), (0, 0, 1))
    assert np.allclose(abs(mp.grip(lib, "9025.dat")[1]), (0, 0, 1))


def test_lantern_hangs_below_its_top_handle(lib):
    """A top handle along x through the origin: held by it, the body turned out of the clip's opening, which on the
    figure's hanging arm means below the hand."""
    spec = {"head": ["9002.dat", "14"], "torso": ["9005.dat", "4"], "legs": ["9004.dat", "1"],
            "accessory": ["9026.dat", "0"]}
    m = next(m for p, _, m in mp.figure(lib, spec) if p == "9026.dat")
    grip, body = (m @ np.r_[0, 0, 0, 1])[:3], (m @ np.r_[0, 21, 0, 1])[:3]
    assert body[1] > grip[1] + 10                                    # LDraw +y is down


def test_held_part_turns_away_from_the_body(lib):
    """Weights on both sides of a pole: as drawn, one would be inside the figure's legs; held() turns the part about
    the clip's axis until none of it is in the body."""
    pts = mp.surface(lib, "9027.dat")
    assert mp.in_body(pts).sum() > 100                               # the LDraw turn, unturned
    m = mp.held(lib, "9027.dat")
    assert mp.in_body(pts @ m[:3, :3].T + m[:3, 3]).sum() == 0
    assert np.allclose(m[:3, :3] @ m[:3, :3].T, np.eye(3)) and np.allclose(m[1, :3], (0, 1, 0))


@pytest.mark.parametrize("part, why", [
    ("9010.dat", ""), ("9011.dat", ""), ("9019.dat", ""), ("9020.dat", ""), ("9021.dat", ""), ("9023.dat", ""),
    ("9027.dat", ""),
    ("9028.dat", "nothing bar-like"),                                # a ball: nothing for the clip to close on
    ("9029.dat", "hand or arm would be inside"),                     # a bar inside a block: the hand in the block
    ("9030.dat", "too big"),                                         # a board on a pole: runs into the legs
])
def test_holdable(lib, part, why):
    got = mp.holdable(lib, part)
    assert (why in got) if why else got == ""


def test_shortlist_warns_about_extras_hard_to_hold(lib):
    data = good_shortlist()
    data["Anna"]["slots"]["extra"] = [{"id": "X1", "part": "9028", "colour": "1", "reason": "ball"},
                                      {"id": "X2", "part": "9010", "colour": "1", "reason": "rake"}]
    warnings = mp.hard_to_hold(lib, data)
    assert len(warnings) == 1 and "Anna" in warnings[0] and "X1 9028.dat" in warnings[0]


def test_search_marks_accessories_hard_to_hold(tmp_path, capsys):
    project = shortlist_project(tmp_path)
    mp.main([str(project), "search", "accessory", "ball"])
    assert "[hard to hold: nothing bar-like" in capsys.readouterr().out
    mp.main([str(project), "search", "accessory", "rake"])
    assert "hard to hold" not in capsys.readouterr().out


def test_guitar_held_by_its_back_bar_keeps_its_neck_up(lib):
    """A bar on the back of a flat part, the part's bulk (the neck) above it in the part's own frame: held by the bar,
    the neck stays up and the body sits in front of the figure, not in it (an electric guitar)."""
    assert mp.bulk_side(lib, "9033.dat") == 1
    spec = {"head": ["9002.dat", "14"], "torso": ["9005.dat", "4"], "legs": ["9004.dat", "1"],
            "accessory": ["9033.dat", "0"]}
    m = next(m for p, _, m in mp.figure(lib, spec) if p == "9033.dat")
    grip, neck = (m @ np.r_[0, 0, 7.5, 1])[:3], (m @ np.r_[0, -70, -1, 1])[:3]
    assert neck[1] < grip[1] - 40                                    # LDraw -y is up: the neck's end high above
    held = mp.held(lib, "9033.dat")
    pts = mp.surface(lib, "9033.dat")
    assert mp.in_body(pts @ held[:3, :3].T + held[:3, 3]).sum() == 0


def test_lantern_side_is_below(lib):
    assert mp.bulk_side(lib, "9026.dat") == -1
    assert mp.bulk_side(lib, "9010.dat") == 0                         # a bar along y: the LDraw turn decides


def test_modelled_grip_without_bar_primitives(lib):
    """No bar primitive: the hand finds the bar-thick run of the shape and holds it at the end away from the head."""
    assert mp.bars(lib, "9032.dat") == []
    point, axis = mp.grip(lib, "9032.dat")
    assert np.allclose(axis, (0, 1, 0)) and np.allclose(point, (0, 14 - mp.CLIP_HALF - 1, 0), atol=0.6)
    assert mp.slender(lib, "9028.dat") is None                        # a ball has no handle


def _ring_hair(root, name: str, gap_centre: float, gap_width: float = 120) -> None:
    """A hair-like shell (radius 14 around a head, y 0 to 24) open over gap_width degrees around gap_centre (0 is the
    front, -z; positive toward +x)."""
    lines = [f"0 Minifig Hair Test {name}", f"0 Name: {name}"]
    step = 10
    for a in range(-180, 180, step):
        mid = a + step / 2
        if abs((mid - gap_centre + 180) % 360 - 180) < gap_width / 2:
            continue
        p = [(14 * np.sin(np.radians(t)), -14 * np.cos(np.radians(t))) for t in (a, a + step)]
        lines.append("4 16 " + " ".join(f"{x:.3f} {y} {z:.3f}" for (x, z), y in
                                         ((p[0], 0), (p[1], 0), (p[1], 24), (p[0], 24))))
    (root / "parts").mkdir(exist_ok=True)
    (root / "parts" / name).write_text("\n".join(lines) + "\n")


def test_hair_drawn_turned_is_worn_facing_front(tmp_path):
    """Hair whose face opening the library draws turned to one side (2644, 2640) is worn turned back on its stud;
    hair open at the front, one only a little off (a side fringe) and a front-only part (a visor: open at the back)
    are left as drawn."""
    for name, centre in (("turned.dat", -40), ("front.dat", 0), ("fringe.dat", 15), ("visor.dat", 180)):
        _ring_hair(tmp_path, name, centre)
    lib = Library([tmp_path, Path(__file__).parent / "fixtures" / "ldraw"])
    assert abs(mp.face_turn(lib, "turned.dat") - 40) <= mp.FACE_BIN
    assert mp.face_turn(lib, "front.dat") == mp.face_turn(lib, "fringe.dat") == mp.face_turn(lib, "visor.dat") == 0
    spec = {"hair": ["turned.dat", "0"], "head": ["9002.dat", "14"], "torso": ["9005.dat", "4"],
            "legs": ["9004.dat", "1"]}
    m = next(m for p, _, m in mp.figure(lib, spec) if p == "turned.dat")
    pts = mp.surface(lib, "turned.dat") @ m[:3, :3].T
    width, centre = mp._opening(pts[(pts[:, 1] > 10) & (pts[:, 1] < 16)])
    assert abs(centre) <= mp.FACE_BIN and width >= 100
    assert any("turned.dat" in note for note in mp.turned_hair(lib, {"A": {"slots": {"hair": [{"id": "H1", "part": "turned.dat"}]}}}))


def test_every_person_gets_nothing_in_hand_first(lib, tmp_path):
    """X0 (an empty hand, no part, no file) leads the extra slot; a pick without an extra is X0."""
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    del data["Anna"]["pick"]["extra"]
    mp.validate_shortlist(project, lib, data)
    anna = mp.pack_shortlist(project, lib, data)["people"]["Anna"]
    x0 = anna["slots"]["extra"][0]
    assert (x0["id"], x0["part"], x0["file"], x0["thumb"], x0["empty"]) == ("X0", None, None, None, True)
    assert x0["reason"] == mp.NO_ITEM_REASON and anna["pick"]["extra"] == "X0"
    assert [c["id"] for c in anna["slots"]["extra"]] == ["X0", "X1"]


def test_shortlist_may_word_nothing_in_hand_and_pick_it(lib, tmp_path):
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    data["Anna"]["slots"]["extra"].append({"id": "X0", "reason": "Hands free: she types all day"})
    data["Anna"]["pick"]["extra"] = "X0"
    mp.validate_shortlist(project, lib, data)
    extra = mp.pack_shortlist(project, lib, data)["people"]["Anna"]["slots"]["extra"]
    assert [c["id"] for c in extra] == ["X0", "X1"] and extra[0]["reason"] == "Hands free: she types all day"
    data["Anna"]["slots"]["extra"][-1]["part"] = "9011"
    with pytest.raises(SystemExit, match=r"Anna.*X0.*no part"):
        mp.validate_shortlist(project, lib, data)


def test_extras_hard_to_hold_skip_the_empty_hand(lib):
    data = good_shortlist()
    data["Anna"]["slots"]["extra"] = [{"id": "X0"}]
    assert mp.hard_to_hold(lib, data) == []


def pick_project(tmp_path: Path) -> Path:
    project = shortlist_project(tmp_path)
    data = good_shortlist()
    data["Anna"]["slots"]["extra"].append({"id": "X2", "part": "9020", "colour": "14", "reason": "ice cream",
                                           "top": {"part": "9022", "colour": "4"}})
    data["Bo Zoë"] = json.loads(json.dumps(data["Anna"]))
    (project / "model" / "figures_shortlist.json").write_text(json.dumps(data))
    return project


def test_pick_writes_figures_from_the_screen_labels_and_picks(tmp_path, capsys):
    """Typed labels win, then the combination on screen (studio/state.json), then Claude's pick; X0 gives no
    accessory, an extra's top becomes accessory_top; a person's pose, hold and props stay."""
    project = pick_project(tmp_path)
    (project / "studio").mkdir()
    (project / "studio" / "state.json").write_text(json.dumps(
        {"schema": 1, "figures": {"Bo Zoë": {"combo": {"hair": "H2", "extra": "X0", "torso": "T9"}}}}))
    (project / "model" / "figures.json").write_text(json.dumps({
        "anna": {"head": ["9002", 14], "torso": ["9003", 1], "legs": ["9004", 71], "pose": "sitting",
                 "hold": {"spin": 30, "slide": 0}, "accessory": ["3820.dat", 2],
                 "props": [{"part": "9011", "colour": 4, "what": "her tea", "where": "on her desk"}]},
        "dog": {"head": ["9002", 14], "torso": ["9003", 1], "legs": ["9004", 71]}}))
    mp.main([str(project), "pick", "anna: T2 X2"])
    out = capsys.readouterr().out
    figures = json.loads((project / "model" / "figures.json").read_text())
    assert set(figures) == {"anna", "bo_zoe", "dog"}                     # a figure not in the shortlist stays
    assert figures["anna"]["torso"] == ["9005.dat", 4] and figures["anna"]["hair"] == ["9001", 0]
    assert figures["anna"]["accessory"] == ["9020", 14] and figures["anna"]["accessory_top"] == ["9022", 4]
    assert figures["anna"]["pose"] == "sitting" and figures["anna"]["props"][0]["where"] == "on her desk"
    assert "hold" not in figures["anna"]                                  # another item: its old turn is gone
    bo = figures["bo_zoe"]
    assert bo["hair"] == ["9001.dat", 4] and bo["torso"] == ["9003.dat", 1] and "accessory" not in bo
    assert "Anna: H1 F1 T2 L1 X2 [typed]" in out and "Bo Zoë: H2 F1 T1 L1 X0 (nothing in hand) [on screen] -> bo_zoe" in out


def test_pick_without_screen_uses_claudes_pick_and_keeps_the_hold(tmp_path):
    project = pick_project(tmp_path)
    (project / "model" / "figures.json").write_text(json.dumps({"anna": {
        "head": ["9002", 14], "torso": ["9003", 1], "legs": ["9004", 71], "accessory": ["3820.dat", 2],
        "hold": {"spin": 30, "slide": 2}}}))
    mp.main([str(project), "pick"])
    figures = json.loads((project / "model" / "figures.json").read_text())
    assert figures["anna"]["accessory"] == ["3820.dat", 2] and figures["anna"]["hold"] == {"spin": 30, "slide": 2}


@pytest.mark.parametrize("labels, message", [
    (["Nobody: H1"], r"Nobody.*start with a person"),
    (["Anna H1"], r"start with a person"),
    (["Anna: H7"], r"Anna: H7 is not a candidate"),
    (["Anna: Q1"], r"Anna: Q1 is not a candidate"),
])
def test_pick_rejects_bad_labels(tmp_path, labels, message):
    project = pick_project(tmp_path)
    with pytest.raises(SystemExit, match=message):
        mp.main([str(project), "pick", *labels])
    assert not (project / "model" / "figures.json").exists()


def test_figure_keys_are_plain_file_names():
    assert mp.figure_key("Bo Zoë") == "bo_zoe" and mp.figure_key("  Mr. X ") == "mr_x"
    with pytest.raises(SystemExit):
        mp.figure_key("?!")


@pytest.mark.parametrize("change, message", [
    (lambda s: s.update(pose="lying"), r"pose"),
    (lambda s: s.update(hold={"spin": "a lot"}), r"hold"),
    (lambda s: s.update(hold={"spin": 10}), r"holds nothing"),
    (lambda s: s.update(props=[{"part": "9011", "colour": 4}]), r"prop 1"),
    (lambda s: s.update(props=[{"part": "9011", "colour": 4, "where": " "}]), r"prop 1.*where"),
    (lambda s: s.update(props=[{"part": "nosuch", "colour": 15, "where": "desk"}]), r"prop 1.*nosuch"),
    (lambda s: s.update(hat=["9001", 0]), r"unknown key 'hat'"),
    (lambda s: s.update(torso=["nosuch", 1]), r"torso"),
])
def test_figure_spec_checks(lib, change, message):
    spec = {"head": ["9002", 14], "torso": ["9003", 1], "legs": ["9004", 71],
            "props": [{"part": "9011", "colour": 4, "what": "tea", "where": "on the desk"}]}
    mp.check_specs(lib, {"anna": spec})
    change(spec)
    with pytest.raises(SystemExit, match=message):
        mp.check_specs(lib, {"anna": spec})
