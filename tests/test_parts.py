import json
import sys
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest

import catalog
import parts
from catalog import Catalog
from legoset.mpd import Model
from test_catalog import FakeOpener, with_csv, with_key

FIXTURES = Path(__file__).parent / "fixtures"


def place(part: str, colour: str, path: tuple = ("main.ldr",)) -> tuple:
    return (part, colour, np.eye(4), path)


def make_row(**kw) -> dict:
    row = {"part": "3001.dat", "colour": "4", "qty": 2, "rebrickable": "3001", "bricklink": "3001", "brickowl": None,
           "bl_colour": 5, "element_ids": ["300121"], "available": True, "verified": True}
    return {**row, **kw}


def test_bom_counts_and_subbuilds(lib, tmp_path):
    mpd = tmp_path / "set.mpd"
    mpd.write_text("0 FILE main.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 sub.ldr\n1 4 0 -8 0 1 0 0 0 1 0 0 0 1 sub.ldr\n"
                   "1 1 0 0 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n0 NOFILE\n"
                   "0 FILE sub.ldr\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 box2x2.dat\n0 NOFILE\n")
    got = parts.bom(Model.load(mpd).placements(lib), lib)
    assert got == {("box2x2.dat", "4"): 2, ("plate1x1.dat", "1"): 1}


def test_piece_count_excludes_spares(lib):
    base = {("box2x2.dat", "4"): 3, ("plate1x1.dat", "1"): 4}
    assert parts.piece_count(base) == 7
    assert parts.piece_count(parts.spares(base, lib)) == 8
    assert parts.piece_count(base) == 7


def test_spares_small_parts(lib):
    got = parts.spares({("box2x2.dat", "4"): 12, ("plate1x1.dat", "1"): 3, ("plate1x1.dat", "4"): 10}, lib)
    assert got == {("box2x2.dat", "4"): 12, ("plate1x1.dat", "1"): 4, ("plate1x1.dat", "4"): 12}


def test_bricklink_xml_parses_and_has_colour_ids():
    rows = [make_row(), make_row(part="6141.dat", bricklink="4073", bl_colour=34, qty=1)]
    items = ElementTree.fromstring(parts.bricklink_xml(rows)).findall("ITEM")
    assert [i.findtext("ITEMTYPE") for i in items] == ["P", "P"]
    assert [i.findtext("ITEMID") for i in items] == ["3001", "4073"]
    assert items[0].findtext("COLOR") == "5" and items[0].findtext("MINQTY") == "2"
    assert items[1].findtext("COLOR") == "34"


def test_bricklink_xml_refuses_item_without_colour():
    with pytest.raises(ValueError, match="3626c.dat colour 1"):
        parts.bricklink_xml([make_row(part="3626c.dat", colour="1", bl_colour=None)])


def test_pick_a_brick_csv_sorted_empty_last():
    rows = [make_row(element_ids=[], part="9.dat", rebrickable="9"), make_row(element_ids=["400"]),
            make_row(element_ids=["300"], rebrickable="3002")]
    lines = parts.pick_a_brick_csv(rows).splitlines()
    assert lines[0] == "element_id,part,colour,lego_colour,qty,other_element_ids,item,found_on_pab"
    assert [l.split(",")[0] for l in lines[1:]] == ["300", "400", ""]


def test_pick_a_brick_prefers_newest_element_and_lists_others():
    row = make_row(element_ids=["614127", "4189523"], lego_colour="Bright Yellowish Green", qty=3)
    assert parts.element_for(row) == "4189523"
    assert parts.pick_a_brick_csv([row]).splitlines()[1] == "4189523,3001,4,Bright Yellowish Green,3,614127,3001|5,"


def test_pick_a_brick_upload_csv_format():
    rows = [make_row(element_ids=["6284572"], qty=78), make_row(element_ids=[], part="9.dat"),
            make_row(element_ids=["300121"], qty=2), make_row(element_ids=["300121"], qty=1, part="3001b.dat")]
    assert parts.pick_a_brick_upload_csv(rows) == "elementId,quantity\n300121,3\n6284572,78\n"


def test_custom_part_maps_to_base(lib, tmp_path):
    (tmp_path / "parts").mkdir()
    (tmp_path / "parts" / "custom1.dat").write_text("0 Custom head\n0 !BASE plate1x1.dat\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 s/cube.dat\n")
    custom = type(lib)([tmp_path, *lib.roots])
    assert parts.bom([place("custom1.dat", "1"), place("plate1x1.dat", "1")], custom) == {("plate1x1.dat", "1"): 2}


