"""Box print extras: flap colour, separately named job files, the dimensioned net (--dimensioned) and the A4
office-printer fallback (--a4)."""
import itertools
import json

import numpy as np
import pytest
from PIL import Image
from pypdf import PdfReader

import a4
import box_dimensioned
import box_net
from test_box_net import DPI, LANDSCAPE, MM_TO_PT, make_project, project_of, solid_sides

STYLES = ("end_flaps", "push_tab", "lid_base")


def set_project(path, **changes) -> dict:
    data = json.loads((path / "project.json").read_text())
    for key, value in changes.items():
        if isinstance(value, dict):
            data[key] = {**data.get(key, {}), **value}
        else:
            data[key] = value
    (path / "project.json").write_text(json.dumps(data))
    return data


# flap colour

def test_flap_fill_defaults_to_band_else_edge():
    assert box_net.flap_fill({"box": LANDSCAPE, "theme": {"band": "#2e8b57"}}) == "#2e8b57"
    assert box_net.flap_fill({"box": LANDSCAPE, "theme": {"band": None}}) is None
    assert box_net.flap_fill({"box": LANDSCAPE}) is None
    assert box_net.flap_fill({"box": {**LANDSCAPE, "flap_colour": "edge"}, "theme": {"band": "#2e8b57"}}) is None
    assert box_net.flap_fill({"box": {**LANDSCAPE, "flap_colour": "#ff0000"}, "theme": {"band": "#2e8b57"}}) == "#ff0000"


def test_flap_fill_rejects_bad_values():
    with pytest.raises(SystemExit, match="flap_colour"):
        box_net.flap_fill({"box": {**LANDSCAPE, "flap_colour": "olive-ish"}})
    with pytest.raises(SystemExit, match="theme.band"):
        box_net.flap_fill({"box": {**LANDSCAPE, "flap_colour": "band"}})
    with pytest.raises(SystemExit, match="flap_colour"):
        box_net.flap_fill({"box": {**LANDSCAPE, "flap_colour": 123}})
    with pytest.raises(SystemExit, match="theme.band"):
        box_net.flap_fill({"box": {**LANDSCAPE, "flap_colour": "edge"}, "theme": {"band": "greenish"}})


def test_main_checks_the_colours_for_every_style(tmp_path):
    make_project(tmp_path, {**LANDSCAPE, "style": "lid_base"})
    set_project(tmp_path, theme={"band": "greenish"})
    with pytest.raises(SystemExit, match="theme.band"):
        box_net.main([str(tmp_path)])


def test_dominant_colour_is_not_a_muddy_average():
    strip = np.zeros((10, 100, 3), np.uint8)
    strip[:, :70] = (200, 30, 30)
    strip[:, 70:] = (30, 160, 40)
    assert box_net.dominant(strip) == (200, 30, 30)


def tuck_pixel(img: Image.Image, lay: dict) -> tuple:
    x, y, w, _ = lay["panels"][lay["ends"][0]]["rect"]
    return img.getpixel((round((x + w / 2) * DPI / 25.4), round((y - box_net.TUCK / 2) * DPI / 25.4)))


def test_artwork_paints_flaps_in_the_chosen_colour():
    lay = box_net.layout(LANDSCAPE)
    img = box_net.artwork(lay, solid_sides(LANDSCAPE), DPI, None, "#123456")
    assert tuck_pixel(img, lay) == (0x12, 0x34, 0x56)
    img = box_net.artwork(lay, solid_sides(LANDSCAPE), DPI)
    lid = solid_sides(LANDSCAPE)[lay["ends"][0]].getpixel((0, 0))
    assert tuck_pixel(img, lay) == lid


