"""part_size.py / legoset.sizes on real library parts (needs LDRAW_DIR)."""
import json
import os

import pytest

LDRAW_DIR = os.environ.get("LDRAW_DIR")
if not LDRAW_DIR:
    pytest.skip("LDRAW_DIR is not set; part sizes need an LDraw library", allow_module_level=True)

import part_size  # noqa: E402
from legoset.ldraw import Library  # noqa: E402
from legoset.sizes import size  # noqa: E402


@pytest.fixture(scope="module")
def ldraw() -> Library:
    return Library([LDRAW_DIR])


@pytest.mark.parametrize("part, studs, height, below, above", [
    ("3001", [4, 2], 24, 24, 0),          # brick: studs on top do not count
    ("3020", [4, 2], 8, 8, 0),            # plate
    ("3068b", [2, 2], 8, 8, 0),           # tile
    ("3062b", [1, 1], 24, 24, 0),         # round brick, its hollow stud on top
    ("92438", [16, 8], 8, 8, 0),          # big plate built from stud groups
    ("3941", [2, 2], 24, 24, 0),          # round 2 x 2 drawn a little wider is still 2 x 2 studs
    ("6141", [1, 1], 8, 8, 0),            # round plate: the tube underneath belongs to the body
    ("4079", [2, 2], 48, 8, 40),          # seat: the backrest rises above the origin
    ("85984", [2, 1], 15.6, 0, 15.6),     # a slope drawn with its origin at the bottom
])
def test_sizes_of_known_parts(ldraw, part, studs, height, below, above):
    got = size(ldraw, part)
    assert (got["studs"], got["height"], got["below"], got["above"]) == (studs, height, below, above)


def test_studs_on_top_and_footprint_middle(ldraw):
    assert size(ldraw, "3001.dat")["studs_on_top"] and not size(ldraw, "3068b")["studs_on_top"]
    assert size(ldraw, "3001")["centre"] == [0, 0]
    assert size(ldraw, "3039")["centre"] == [0, -10]       # a 2 x 2 slope's origin is not its footprint's middle


def test_cli_json(tmp_path, capsys):
    root = tmp_path / "install"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"ldraw": LDRAW_DIR, "root": str(root)}))
    project = root / "projects" / "p"
    (project / "model").mkdir(parents=True)
    part_size.main([str(project), "3001", "3020", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert out["3001"]["studs"] == [4, 2] and out["3020"]["below"] == 8
    part_size.main([str(project), "3001"])
    assert "4 x 2 studs, 24 LDU tall" in capsys.readouterr().out
