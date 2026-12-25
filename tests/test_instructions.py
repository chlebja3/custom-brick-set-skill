from pathlib import Path


import numpy as np
import pytest
from PIL import Image, ImageDraw
from pypdf import PdfReader

import a4
import instructions
import web_copies
from legoset.mpd import Model

FIXTURES = Path(__file__).parent / "fixtures"


def test_imposition_16():
    assert instructions.imposition(16)[:4] == [(16, 1), (2, 15), (14, 3), (4, 13)]
    assert instructions.imposition(16) == [(16, 1), (2, 15), (14, 3), (4, 13), (12, 5), (6, 11), (10, 7), (8, 9)]


def test_imposition_covers_every_page_once():
    pairs = instructions.imposition(24)
    assert sorted(p for pair in pairs for p in pair) == list(range(1, 25))


def busy(n_steps: int) -> str:
    """A main model of n_steps steps that each add more than SHARE_NEW plates (so none share a page)."""
    return "0 FILE main.ldr\n" + "".join(plates(*[(20 * k, -8 * j, 0) for k in range(instructions.SHARE_NEW + 1)])
                                         + "0 STEP\n" for j in range(n_steps))


def drawn(page: Path) -> float:
    """Share of the page above the footer that differs from the page background."""
    a = np.asarray(Image.open(page).convert("RGB")).astype(int)
    a = a[: int(a.shape[0] * 0.85)]
    return float((np.abs(a - np.median(a, axis=1, keepdims=True)).sum(axis=2) > 30).mean())


@pytest.mark.parametrize("n_steps, short", [(2, 1), (5, 2), (4, 3)])
@pytest.mark.parametrize("inventory", [False, True])
def test_booklet_reaches_4_pages_without_blank_pages(lib, tmp_path, n_steps, short, inventory):
    model = mpd(tmp_path, busy(n_steps))
    book = instructions.Booklet(model, lib, 156, 141, 40)
    assert -book.count(False) % 4 == short                             # what the steps alone lack
    files = instructions.build(model, lib, (156, 141), tmp_path / "missing.png", tmp_path / "print", dpi=40,
                               inventory=inventory)
    assert len(files) % 4 == 0 and len(set(files)) == len(files)
    assert not any(f.name in ("blank.png", "back.png") for f in files)
    assert all(drawn(f) > 0.01 for f in files[1:]), [round(drawn(f), 4) for f in files]
    assert len(PdfReader(tmp_path / "print" / "instructions.pdf").pages) == len(files)
    if inventory:                                                       # the inventory ends the booklet: the back
        assert not files[-1].name.endswith("_finished.png") and files[-2 if len(files) > 4 else -1] != files[1]


def test_room_for_content_comes_before_finished_model_pages(lib, tmp_path):
    model = mpd(tmp_path, busy(1) + plates((0, -8, 0)) + "0 STEP\n" + plates((20, -8, 0)) + "0 STEP\n")
    book = instructions.Booklet(model, lib, 156, 141, 50)
    assert [steps_of(page) for page in book.pages()] == [[0], [1, 2]]  # cover + 2 pages: one short of 4
    book.to_four(False)
    assert [steps_of(page) for page in book.pages()] == [[0], [1], [2]] and book.finished == 0 and not book.notes
    alone = instructions.Booklet(mpd(tmp_path, busy(2)), lib, 156, 141, 50)
    alone.to_four(False)                                               # nothing to give room: a finished-model page
    assert alone.finished == 1 and "split a big step" in alone.notes[0]


def two_figures(tmp_path: Path) -> Model:
    text = (FIXTURES / "figure.mpd").read_text()
    two = text.replace("80 -8 0 1 0 0 0 1 0 0 0 1 fig.ldr", "80 -8 0 1 0 0 0 1 0 0 0 1 fig2.ldr")
    return mpd(tmp_path, two + "0 FILE fig2.ldr" + text.split("0 FILE fig.ldr")[1])


def test_plain_figures_are_built_in_callouts_on_the_step_that_places_them(lib, tmp_path):
    book = instructions.Booklet(two_figures(tmp_path), lib, 156, 141, 50)
    assert book.in_callout == {"fig.ldr", "fig2.ldr"} and book.figures == set()
    assert [name for name, _, _ in book.callouts[4]] == ["fig.ldr", "fig2.ldr"]
    assert [page["kind"] for page in book.pages()] == ["steps", "steps"]