def test_report_lists_unverified():
    rows = [make_row(verified=False, part="3626c.dat", bricklink="3626c", available=None),
            make_row(colour="5", available=False, element_ids=[])]
    text = parts.report_md(rows, 4, 5)
    assert "3626c" in text and "Unverified ids" in text
    assert "colour 5" in text.split("Not produced")[1].split("Availability unknown")[0]


def make_project(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"ldraw": str(FIXTURES / "ldraw")}))
    project_dir = root / "proj"
    (project_dir / "model").mkdir(parents=True)
    (project_dir / "model" / "set.mpd").write_text(
        "0 FILE set.mpd\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 box2x2.dat\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 box2x2.dat\n")
    (project_dir / "project.json").write_text(json.dumps({"pieces": 99, "model": "model/set.mpd"}))
    return project_dir


@pytest.fixture
def mocked_api(monkeypatch) -> FakeOpener:
    """Catalog.open answers from the hand-written Rebrickable responses in fixtures/rebrickable, never the network."""
    opener = FakeOpener()
    monkeypatch.setattr(Catalog, "open", classmethod(lambda cls, root, offline=False, _=None: cls(root, offline, opener)))
    return opener


def test_reads_the_model_named_in_project_json(tmp_path, capsys, mocked_api):
    project_dir = make_project(tmp_path)
    with_key(project_dir.parent)
    (project_dir / "model" / "set.mpd").rename(project_dir / "model" / "other.mpd")
    (project_dir / "project.json").write_text(json.dumps({"pieces": 99, "model": "model/other.mpd"}))
    parts.main([str(project_dir), "--no-spares", "--unverified-ok"])
    assert capsys.readouterr().out.strip() == "pieces: 99 -> 2"


def test_export_writes_files_and_updates_pieces(tmp_path, capsys, mocked_api):
    project_dir = make_project(tmp_path)
    with_key(project_dir.parent)
    parts.main([str(project_dir), "--no-spares", "--unverified-ok"])   # box2x2 is a test part Rebrickable lacks
    assert capsys.readouterr().out.strip() == "pieces: 99 -> 2"
    assert json.loads((project_dir / "project.json").read_text())["pieces"] == 2
    for name in ("bricklink_wanted.xml", "pick_a_brick_upload.csv", "pick_a_brick_checklist.csv", "parts_report.md"):
        assert (project_dir / "orders" / name).is_file()
    item = ElementTree.fromstring((project_dir / "orders" / "bricklink_wanted.xml").read_text()).find("ITEM")
    assert item.findtext("COLOR") == "5"           # LDraw red 4 = BrickLink 5, from the colour table
    report = (project_dir / "orders" / "parts_report.md").read_text()
    assert "| box2x2.dat | box2x2 | 4 / 5 / Bright Red | - | 2 | box2x2|5 |" in report
    quotes = json.loads((project_dir / "orders" / "quotes.json").read_text())
    assert quotes == {"currency": None, "rates": {}, "items": {"box2x2|5": 2}, "shops": []}


def test_without_key_the_public_catalog_gives_pick_a_brick_lists(tmp_path, capsys):
    """No Rebrickable account: element ids come from the CSV catalog; only the BrickLink wanted list needs the key."""
    project_dir = make_project(tmp_path)
    (project_dir / "model" / "set.mpd").write_text(
        "0 FILE set.mpd\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n"
        "1 1 0 -24 0 1 0 0 0 1 0 0 0 1 3001.dat\n")
    (project_dir / "model" / "parts").mkdir()
    (project_dir / "model" / "parts" / "3001.dat").write_text("0 Brick 2 x 4\n1 16 0 0 0 40 0 0 0 24 0 0 0 20 s/cube.dat\n")
    with_csv(project_dir.parent)
    orders = project_dir / "orders"
    orders.mkdir()
    (orders / "bricklink_wanted.xml").write_text("<INVENTORY/>")      # from an earlier model: no longer valid
    parts.main([str(project_dir), "--no-spares"])
    out = capsys.readouterr().out
    assert "No Rebrickable key" in out and "no BrickLink wanted list" in out and "pieces: 99 -> 3" in out
    assert not (orders / "bricklink_wanted.xml").exists()
    assert (orders / "pick_a_brick_upload.csv").read_text() == "elementId,quantity\n300121,2\n300123,1\n"
    checklist = (orders / "pick_a_brick_checklist.csv").read_text()
    assert "300121,3001,4,Red,2,,3001|Red," in checklist
    report = (orders / "parts_report.md").read_text()
    assert "## Without a Rebrickable key" in report and "element id" in report
    assert "| 3001.dat | - | 4 / - / Red | 300121 | 2 | 3001|Red |" in report
    assert "Unverified ids\n\nNone." in report                    # not every line flagged as a problem
    quotes = json.loads((orders / "quotes.json").read_text())
    assert quotes["items"] == {"3001|Blue": 1, "3001|Red": 2}


