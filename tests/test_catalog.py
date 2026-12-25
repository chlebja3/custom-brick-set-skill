import functools
import gzip
import json
import os
import time
from pathlib import Path

import pytest

import catalog
from catalog import Catalog

FIXTURES = Path(__file__).parent / "fixtures"


class FakeOpener:
    """Answers from the hand-written Rebrickable responses in fixtures/rebrickable; with fail_after=N the calls after
    the first N get `status` (a block part-way)."""

    def __init__(self, status: int = 200, fail_after: int = 0):
        self.status = status
        self.fail_after = fail_after
        self.calls = []

    def __call__(self, url: str, headers: dict) -> tuple:
        self.calls.append((url, headers))
        if self.status != 200 and len(self.calls) > self.fail_after:
            return self.status, b"{}"
        if "/colors/?" in url and "/parts/" not in url:
            name = "colors.json"
        elif "/colors/" in url:
            name = f"part_colors_{url.split('/parts/')[1].split('/')[0]}.json"
        elif "ldraw_id=" in url:
            name = f"parts_{url.split('ldraw_id=')[1]}.json"
        else:
            raise AssertionError(url)
        path = FIXTURES / "rebrickable" / name
        return 200, (path if path.is_file() else FIXTURES / "rebrickable" / "parts_unknown.json").read_bytes()


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "tools").mkdir()
    return tmp_path


def with_key(root: Path) -> None:
    (root / "tools" / "rebrickable_key.txt").write_text("SECRET\n")


def with_csv(root: Path) -> None:
    cache = root / "tools" / "cache" / "rebrickable"
    cache.mkdir(parents=True, exist_ok=True)
    for name in ("colors", "elements", "parts"):
        data = (FIXTURES / "rebrickable_csv" / f"{name}.csv").read_bytes()
        (cache / f"{name}.csv.gz").write_bytes(gzip.compress(data))


def test_resolve_with_api(root):
    with_key(root)
    opener = FakeOpener()
    got = Catalog.open(root, opener=opener).resolve("3001.dat", "4")
    assert got == {"rebrickable": "3001", "bricklink": "3001", "brickowl": "1234567", "bl_colour": 5,
                   "element_ids": ["300121"], "available": True, "verified": True}
    assert all(h["Authorization"] == "key SECRET" for _, h in opener.calls)


def test_resolve_csv_fallback_unverified(root):
    with_csv(root)
    got = Catalog.open(root).resolve("3001.dat", "4")
    assert got["verified"] is False
    assert got["bricklink"] == "3001" and got["brickowl"] is None and got["bl_colour"] is None
    assert got["element_ids"] == ["300121"] and got["available"] is True


def test_offline_ignores_key(root):
    with_key(root)
    with_csv(root)
    opener = FakeOpener()
    got = Catalog.open(root, offline=True, opener=opener).resolve("3626c.dat", "1")
    assert opener.calls == []
    assert got["bricklink"] == "3626c" and got["verified"] is False and got["available"] is None


def test_429_switches_to_csv_without_retry(root):
    with_key(root)
    with_csv(root)
    opener = FakeOpener(status=429)
    got = Catalog.open(root, opener=opener).resolve("3001.dat", "4")
    assert len(opener.calls) == 1
    assert got["verified"] is False and got["available"] is True


def test_unavailable_combo_flagged(root):
    with_key(root)
    got = Catalog.open(root, opener=FakeOpener()).resolve("3001.dat", "5")
    assert got["available"] is False and got["element_ids"] == [] and got["bl_colour"] == 47
    with_csv(root)
    assert Catalog.open(root, offline=True).resolve("3001.dat", "5")["available"] is False


def test_results_cached(root):
    with_key(root)
    opener = FakeOpener()
    first = Catalog.open(root, opener=opener).resolve("3001.dat", "4")
    count = len(opener.calls)
    assert count > 0
    again = Catalog.open(root, opener=opener).resolve("3001.dat", "4")
    assert again == first and len(opener.calls) == count
    assert json.loads((root / "tools" / "cache" / "rebrickable" / "colours.json").read_text())["4"]["bl"] == 5