def test_main_uses_band_for_flaps(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    set_project(tmp_path, theme={"band": "#0a64c8"})
    box_net.main([str(tmp_path)])
    lay = box_net.layout(LANDSCAPE)
    page = PdfReader(tmp_path / "print" / "box.pdf").pages[0].images[0].image.convert("RGB")
    assert np.abs(np.subtract(tuck_pixel(page, lay), (0x0a, 0x64, 0xc8))).max() < 6


# job files

def test_job_names():
    assert box_net.job_names({}) == ("A_box_CARD_350g_2pcs.pdf", "B_template_PAPER_80g_1pc.pdf")
    assert box_net.job_names({"print": {"board_g": 300, "box_copies": 1}}, "-parts-SRA3") == (
        "A_box-parts-SRA3_CARD_300g_1pc.pdf", "B_template-parts-SRA3_PAPER_80g_1pc.pdf")
    with pytest.raises(SystemExit, match="board_g"):
        box_net.job_names({"print": {"board_g": "heavy"}})


def test_main_writes_named_job_files(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    box_net.main([str(tmp_path), "--sheet", "SRA3"])
    out = tmp_path / "print"
    whole = PdfReader(out / "box.pdf")
    art, lines = PdfReader(out / "A_box_CARD_350g_2pcs.pdf"), PdfReader(out / "B_template_PAPER_80g_1pc.pdf")
    assert len(art.pages) == len(lines.pages) == 1
    for job, source in ((art, whole.pages[0]), (lines, whole.pages[1])):
        assert job.pages[0].trimbox == source.trimbox and job.pages[0].bleedbox == source.bleedbox
    assert len(PdfReader(out / "A_box-parts-SRA3_CARD_350g_2pcs.pdf").pages) == 2
    assert len(PdfReader(out / "B_template-parts-SRA3_PAPER_80g_1pc.pdf").pages) == 2
    set_project(tmp_path, print={"board_g": 300, "box_copies": 1})
    box_net.main([str(tmp_path)])
    assert sorted(p.name for p in out.glob("A_box_*")) == ["A_box_CARD_300g_1pc.pdf"]      # the old job is gone


def test_split_job_files_do_not_outlive_their_sheet(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    box_net.main([str(tmp_path), "--sheet", "SRA3"])
    out = tmp_path / "print"
    assert len(list(out.glob("*parts*"))) == 3
    box_net.main([str(tmp_path)])
    assert not list(out.glob("*parts*"))
    assert sorted(p.name for p in out.glob("*.pdf")) == ["A_box_CARD_350g_2pcs.pdf", "B_template_PAPER_80g_1pc.pdf",
                                                         "box.pdf"]


def test_template_is_lines_on_faded_art(tmp_path):
    """The plain-paper template is light (cheap to print, the lines easy to trace); the card job keeps the full art."""
    make_project(tmp_path, LANDSCAPE)
    for side, img in solid_sides(LANDSCAPE).items():
        img.save(tmp_path / "art" / f"{side}.png")
    box_net.main([str(tmp_path)])
    out = tmp_path / "print"
    lay = box_net.layout(LANDSCAPE)
    x, y, w, h = lay["panels"]["front"]["rect"]
    art = PdfReader(out / "A_box_CARD_350g_2pcs.pdf").pages[0].images[0].image
    assert art.size == (round(438 * DPI / 25.4), round(330 * DPI / 25.4))          # the card job: full print art
    template = PdfReader(out / "B_template_PAPER_80g_1pc.pdf")
    assert len(template.pages) == 1
    img = template.pages[0].images[0].image.convert("RGB")
    assert max(img.size) <= 2000                                                     # small faded copy
    sx, sy = img.width / lay["page"][0], img.height / lay["page"][1]
    pixel = img.getpixel((round((x + w / 2) * sx), round((y + h / 2) * sy)))
    full = solid_sides(LANDSCAPE)["front"].getpixel((0, 0))
    assert min(pixel) > 180 and pixel != (255, 255, 255)                             # faded, not blank
    assert np.argmin(pixel) == np.argmin(full)                                       # still the front's colour


# dimensioned

def test_crease_positions_landscape():
    piece = box_net.nets(project_of(LANDSCAPE), None)[0]
    xs, ys = box_dimensioned.crease_positions(piece)
    assert np.diff(xs) == pytest.approx([14, 150, 50, 150, 50 - box_net.SLIM])
    assert np.diff(ys) == pytest.approx([18, 50, 170, 50, 18])


@pytest.mark.parametrize("style", STYLES)
def test_dimensioned_pngs_for_every_style(tmp_path, style):
    make_project(tmp_path, {**LANDSCAPE, "style": style})
    if style == "push_tab":
        set_project(tmp_path, print={"perforation": True})
    box_net.main([str(tmp_path), "--dimensioned"])
    out = tmp_path / "print" / "dimensioned"
    names = sorted(p.name for p in out.glob("*.png"))
    if style == "lid_base":
        assert names == ["base_detail_flap.png", "base_net.png", "lid_detail_flap.png", "lid_net.png"]
    else:
        assert names == sorted(f"net_{k}.png" for k in ("net", "detail_lid", "detail_tuck", "detail_dust", "detail_glue"))
    net = Image.open(out / names[-1])
    assert 1500 < net.width < 4000 and net.width > net.height
    pix = np.asarray(net.convert("RGB")).reshape(-1, 3)
    assert ((pix[:, 0] > 150) & (pix[:, 1] < 40) & (pix[:, 2] < 40)).sum() > 500       # red dimension ink


def test_detail_labels_every_corner_of_the_tuck_flap(monkeypatch):
    piece = box_net.nets(project_of(LANDSCAPE), None)[0]
    tuck = next(f for f in piece["folds"] if f["kind"] == "tuck")
    labels = []
    original = box_dimensioned.plt.Axes.text

    def spy(self, x, y, s, *args, **kwargs):
        labels.append(s)
        return original(self, x, y, s, *args, **kwargs)

    monkeypatch.setattr(box_dimensioned.plt.Axes, "text", spy)
    monkeypatch.setattr(box_dimensioned.plt.Figure, "savefig", lambda *a, **k: None)
    box_dimensioned.detail(piece, tuck, None)
    assert {"0.5", "1.5", "3.5", "9.5"} <= set(labels)          # along the crease: LID, TAB, then the chamfer
    assert {"1", "12", "18"} <= set(labels)                     # out from the crease, up to TUCK


# A4

def test_tiles_cover_with_overlap():
    for length in (100, 277, 300, 473.5, 900):
        firsts = a4.starts(0, length, 277)
        assert firsts[0] <= 0 and firsts[-1] + 277 >= length - 1e-9
        if len(firsts) > 1:
            assert all(b - a <= 277 - a4.OVERLAP + 1e-9 for a, b in zip(firsts, firsts[1:]))
    assert len(a4.starts(0, 473.5, 277)) == 2


def test_tiling_prefers_fewer_sheets():
    landscape, cols, rows = a4.tiling((0, 0, 180, 240))     # a tall net fits one portrait sheet only
    assert not landscape and len(cols) == len(rows) == 1


def test_every_seam_has_at_least_two_shared_crosses():
    """Swept over box sizes and styles: every pair of neighbouring tiles shares 2 or more alignment crosses, each at
    least 5 mm inside both tiles (a cross is 8 mm wide)."""
    seams = 0
    for style in STYLES:
        for w_, h_, d_ in itertools.product(range(60, 260, 20), (60, 100, 150, 200), (30, 50, 80)):
            try:
                pieces = box_net.nets({"box": {"w": w_, "h": h_, "d": d_, "style": style}}, None)
            except SystemExit:
                continue
            for piece in pieces:
                landscape, cols, rows = a4.tiling(piece["trim"])
                _, _, w, h = a4.window(landscape)
                marks = a4.crosses(cols, rows, w, h)
                tiles = [(c, r) for r in rows for c in cols]
                pairs = [((a, r), (b, r)) for a, b in zip(cols, cols[1:]) for r in rows]
                pairs += [((c, a), (c, b)) for a, b in zip(rows, rows[1:]) for c in cols]
                for one, two in pairs:
                    seams += 1
                    shared = [m for m in marks if all(t[0] + 5 <= m[0] <= t[0] + w - 5 and t[1] + 5 <= m[1] <= t[1] + h - 5
                                                      for t in (one, two))]
                    assert len(shared) >= 2, (style, w_, h_, d_, piece["name"], one, two)
                assert all(any(t[0] <= x <= t[0] + w and t[1] <= y <= t[1] + h for t in tiles) for x, y in marks)
    assert seams > 500


def test_a4_tile_is_true_to_scale(tmp_path):
    """On the PDF, a cut corner sits at its true mm position on the tile and the check line is 100 mm long."""
    pdfplumber = pytest.importorskip("pdfplumber")
    piece = box_net.nets(project_of(LANDSCAPE), None)[0]
    pdf_path, _, _ = a4.template_tiles(piece, tmp_path, "test")
    landscape, cols, rows = a4.tiling(piece["trim"])
    wx, wy, w, h = a4.window(landscape)
    pt = 72 / 25.4
    corner = next(p for p in piece["cut"] if cols[0] + 5 < p[0] < cols[0] + w - 5 and rows[0] + 5 < p[1] < rows[0] + h - 5)
    want = (corner[0] - cols[0] + wx, corner[1] - rows[0] + wy)
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        points = [(x / pt, y / pt) for shape in page.curves + page.lines for x, y in shape["pts"]]
        assert min(np.hypot(x - want[0], y - want[1]) for x, y in points) < 0.05
        lengths = [abs(line["x1"] - line["x0"]) / pt for line in page.lines if abs(line["top"] - line["bottom"]) < 0.01]
        assert any(abs(v - a4.CHECK) < 0.05 for v in lengths)


def test_template_tiles_pdf(tmp_path):
    piece = box_net.nets(project_of(LANDSCAPE), None)[0]
    pdf, png, n = a4.template_tiles(piece, tmp_path, "test")
    reader = PdfReader(pdf)
    assert len(reader.pages) == n > 1
    size = sorted((float(reader.pages[0].mediabox.width) / MM_TO_PT, float(reader.pages[0].mediabox.height) / MM_TO_PT))
    assert size == pytest.approx([210, 297], abs=0.5)
    assert png.is_file()
    text = reader.pages[0].extract_text()
    assert "100 mm" in text and f"sheet 1 of {n}" in text


def test_pack_puts_small_panels_together_and_names_the_too_big():
    sheets, too_big = a4.pack({"a": (100, 80), "b": (100, 80), "c": (60, 180), "huge": (300, 300)}, (277, 190))
    assert too_big == ["huge"]
    assert len(sheets) == 1 and sorted(p[0] for p in sheets[0]) == ["a", "b", "c"]
    for name, x, y, turned in sheets[0]:
        w, h = {"a": (100, 80), "b": (100, 80), "c": (60, 180)}[name]
        w, h = (h, w) if turned else (w, h)
        assert x + w <= 277 and y + h <= 190


def test_main_a4_writes_template_and_panels(tmp_path, capsys):
    make_project(tmp_path, LANDSCAPE)
    box_net.main([str(tmp_path), "--a4"])
    out = tmp_path / "print" / "a4"
    assert sorted(p.name for p in out.iterdir()) == ["box_panels_A4.pdf", "net_template_A4_1to1.pdf",
                                                     "net_template_A4_tiles.png"]
    panels = PdfReader(out / "box_panels_A4.pdf")
    assert all(sorted((float(p.mediabox.width) / MM_TO_PT, float(p.mediabox.height) / MM_TO_PT))
               == pytest.approx([210, 297], abs=0.5) for p in panels.pages)
    assert "too big" not in capsys.readouterr().out          # 170 x 150 sides fit A4


def test_booklet_scale_fits_a4():
    s = a4.booklet_scale(216, 161, 3)
    _, _, w, h = a4.window(True)
    assert 0.5 < s < 1 and s * (2 * 216 + 6) + a4.SPACE <= w and s * (161 + 6) + a4.SPACE <= h
    assert a4.booklet_scale(100, 70, 3) == 1