def test_without_key_or_catalog_says_what_to_download(tmp_path):
    project_dir = make_project(tmp_path)
    with pytest.raises(SystemExit) as err:
        parts.export(project_dir)
    message = str(err.value)
    assert "catalog.py ROOT download" in message and "optional" in message
    assert not (project_dir / "orders").exists()
    assert json.loads((project_dir / "project.json").read_text())["pieces"] == 99


def test_colour_without_bricklink_writes_nothing(tmp_path, mocked_api):
    project_dir = make_project(tmp_path)
    with_key(project_dir.parent)
    (project_dir / "model" / "set.mpd").write_text("0 FILE set.mpd\n1 9999 0 0 0 1 0 0 0 1 0 0 0 1 box2x2.dat\n")
    with pytest.raises(SystemExit, match="box2x2.dat colour 9999") as err:
        parts.export(project_dir, with_spares=False)
    assert "Nothing was written" in str(err.value)
    assert not (project_dir / "orders").exists()


def test_rate_limited_export_says_wait(tmp_path):
    project_dir = make_project(tmp_path)
    with_key(project_dir.parent)
    blocked = Catalog(project_dir.parent, opener=FakeOpener(status=429))
    with pytest.raises(SystemExit, match="Wait an hour"):
        parts.export(project_dir, with_spares=False, catalog=blocked)


def test_unverified_parts_stop_without_the_flag(tmp_path, mocked_api):
    project_dir = make_project(tmp_path)
    with_key(project_dir.parent)
    with pytest.raises(SystemExit, match="--unverified-ok") as err:
        parts.export(project_dir, with_spares=False)
    assert "box2x2.dat colour 4" in str(err.value) and "checked them by hand" in str(err.value)
    assert not (project_dir / "orders").exists()


def test_block_part_way_stops_even_with_colours(tmp_path):
    # call 1: box2x2 unknown, call 2: colour table, call 3 (plate1x1) is blocked; the colour of plate1x1 is known
    project_dir = make_project(tmp_path)
    with_key(project_dir.parent)
    (project_dir / "model" / "set.mpd").write_text(
        "0 FILE set.mpd\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 box2x2.dat\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n")
    catalog = Catalog(project_dir.parent, opener=FakeOpener(status=429, fail_after=2))
    with pytest.raises(SystemExit, match="Wait an hour"):
        parts.export(project_dir, with_spares=False, catalog=catalog, unverified_ok=True)
    assert not (project_dir / "orders").exists()


def test_order_problems_block_beats_the_flag():
    rows = [make_row(part="6141.dat", bricklink="6141", bl_colour=34, verified=False)]
    assert "Wait an hour" in parts.order_problems(rows, blocked=True, unverified_ok=True)
    assert "--unverified-ok" in parts.order_problems(rows, blocked=False)
    assert parts.order_problems(rows, blocked=False, unverified_ok=True) == ""


def test_partial_block_rows_fall_back_to_ldraw_numbers(tmp_path):
    root = tmp_path
    (root / "tools").mkdir()
    with_key(root)
    catalog = Catalog(root, opener=FakeOpener(status=429, fail_after=3))   # 3068b resolves fully, then blocked
    rows = parts.rows_for({("6141.dat", "27"): 3, ("3068b.dat", "2"): 78}, catalog)
    by_part = {r["part"]: r for r in rows}
    assert by_part["3068b.dat"]["bricklink"] == "3068" and by_part["3068b.dat"]["verified"]
    assert by_part["6141.dat"]["bricklink"] == "6141" and by_part["6141.dat"]["bl_colour"] == 34   # not 4073
    assert catalog.blocked and "Wait an hour" in parts.order_problems(rows, catalog.blocked, unverified_ok=True)


def test_seed_quotes_merges_keys_and_keeps_jobs_and_shops(tmp_path):
    path = tmp_path / "quotes.json"
    path.write_text(json.dumps({"currency": "CZK", "rates": {}, "items": {"old|1": 5, "job:box": 1},
                                "shops": [{"name": "Shop A"}]}))
    rows = [make_row(bricklink="3068", bl_colour=6, qty=40), make_row(part="3068b.dat", bricklink="3068", bl_colour=6,
                                                                       qty=38)]
    parts.seed_quotes(path, rows)
    got = json.loads(path.read_text())
    assert got["items"] == {"3068|6": 78, "job:box": 1} and got["shops"] == [{"name": "Shop A"}]
    assert got["currency"] == "CZK"