def test_api_unknown_part_without_csv_degrades_and_is_cached(root):
    with_key(root)
    opener = FakeOpener()
    got = Catalog.open(root, opener=opener).resolve("99999.dat", "4")
    assert got["verified"] is False and got["available"] is None and got["bricklink"] == "99999"
    count = len(opener.calls)
    assert Catalog.open(root, opener=opener).resolve("99999.dat", "4") == got
    assert len(opener.calls) == count


def test_blocked_fallback_is_retried_not_pinned(root):
    with_key(root)
    blocked = FakeOpener(status=429)
    assert Catalog.open(root, opener=blocked).resolve("3001.dat", "4")["available"] is None
    good = FakeOpener()
    assert Catalog.open(root, opener=good).resolve("3001.dat", "4")["verified"] is True


def test_429_then_later_parts_degrade_without_csv(root):
    with_key(root)
    opener = FakeOpener(status=429)
    catalog = Catalog.open(root, opener=opener)
    for part in ("3001.dat", "3002.dat"):
        got = catalog.resolve(part, "4")
        assert got["verified"] is False and got["available"] is None
    assert len(opener.calls) == 1


@pytest.mark.parametrize("ldraw, colour, bricklink, bl_colour, brickowl", [
    ("6141.dat", "27", "4073", 34, "614100"),      # LDraw 6141 is sold as 4073 on BrickLink
    ("3068b.dat", "2", "3068", 6, "306800"),       # BrickLink dropped the "b"
])
def test_api_renumbers_parts_for_bricklink(root, ldraw, colour, bricklink, bl_colour, brickowl):
    with_key(root)
    got = Catalog.open(root, opener=FakeOpener()).resolve(ldraw, colour)
    assert (got["bricklink"], got["bl_colour"], got["brickowl"]) == (bricklink, bl_colour, brickowl)
    assert got["verified"] is True and got["available"] is True


def test_colour_mapping_one_call_and_cached(root):
    with_key(root)
    opener = FakeOpener()
    catalog = Catalog.open(root, opener=opener)
    assert catalog.colour("27") == {"rb": 27, "bl": 34, "bl_name": "Lime", "lego_name": "Bright Yellowish Green"}
    assert catalog.colour(2)["lego_name"] == "Dark Green" and catalog.colour("2")["bl"] == 6
    assert catalog.colour("9999")["bl"] is None and catalog.colour("12345") is None
    assert len(opener.calls) == 1
    again = FakeOpener()
    assert Catalog.open(root, opener=again).colour("27")["bl"] == 34 and again.calls == []


def test_colour_without_key_or_cache_is_unknown(root):
    assert Catalog.open(root, opener=FakeOpener()).colour("4") is None


def test_colour_lookup_blocked_degrades(root):
    with_key(root)
    catalog = Catalog.open(root, opener=FakeOpener(status=429))
    assert catalog.colour("4") is None and catalog.blocked