def test_to_four_never_adds_figure_pages(lib, tmp_path):
    book = instructions.Booklet(two_figures(tmp_path), lib, 156, 141, 50, {"fig.ldr": "figure", "fig2.ldr": "figure"})
    assert [len(page["figures"]) for page in book.pages() if page["kind"] == "figures"] == [2]
    book.to_four(True)                          # cover + 3 pages + the inventory: 5, room from anything but figures
    assert [len(page["figures"]) for page in book.pages() if page["kind"] == "figures"] == [2]
    assert (book.count(True) + book.finished) % 4 == 0
    assert not hasattr(book, "lone_figures")


def test_inventory_spread_grid_needs_one_page_more_with_bigger_cells(lib):
    book = instructions.Booklet(Model.load(FIXTURES / "steps.mpd"), lib, 156, 141, 50)
    usual, spread = book.inventory_grids()
    n = len(book.inventory()[0])
    if spread:
        assert -(-n // (spread[0] * spread[1])) == -(-n // (usual[0] * usual[1])) + 1
        assert spread[0] * spread[1] < usual[0] * usual[1]


def test_cells_split_and_grids():
    assert instructions.cells((0, 0, 100, 50), 2, 1, 4) == [(0, 0, 48, 50), (52, 0, 100, 50)]
    assert instructions.cells((0, 0, 100, 50), 2, 2, 0)[2] == (0, 25, 50, 50)          # reading order
    assert instructions.split((0, 0, 100, 10), [1, 3], True, 0) == [(0, 0, 25, 10), (25, 0, 100, 10)]
    assert instructions.split((0, 0, 10, 100), [1, 1], False, 10) == [(0, 0, 10, 45), (0, 55, 10, 100)]
    assert all(c * r >= n for n in range(1, 5) for c, r in instructions.grids(n))


def mpd(tmp_path: Path, text: str) -> Model:
    path = tmp_path / "m.mpd"
    path.write_text(text)
    return Model.load(path)


def plates(*xyz: tuple, colour: str = "4") -> str:
    return "".join(f"1 {colour} {x} {y} {z} 1 0 0 0 1 0 0 0 1 plate1x1.dat\n" for x, y, z in xyz)


def test_twin_steps_flags_side_by_side_halves_not_stacked_courses(lib, tmp_path):
    model = mpd(tmp_path, "0 FILE main.ldr\n" + plates((0, 0, 0), (20, 0, 0), (40, 0, 0)) + "0 STEP\n"
                + plates((100, 0, 0), (120, 0, 0), (140, 0, 0)) + "0 STEP\n"
                + plates((200, -24, 0), (220, -24, 0), (240, -24, 0)) + "0 STEP\n"
                + plates((300, -24, 0), (320, -24, 0), colour="1") + "0 STEP\n")
    assert instructions.twin_steps(model.steps(lib)) == [("main.ldr", 1, 2)]


def test_small_sub_build_is_a_callout_on_the_page_that_places_it(lib, tmp_path):
    model = Model.load(FIXTURES / "steps.mpd")
    book = instructions.Booklet(model, lib, 156, 141, 50)
    assert book.in_callout == {"sub.ldr"}
    assert book.callouts == {2: [("sub.ldr", [0, 1], 1)]} and book.top == [2, 3]
    # the step's parts panel also lists the parts of the sub-build built in its callout
    assert [([(p[0], p[1]) for p in parts], n) for parts, n in book.needed(2)] == [
        ([("plate1x1.dat", "4")], 1), ([("plate1x1.dat", "2")], 2)]
    assert [steps_of(page) for page in book.pages()] == [[2], [3]]          # a step with a callout has its own page
    files, steps = instructions.build_with_steps(model, lib, (156, 141), tmp_path / "missing.png", tmp_path / "print",
                                                 dpi=50)
    assert [(s["page"], s["step"]) for s in steps] == [(2, 1), (2, 2), (2, 1), (3, 2)]     # mini steps 1, 2 in the box


def steps_of(page: dict) -> list:
    return [plan["step"] for plan in page["plans"]] if page["kind"] == "steps" else page["figures"]


def test_sub_builds_setting_forces_own_pages_and_is_checked(lib):
    model = Model.load(FIXTURES / "steps.mpd")
    book = instructions.Booklet(model, lib, 156, 141, 50, {"sub.ldr": "page"})
    assert book.in_callout == set() and book.callouts == {} and book.top == [0, 1, 2, 3]
    pages = [steps_of(page) for page in book.pages()]
    assert [0, 2] not in pages and [1, 2] not in pages                                    # models never share a page
    assert [n for _, n in book.needed(2)] == [1, 1]
    assert book.numbers() == {0: 1, 1: 2, 2: 3, 3: 4}                                       # numbered on through the book
    for bad, match in (({"nope.ldr": "page"}, "not a sub-build"), ({"sub.ldr": "box"}, "callout")):
        with pytest.raises(SystemExit, match=match):
            instructions.Booklet(model, lib, 156, 141, 50, bad)


def test_one_step_per_page_unless_tiny_steps_stay_big(lib, tmp_path):
    many = plates(*[(20 * k, 0, 0) for k in range(instructions.SHARE_NEW + 1)])
    model = mpd(tmp_path, "0 FILE main.ldr\n" + plates((0, 8, 0)) + "0 STEP\n" + many + "0 STEP\n"
                + plates((0, -8, 0)) + "0 STEP\n" + plates((20, -8, 0)) + "0 STEP\n")
    book = instructions.Booklet(model, lib, 156, 141, 50)
    pages = book.pages()
    assert [steps_of(page) for page in pages] == [[0], [1], [2, 3]]       # the busy step alone, two tiny ones share
    assert pages[2]["scale"] >= instructions.SHARE_MIN
    wide = mpd(tmp_path, "0 FILE main.ldr\n" + plates(*[(20 * k, 0, 20 * j) for k in range(28) for j in range(4)])
               + "0 STEP\n" + plates((0, -8, 0)) + "0 STEP\n" + plates((540, -8, 0)) + "0 STEP\n")
    book = instructions.Booklet(wide, lib, 156, 141, 50)
    assert [steps_of(page) for page in book.pages()] == [[0], [1], [2]]  # sharing would draw the long model too small
    scales = {page["scale"] for page in book.pages()}
    assert len(scales) == 1                                               # one scale for all steps of a model


def test_callout_counts_identical_placements(lib, tmp_path):
    model = mpd(tmp_path, "0 FILE main.ldr\n" + plates((0, 8, 0))
                + "1 16 0 0 0 1 0 0 0 1 0 0 0 1 cup.ldr\n1 16 40 0 0 1 0 0 0 1 0 0 0 1 cup.ldr\n"
                + "1 2 80 0 0 1 0 0 0 1 0 0 0 1 cup.ldr\n0 FILE cup.ldr\n" + plates((0, 0, 0), colour="16"))
    book = instructions.Booklet(model, lib, 156, 141, 50)
    assert book.callouts == {1: [("cup.ldr", [0], 2)]}
    # the step's own plate, the callout's parts twice, and the cup placed in another colour as one piece
    assert [([(p[0], p[1]) for p in parts], n) for parts, n in book.needed(1)] == [
        ([("plate1x1.dat", "4")], 1), ([("plate1x1.dat", instructions.INHERIT)], 2), ([("plate1x1.dat", "2")], 1)]


def test_pick_sheet_156x141_is_sra4():
    assert instructions.pick_sheet(156, 141) == ("SRA4", 320, 225)


def test_pick_sheet_bigger_booklet_needs_bigger_sheet():
    assert instructions.pick_sheet(230, 200)[0] == "A3+"
    with pytest.raises(SystemExit, match="does not fit"):
        instructions.pick_sheet(400, 300)


def test_flat_expands_sub_builds(lib):
    model = Model.load(FIXTURES / "steps.mpd")
    steps = model.steps(lib)
    parts = instructions.flat(model, lib, steps[2]["new"])      # steps 0 and 1 build the sub-build
    assert [p[0] for p in parts] == ["plate1x1.dat", "plate1x1.dat", "plate1x1.dat"]
    assert [p[1] for p in parts] == ["4", "2", "2"]
    assert parts[1][2][0, 3] == 40 and parts[2][2][0, 3] == 60


def test_pdf_page_size_mm(lib, tmp_path):
    model = Model.load(FIXTURES / "steps.mpd")
    files = instructions.build(model, lib, (156, 141), tmp_path / "missing.png", tmp_path / "print", dpi=100)
    assert len(files) % 4 == 0
    page = PdfReader(tmp_path / "print" / "instructions.pdf").pages[0].mediabox
    assert float(page.width) == pytest.approx((156 + 6) / 25.4 * 72, abs=0.5)
    assert float(page.height) == pytest.approx((141 + 6) / 25.4 * 72, abs=0.5)
    assert len(PdfReader(tmp_path / "print" / "instructions.pdf").pages) == len(files)
    imposed = PdfReader(tmp_path / "print" / "instructions_imposed.pdf")
    assert len(imposed.pages) == len(files) // 2
    assert float(imposed.pages[0].mediabox.width) == pytest.approx(320 / 25.4 * 72, abs=0.5)


def test_crop_marks_drawn_on_all_four_sides_inside_the_sheet(tmp_path):
    lay = instructions.Layout(156, 141, 150)
    page = tmp_path / "page.png"
    instructions.Image.new("RGB", (lay.mm(162), lay.mm(147)), "white").save(page)
    sheet = instructions.pick_sheet(156, 141)
    img = instructions.spread(page, page, lay, sheet)
    assert img.size == (lay.mm(320), lay.mm(225))
    x0, y0 = (320 - 2 * 156) / 2, (225 - 141) / 2
    dark = np.asarray(img.convert("L")) < 128
    h, w = dark.shape
    trim = {"left": (0, lay.mm(x0 - 3)), "right": (lay.mm(320 - x0 + 3), w),
            "top": (0, lay.mm(y0 - 3)), "bottom": (lay.mm(225 - y0 + 3), h)}
    assert dark[:, trim["left"][0]:trim["left"][1]].sum() > 0
    assert dark[:, trim["right"][0]:trim["right"][1]].sum() > 0
    assert dark[trim["top"][0]:trim["top"][1], :].sum() > 0
    assert dark[trim["bottom"][0]:trim["bottom"][1], :].sum() > 0
    margin = dark.copy()
    margin[lay.mm(y0 - 3):lay.mm(y0 + 141 + 3), lay.mm(x0 - 3):lay.mm(x0 + 312 + 3)] = False
    assert margin.sum() > 0                              # marks lie outside the bleed
    assert not (dark[:, 0].any() or dark[:, -1].any() or dark[0, :].any() or dark[-1, :].any())     # none cut off by the edge


def test_web_pages_are_small_copies_made_once(tmp_path):
    pages_dir = tmp_path / "print" / "pages"
    pages_dir.mkdir(parents=True)
    big = Image.new("RGB", (5244, 3942), (232, 242, 250))         # a page of the park booklet at 600 dpi
    ImageDraw.Draw(big).rectangle((400, 400, 2000, 1800), fill=(0, 150, 70))
    big.save(pages_dir / "p01.png")
    Image.new("RGB", (5244, 3942), "white").save(pages_dir / "blank.png")
    files = [pages_dir / "p01.png", pages_dir / "blank.png", pages_dir / "blank.png"]

    got = instructions.web_pages(tmp_path, files)
    assert [entry["file"] for entry in got] == ["print/pages/p01.png", "print/pages/blank.png", "print/pages/blank.png"]
    assert got[1] == got[2]                                         # a repeated page is one pair of copies
    for entry in got:
        with Image.open(tmp_path / entry["thumb"]) as thumb, Image.open(tmp_path / entry["screen"]) as screen:
            assert max(thumb.size) == web_copies.THUMB_PX and max(screen.size) == web_copies.SCREEN_PX
            assert thumb.size[0] / thumb.size[1] == pytest.approx(5244 / 3942, rel=0.01)
        assert (tmp_path / entry["thumb"]).stat().st_size < 40_000
        assert (tmp_path / entry["screen"]).stat().st_size < 600_000
    assert all(entry["thumb"].startswith("studio/pages/") for entry in got)

    stamps = {p: p.stat().st_mtime_ns for p in (tmp_path / "studio" / "pages").iterdir()}
    assert len(stamps) == 4
    assert instructions.web_pages(tmp_path, files) == got           # unchanged pages are not drawn again
    assert {p: p.stat().st_mtime_ns for p in (tmp_path / "studio" / "pages").iterdir()} == stamps

    ImageDraw.Draw(big).rectangle((0, 0, 300, 300), fill=(255, 0, 0))
    big.save(pages_dir / "p01.png")
    again = instructions.web_pages(tmp_path, files[:1])
    assert again[0]["thumb"] != got[0]["thumb"]                     # a changed page gets new copies
    assert sorted(p.name for p in (tmp_path / "studio" / "pages").iterdir()) == sorted(
        Path(again[0][k]).name for k in ("thumb", "screen"))        # copies no page uses any more are removed


def test_hand_and_arm_accessories_keep_their_own_step_and_callout(lib):
    model = Model.load(FIXTURES / "odd.mpd")
    book = instructions.Booklet(model, lib, 156, 141, 50)
    assert [[p[0] for p in s["new"]] for s in book.steps] == [["9003.dat", "3819.dat"],
                                                              ["9015.dat", "9013.dat", "9014.dat", "9016.dat"]]
    assert [[p[0] for p in parts] for parts, _ in book.needed(0)] == [["9003.dat", "3819.dat"]]
    assert [[p[0] for p in parts] for parts, _ in book.needed(1)] == [["9015.dat"], ["9013.dat"], ["9014.dat"], ["9016.dat"]]


def test_two_close_figures_are_two_callouts(lib):
    book = instructions.Booklet(Model.load(FIXTURES / "pair.mpd"), lib, 156, 141, 50)
    assert len(book.steps) == 1
    assert [([(p[0], p[1]) for p in parts], n) for parts, n in book.needed(0)] == [
        ([("9003.dat", "4"), ("3818.dat", "4"), ("3819.dat", "4"), ("3820.dat", "14"), ("3820.dat", "14")], 1),
        ([("9003.dat", "1"), ("9017.dat", "1"), ("3819.dat", "1"), ("3820.dat", "0"), ("3820.dat", "0")], 1)]


def test_torso_unit_is_one_callout(lib):
    model = Model.load(FIXTURES / "figure.mpd")
    assert instructions.Booklet(model, lib, 156, 141, 50).in_callout == {"fig.ldr"}      # a plain figure: a callout
    book = instructions.Booklet(model, lib, 156, 141, 50, {"fig.ldr": "figure"})
    needed = book.needed(0)
    assert [n for _, n in needed] == [1, 1]
    assert [[p[0] for p in parts] for parts, _ in needed] == [
        ["9004.dat"], ["9003.dat", "3818.dat", "3819.dat", "3820.dat", "3820.dat"]]
    assert np.allclose(needed[1][0][0][2], np.eye(4)) and np.allclose(needed[1][0][1][2][:3, 3], [-15.552, 9, 0])
    assert book.figures == {"fig.ldr"} and book.callouts == {}
    assert book.figure_of[2] == [("fig.ldr", [0, 1], 2)]       # built on a figure page, "2x"
    assert [n for _, n in book.needed(2)] == [1, 2]            # the plate, and the finished figure twice
    assert [page["kind"] for page in book.pages()] == ["figures", "steps", "steps"]
    assert book.numbers() == {0: 1, 1: 1, 2: 2, 3: 3}


def test_booklet_has_no_arm_step_and_lists_torso_units(lib, tmp_path):
    model = Model.load(FIXTURES / "figure.mpd")
    files, steps = instructions.build_with_steps(model, lib, (156, 141), tmp_path / "missing.png", tmp_path / "print",
                                                 dpi=50)
    assert [(s["page"], s["step"]) for s in steps] == [(2, 1), (2, 2), (2, 1), (3, 2)]    # the figure in a callout
    placed = model.placements(lib)
    count, parts = instructions.elements(placed, instructions.torso.units(lib, [(r, m, p) for r, _, m, p in placed]))
    unit = ("9003.dat", "4", (("3818.dat", "4"), ("3819.dat", "4"), ("3820.dat", "14"), ("3820.dat", "14")))
    assert sum(count.values()) == 8 and count[unit] == 2 and len(parts[unit]) == 5


def test_nesting_order_for_hand_binding():
    assert instructions.nesting(16) == ["sheet 1: outside 16|1, inside 2|15", "sheet 2: outside 14|3, inside 4|13",
                                        "sheet 3: outside 12|5, inside 6|11", "sheet 4: outside 10|7, inside 8|9"]
    assert instructions.nesting(8) == ["sheet 1: outside 8|1, inside 2|7", "sheet 2: outside 6|3, inside 4|5"]
    assert instructions.nesting(12) == ["sheet 1: outside 12|1, inside 2|11", "sheet 2: outside 10|3, inside 4|9",
                                        "sheet 3: outside 8|5, inside 6|7"]
    twenty = instructions.nesting(20)
    assert twenty[0] == "sheet 1: outside 20|1, inside 2|19" and twenty[-1] == "sheet 5: outside 12|9, inside 10|11"
    for n in (6, 10, 18):
        with pytest.raises(ValueError, match="multiple of 4"):
            instructions.nesting(n)


def test_inventory_setting_precedence_and_validation():
    assert instructions.inventory_setting({}, None) is True
    assert instructions.inventory_setting({"inventory_pages": False}, None) is False
    assert instructions.inventory_setting({"inventory_pages": False}, True) is True       # --inventory
    assert instructions.inventory_setting({"inventory_pages": True}, False) is False      # --no-inventory
    assert instructions.inventory_setting({}, False) is False
    for bad in ("no", 0, None):
        with pytest.raises(SystemExit, match="inventory_pages"):
            instructions.inventory_setting({"inventory_pages": bad}, None)


def test_inventory_pages_are_optional(lib, tmp_path):
    model = Model.load(FIXTURES / "steps.mpd")
    counts = {}
    for inventory in (True, False):
        instructions.build(model, lib, (156, 141), tmp_path / "missing.png", tmp_path / "print", dpi=50,
                           inventory=inventory)
        counts[inventory] = len(list((tmp_path / "print" / "pages").glob("p[0-9][0-9].png")))
    assert counts[True] > counts[False] >= 2         # cover and steps stay; stale inventory pages are removed


def test_a4_booklet_two_up_with_flip_test(lib, tmp_path):
    model = Model.load(FIXTURES / "steps.mpd")
    files = instructions.build(model, lib, (216, 161), tmp_path / "missing.png", tmp_path / "print", dpi=50)
    out = tmp_path / "a4"
    out.mkdir()
    made, scale = a4.booklet(files, instructions.imposition(len(files)), 216, 161, instructions.BLEED, out)
    assert [p.name for p in made] == ["booklet_A4_duplex.pdf", "booklet_A4_duplex_back_rotated.pdf",
                                      "booklet_A4_flip_test.pdf"]
    assert scale == a4.booklet_scale(216, 161, instructions.BLEED) < 1
    for path in made[:2]:
        reader = PdfReader(path)
        assert len(reader.pages) == len(files) // 2
        page = reader.pages[0].mediabox
        assert (float(page.width) * 25.4 / 72, float(page.height) * 25.4 / 72) == pytest.approx((297, 210), abs=0.5)
    assert len(PdfReader(made[2]).pages) == 2
    plain = np.asarray(PdfReader(made[0]).pages[1].images[0].image.convert("L"))
    turned = np.asarray(PdfReader(made[1]).pages[1].images[0].image.convert("L"))
    assert np.abs(plain.astype(int) - turned[::-1, ::-1]).mean() < 2         # every back side turned 180 degrees
    assert np.abs(plain.astype(int) - turned).mean() > 5


def test_callout_too_crowded_for_a_full_page_gets_pages_unless_forced(lib):
    model = Model.load(FIXTURES / "steps.mpd")
    assert instructions.Booklet(model, lib, 40, 40, 50).in_callout == set()                 # a tiny page has no room
    assert instructions.Booklet(model, lib, 40, 40, 50, {"sub.ldr": "callout"}).in_callout == {"sub.ldr"}


FIGURE = ("0 FILE main.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n1 16 0 -8 0 1 0 0 0 1 0 0 0 1 fig.ldr\n0 STEP\n"
          "0 FILE fig.ldr\n1 1 0 -32 0 1 0 0 0 1 0 0 0 1 9004.dat\n1 4 0 -64 0 1 0 0 0 1 0 0 0 1 9003.dat\n"
          "1 4 -15.552 -55 0 0.985 -0.17 0 0.17 0.985 0 0 0 1 3818.dat\n"
          "1 4 15.552 -55 0 0.985 0.17 0 -0.17 0.985 0 0 0 1 3819.dat\n"
          "1 14 0 -88 0 1 0 0 0 1 0 0 0 1 9002.dat\n1 0 0 -112 0 1 0 0 0 1 0 0 0 1 9001.dat\n"
          "1 0 -40 -50 -10 1 0 0 0 1 0 0 0 1 9011.dat\n0 STEP\n"
          "0 FILE fig_alt.ldr\n1 1 0 -32 0 1 0 0 0 1 0 0 0 1 9004.dat\n1 4 0 -64 0 1 0 0 0 1 0 0 0 1 9003.dat\n"
          "1 4 -15.552 -55 0 0.985 -0.17 0 0.17 0.985 0 0 0 1 3818.dat\n"
          "1 4 15.552 -55 0 0.985 0.17 0 -0.17 0.985 0 0 0 1 3819.dat\n"
          "1 14 0 -88 0 1 0 0 0 1 0 0 0 1 9002.dat\n1 2 0 -112 0 1 0 0 0 1 0 0 0 1 9001.dat\n")


def test_figure_with_alternative_looks_gets_a_page_of_its_own(lib, tmp_path):
    book = instructions.Booklet(mpd(tmp_path, FIGURE), lib, 156, 141, 50)
    assert book.figures == {"fig.ldr"} and book.in_callout == set()
    assert [page["kind"] for page in book.pages()] == ["figures", "steps"]
    plain = instructions.Booklet(mpd(tmp_path, FIGURE.split("0 FILE fig_alt.ldr")[0]), lib, 156, 141, 50)
    assert plain.figures == set() and plain.in_callout == {"fig.ldr"}


def test_figure_callout_shows_mini_steps_facing_the_reader(lib, tmp_path):
    book = instructions.Booklet(mpd(tmp_path, FIGURE.split("0 FILE fig_alt.ldr")[0]), lib, 156, 141, 50)
    (i,) = book.callouts
    (box,), ok = book.callout_layout(i)
    assert ok and box["name"] == "fig.ldr"
    frames = [[p[0] for p in parts] for parts, _ in box["art"]["frames"]]
    assert [len(f) for f in frames] == [4, 5, 7]
    assert set(frames[0]) == {"9004.dat", "9003.dat", "3818.dat", "3819.dat"}          # legs and torso
    assert set(frames[1]) - set(frames[0]) == {"9002.dat"}                              # the head
    assert set(frames[2]) - set(frames[1]) == {"9001.dat", "9011.dat"}                  # hair and what it holds
    assert [sorted(new) for _, new in box["art"]["frames"]] == [[], [4], [5, 6]]
    assert box["art"]["view"] == instructions.FIGURE_VIEW                               # an unturned figure: the usual view


def facing_camera(view: tuple, m: np.ndarray) -> float:
    """Cosine between where a part's face looks (-Z of the part) and the direction to the camera."""
    return float(-(instructions.view(*view) @ -m[:3, 2])[2])


@pytest.mark.parametrize("turn, head", [(180, 0), (90, 0), (0, 35), (-120, -50)])
def test_figure_view_faces_the_head_whatever_the_figure_turns(lib, tmp_path, turn, head):
    """A figure turned in its file (sitting sideways at a table) or with a turned head is still drawn from the front,
    3/4 like the box portraits: its face to the reader, the torso as frontal as it can."""
    def rot(deg: float) -> str:
        a = np.radians(deg)
        return f"{np.cos(a):.6f} 0 {np.sin(a):.6f} 0 1 0 {-np.sin(a):.6f} 0 {np.cos(a):.6f}"
    text = (f"0 FILE main.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n1 16 0 -8 0 1 0 0 0 1 0 0 0 1 fig.ldr\n0 STEP\n"
            f"0 FILE fig.ldr\n1 1 0 -32 0 {rot(turn)} 9004.dat\n1 4 0 -64 0 {rot(turn)} 9003.dat\n"
            f"1 14 0 -88 0 {rot(turn + head)} 9002.dat\n")
    book = instructions.Booklet(mpd(tmp_path, text), lib, 156, 141, 50)
    parts = {n: m for n, _, m in book.figure_parts("fig.ldr")}
    v = book.figure_view(book.figure_parts("fig.ldr"))
    assert facing_camera(v, parts["9002.dat"]) == pytest.approx(np.cos(np.radians(instructions.FIGURE_TURN)) * np.cos(
        np.radians(v[1])), abs=1e-3)                                                     # the face 3/4 to the reader
    assert facing_camera(v, parts["9003.dat"]) > 0.8                                    # the torso from the front too
    (box,), _ = book.callout_layout(*book.callouts)
    assert box["art"]["view"] == v                                                       # the callout uses it


def test_figure_is_taken_apart_in_assembly_order(lib, tmp_path):
    book = instructions.Booklet(mpd(tmp_path, FIGURE), lib, 156, 141, 50)
    assert book.figures == {"fig.ldr"}
    parts = book.figure_parts("fig.ldr")
    moved = {n: m[:3, 3] - before[2][:3, 3] for (n, _, m), before in zip(book.exploded(parts), parts)}
    assert moved["9004.dat"][1] > 0 and moved["9003.dat"][1] == 0           # legs down, torso stays
    assert moved["3818.dat"][1] == 0                                         # the arms go with the torso
    assert moved["9001.dat"][1] < moved["9002.dat"][1] < 0                   # hair above the head, both up
    assert moved["9011.dat"][0] < 0                                          # the mug out to the side it is held on


def test_alternative_look_lists_only_its_own_parts_and_is_in_the_inventory(lib, tmp_path):
    book = instructions.Booklet(mpd(tmp_path, FIGURE), lib, 156, 141, 50)
    assert book.alts == {"fig.ldr": ["fig_alt.ldr"]}
    assert [([(p[0], p[1]) for p in parts], n) for parts, n in book.alt_needed("fig.ldr", "fig_alt.ldr")] == [
        ([("9001.dat", "2")], 1)]
    keys, count, _ = book.inventory()
    assert count[("9001.dat", "2", ())] == 1 and count[("9001.dat", "0", ())] == 1
    files = instructions.build(book.model, lib, (156, 141), tmp_path / "missing.png", tmp_path / "print", dpi=50)
    assert len(files) % 4 == 0


def test_element_ids_from_parts_report(tmp_path):
    assert instructions.element_ids(tmp_path) == {}
    (tmp_path / "orders").mkdir()
    (tmp_path / "orders" / "parts_report.md").write_text(
        "## All parts\n\n| Part (LDraw) | BrickLink | Colour LDraw / BrickLink / LEGO | Element | Qty | quotes.json item |\n"
        "|---|---|---|---|---|---|\n| 3001.dat | 3001 | 4 / 5 / Bright red | 300121 | 2 | 3001|5 |\n"
        "| 3002.dat | 3002 | 1 / 7 / Bright blue | - | 1 | 3002|7 |\n")
    assert instructions.element_ids(tmp_path) == {("3001.dat", "4"): "300121"}


def test_booklet_style_from_theme():
    assert instructions.booklet_style({}) == {}
    assert instructions.booklet_style({"theme": {"band": "#7b3fae", "accent": None}}) == {"bar": (0x7b, 0x3f, 0xae)}
    style = instructions.booklet_style({"theme": {"band": "#7b3fae", "accent": "#f2b705",
                                                  "booklet_pages": ["#ffffff", "#000000"]}})
    assert style == {"bar": (0xf2, 0xb7, 0x05), "page": ((255, 255, 255), (0, 0, 0))}
    with pytest.raises(SystemExit, match="booklet_pages"):
        instructions.booklet_style({"theme": {"booklet_pages": ["white", "#000000"]}})


def test_page_has_gradient_progress_bar_and_big_model(lib, tmp_path):
    model = Model.load(FIXTURES / "steps.mpd")
    book = instructions.Booklet(model, lib, 156, 141, 100, style={"bar": (200, 0, 100)})
    img = next(book.content_pages(2, 8))
    a = np.asarray(img).astype(int)
    assert tuple(a[2, a.shape[1] // 2]) == pytest.approx(instructions.PAGE_TOP, abs=2)
    assert tuple(a[-2, a.shape[1] // 2]) == pytest.approx(instructions.PAGE_BOTTOM, abs=2)
    assert ((a[..., 0] == 200) & (a[..., 1] == 0) & (a[..., 2] == 100)).sum() > 50          # the bar, theme colour
    assert all(page["scale"] >= instructions.SHARE_MIN for page in book.pages())          # small models drawn big