def test_export_renumbers_parts_for_bricklink(tmp_path, mocked_api):
    project_dir = make_project(tmp_path)
    with_key(project_dir.parent)
    rows = parts.rows_for({("6141.dat", "27"): 3, ("3068b.dat", "2"): 78}, Catalog.open(project_dir.parent))
    items = ElementTree.fromstring(parts.bricklink_xml(rows)).findall("ITEM")
    assert {(i.findtext("ITEMID"), i.findtext("COLOR"), i.findtext("MINQTY")) for i in items} == {
        ("4073", "34", "3"), ("3068", "6", "78")}
    assert parts.pick_a_brick_upload_csv(rows) == "elementId,quantity\n4189523,3\n4524386,78\n"
    assert {r["lego_colour"] for r in rows} == {"Bright Yellowish Green", "Dark Green"}


def test_catalog_download_subcommand(tmp_path, monkeypatch):
    project_dir = make_project(tmp_path)
    calls = []
    monkeypatch.setattr(Catalog, "download_csv", lambda self: calls.append(self.cache_dir) or 2_000_000)
    catalog.main([str(project_dir), "download"])
    assert len(calls) == 1
    assert "ask the user first" in catalog.__doc__


def test_bom_keeps_arms_and_hands_but_piece_count_has_one_per_torso(lib):
    placed = Model.load(FIXTURES / "figure.mpd").placements(lib)
    got = parts.bom(placed, lib)
    assert got == {("plate1x1.dat", "4"): 1, ("9004.dat", "1"): 2, ("9003.dat", "4"): 2, ("9002.dat", "14"): 2,
                   ("3818.dat", "4"): 2, ("3819.dat", "4"): 2, ("3820.dat", "14"): 5}
    assert parts.piece_count(got) == 16
    assert parts.model_pieces(placed, lib) == 8
    assert parts.torso_notes(placed, lib) == [
        "- 2x torso 9003.dat colour 4 with 1x 3818.dat colour 4, 1x 3819.dat colour 4, 2x 3820.dat colour 14"]


def test_two_close_figures_count_one_piece_per_torso(lib):
    placed = Model.load(FIXTURES / "pair.mpd").placements(lib)
    assert parts.model_pieces(placed, lib) == 2
    assert parts.torso_notes(placed, lib) == [
        "- 1x torso 9003.dat colour 1 with 1x 3819.dat colour 1, 2x 3820.dat colour 0, 1x 9017.dat colour 1",
        "- 1x torso 9003.dat colour 4 with 1x 3818.dat colour 4, 1x 3819.dat colour 4, 2x 3820.dat colour 14"]


def test_hand_and_arm_accessories_stay_pieces(lib):
    placed = Model.load(FIXTURES / "odd.mpd").placements(lib)
    assert parts.model_pieces(placed, lib) == 5               # only the real left arm joins the torso
    assert parts.torso_notes(placed, lib) == ["- 1x torso 9003.dat colour 4 with 1x 3819.dat colour 4"]


def test_report_lists_torso_arm_and_hand_colours():
    notes = ["- 2x torso 9003.dat colour 4 with 1x 3818.dat colour 4"]
    text = parts.report_md([make_row()], 3, 9, notes)
    assert "## Minifig torsos" in text and notes[0] in text
    assert "Minifig torsos" not in parts.report_md([make_row()], 3, 9)


def test_export_orders_arms_and_hands_but_counts_torso_units(tmp_path, capsys, mocked_api):
    project_dir = make_project(tmp_path)
    (project_dir / "model" / "set.mpd").write_text((FIXTURES / "figure.mpd").read_text())
    with_key(project_dir.parent)
    parts.main([str(project_dir), "--no-spares", "--unverified-ok"])
    assert capsys.readouterr().out.strip() == "pieces: 99 -> 8"
    items = ElementTree.fromstring((project_dir / "orders" / "bricklink_wanted.xml").read_text()).findall("ITEM")
    assert {i.findtext("ITEMID"): i.findtext("MINQTY") for i in items}["3818"] == "2"
    assert sum(int(i.findtext("MINQTY")) for i in items) == 16
    assert "with 1x 3818.dat colour 4" in (project_dir / "orders" / "parts_report.md").read_text()