def test_csv_colours_match_by_name_before_number(root):
    """LDraw 57 is Trans_Orange, Rebrickable 57 is Trans-Neon Orange: the name decides; grey and gray are one."""
    cache = root / "tools" / "cache" / "rebrickable"
    cache.mkdir(parents=True)
    tables = {"colors": "id,name,rgb,is_trans\n57,Trans-Neon Orange,FF800D,True\n182,Trans-Orange,F08F1C,True\n"
                        "71,Light Bluish Gray,A0A5A9,False\n85,Dark Purple,3F3691,False\n",
              "elements": "element_id,part_num,color_id,design_id\n111,3065,182,3065\n222,3065,57,3065\n"
                          "333,3023,71,3023\n",
              "parts": "part_num,name,part_cat_id,part_material\n3065,Brick 1 x 2 without Bottom Tube,11,Plastic\n"}
    for name, text in tables.items():
        (cache / f"{name}.csv.gz").write_bytes(gzip.compress(text.encode()))
    catalog = Catalog.open(root)
    catalog.ldraw_names = {"57": "Trans_Orange", "71": "Light_Bluish_Grey", "85": "Medium_Lilac"}
    got = catalog.resolve("3065.dat", "57")
    assert got["element_ids"] == ["111"] and got["colour_name"] == "Trans-Orange"
    assert catalog.csv_colour("85") == "85"                       # no name match: the same number
    got = catalog.resolve("3023b.dat", "71")                      # LDraw variant letter, plain number in the CSV
    assert got["rebrickable"] == "3023" and got["element_ids"] == ["333"] and got["available"] is True
    assert not (cache / "results.json").exists()                  # CSV answers are not pinned in the cache


def test_check_prints_problems_and_a_summary_by_default():
    ok = {"available": True, "verified": True, "element_ids": ["1"]}
    rows = [("3001.dat", "4", ok), ("3002.dat", "5", {**ok, "available": False, "element_ids": []}),
            ("3003.dat", "6", {**ok, "available": None, "verified": False, "element_ids": []})]
    short = catalog.report(rows)
    assert len(short) == 3 and short[0].startswith("NOT PRODUCED") and "3001" not in "".join(short)
    assert short[-1] == "3 part/colour combinations: 1 ok, 1 not produced, 1 unknown (--all lists every one)"
    assert len(catalog.report(rows, everything=True)) == 4


class CsvOpener:
    """Serves the CSV dumps; each call returns new content, so a fresh download is visible."""

    def __init__(self):
        self.calls = []

    def __call__(self, url: str, headers: dict) -> tuple:
        self.calls.append(url)
        name = url.rsplit("/", 1)[1].removesuffix(".csv.gz")
        data = (FIXTURES / "rebrickable_csv" / f"{name}.csv").read_bytes()
        return 200, gzip.compress(data + f"# download {len(self.calls)}\n".encode())


@pytest.fixture
def no_wait(monkeypatch):
    """Polite spacing without the real waiting."""
    monkeypatch.setattr(catalog, "Polite", functools.partial(catalog.Polite, sleep=lambda seconds: None))


def test_download_always_fetches_fresh(root, no_wait):
    opener = CsvOpener()
    Catalog.open(root, opener=opener).download_csv()
    assert len(opener.calls) == 3
    Catalog.open(root, opener=opener).download_csv()          # an explicit download never answers from the cache
    assert len(opener.calls) == 6
    elements = gzip.decompress((root / "tools" / "cache" / "rebrickable" / "elements.csv.gz").read_bytes())
    assert elements.endswith(b"# download 5\n")


def test_download_command_says_what_it_fetched(root, monkeypatch, capsys, no_wait):
    opener = CsvOpener()
    monkeypatch.setattr(catalog.project, "root_of", lambda p: p)
    real_open = Catalog.open
    monkeypatch.setattr(Catalog, "open", classmethod(lambda cls, r, offline=False: real_open(r, opener=opener)))
    catalog.main([str(root), "download"])
    assert "Downloaded Rebrickable's parts catalog" in capsys.readouterr().out and len(opener.calls) == 3


def test_old_catalog_still_works_and_suggests_a_refresh(root, capsys):
    with_csv(root)
    assert Catalog.open(root, offline=True).resolve("3001", "4")["available"] is not None
    assert "days old" not in capsys.readouterr().err
    old = time.time() - (catalog.STALE_DAYS + 10) * 86400
    for path in (root / "tools" / "cache" / "rebrickable").glob("*.csv.gz"):
        os.utime(path, (old, old))
    assert Catalog.open(root, offline=True).resolve("3001", "4")["available"] is not None
    err = capsys.readouterr().err
    assert f"{catalog.STALE_DAYS + 10} days old" in err and "catalog.py ROOT download" in err
