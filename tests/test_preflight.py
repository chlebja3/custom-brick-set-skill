import json
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

import boxkit
import box_net
import instructions
import preflight
from fit_check import booklet_size
from legoset.images import open_own

BOX = {"w": 170, "h": 150, "d": 50}
DPI = 310
MM = 72 / 25.4


def pdf_of(path: Path, sizes: list, colour=(200, 220, 240), dpi: int = DPI, magenta: int = 0, trim: bool = False) -> None:
    """Plain picture pages; with trim, TrimBox/BleedBox set inside the page as box_net writes them."""
    writer = PdfWriter()
    for n, (w, h) in enumerate(sizes):
        img = Image.new("RGB", (round(w / 25.4 * dpi), round(h / 25.4 * dpi)), colour)
        if magenta:
            img.paste((255, 0, 255), (0, 0, magenta, magenta))
        part = path.with_name(f"part{n}.pdf")
        img.save(part, resolution=dpi)
        writer.append(str(part))
        part.unlink()
    if trim:
        for page in writer.pages:
            w, h = float(page.mediabox.width), float(page.mediabox.height)
            page.trimbox = RectangleObject([12 * MM, 12 * MM, w - 12 * MM, h - 12 * MM])
            page.bleedbox = RectangleObject([9 * MM, 9 * MM, w - 9 * MM, h - 9 * MM])
    writer.write(path)


@pytest.fixture
def proj(tmp_path: Path) -> Path:
    (tmp_path / "print").mkdir()
    (tmp_path / "project.json").write_text(json.dumps({"box": BOX, "pieces": 80}))
    return tmp_path


def build(proj: Path, pages: int = 4, **kw) -> None:
    page = box_net.layout(BOX)["page"]
    w, h = booklet_size(BOX["w"], BOX["h"])
    sheet = instructions.pick_sheet(w, h)
    b = instructions.BLEED
    pdf_of(proj / "print" / "box.pdf", [page] * 2, trim=True, **kw)
    pdf_of(proj / "print" / "instructions.pdf", [(w + 2 * b, h + 2 * b)] * pages)
    pdf_of(proj / "print" / "instructions_imposed.pdf", [sheet[1:]] * (pages // 2))


def test_clean_files_pass(proj):
    build(proj)
    assert preflight.check(proj) == []
    assert preflight.main([str(proj)]) == 0


def test_placeholder_detected(proj):
    build(proj, magenta=40)
    problems = preflight.check(proj)
    assert [p for p in problems if "magenta" in p] == [
        "box.pdf, pages 1–2: bright magenta placeholder colour is still showing. Replace the placeholder (usually a "
        "missing logo or picture) with the real artwork and rebuild."]
    assert preflight.main([str(proj)]) == 1


def test_wrong_page_size_detected(proj):
    build(proj)
    pdf_of(proj / "print" / "box.pdf", [(100, 100)] * 2, trim=True)
    assert any("box.pdf, pages 1–2: page size" in p for p in preflight.check(proj))


def test_low_dpi_detected(proj):
    build(proj, dpi=150)
    problems = preflight.check(proj)
    assert any("box.pdf" in p and "150 dpi" in p for p in problems)


def test_page_count_not_multiple_of_4(proj):
    build(proj, pages=6)
    assert any("multiple of 4" in p for p in preflight.check(proj))


def test_missing_pdf_says_which_tool_builds_it(proj):
    problems = preflight.check(proj)
    assert any("box.pdf is not built yet" in p and "box_net.py" in p for p in problems)
    assert any("instructions_imposed.pdf is not built yet" in p for p in problems)


def test_parts_files_only_checked_for_images(proj):
    build(proj)
    pdf_of(proj / "print" / "box_SRA3_parts.pdf", [(50, 60)], magenta=40, trim=True)
    problems = preflight.check(proj)
    assert len(problems) == 1 and "box_SRA3_parts.pdf" in problems[0]


def test_vector_lines_do_not_count_as_magenta(proj):
    build(proj)
    box_net.write_pdf(proj / "print" / "box_X_parts.pdf", box_net.nets({"box": BOX}, None),
                      [Image.new("RGB", (800, 600), "white")])
    assert not [p for p in preflight.check(proj) if "magenta" in p]


def test_preflight_flags_missing_trimbox(proj):
    build(proj)
    pdf_of(proj / "print" / "box.pdf", [box_net.layout(BOX)["page"]] * 2)      # TrimBox falls back to MediaBox
    problems = preflight.check(proj)
    assert any("box.pdf, pages 1–2" in p and "crop marks" in p for p in problems)
    pdf_of(proj / "print" / "box_SRA3_parts.pdf", [(50, 60)])
    assert any("box_SRA3_parts.pdf, page 1" in p and "crop marks" in p for p in preflight.check(proj))


def test_pieces_reminder_printed(proj, capsys):
    build(proj)
    preflight.main([str(proj)])
    assert "80 pieces" in capsys.readouterr().out


@pytest.mark.parametrize("value, expected", [(None, "ask the print shop"), (False, "cannot perforate"), (True, None)])
def test_preflight_perforation(proj, value, expected):
    build(proj)
    (proj / "project.json").write_text(json.dumps({"box": {**BOX, "style": "push_tab"}, "pieces": 80,
                                                   "print": {"perforation": value}}))
    problems = preflight.check(proj)
    if expected:
        found = [p for p in problems if expected in p]
        assert found and all(p.startswith("box.pdf: The push-tab box needs perforation") for p in found)
    else:
        assert problems == []


def test_end_flaps_ignores_perforation(proj):
    build(proj)
    assert preflight.check(proj) == []


def test_preflight_lid_base_pages(proj):
    build(proj)
    data = {"box": {**BOX, "style": "lid_base"}, "pieces": 80, "print_dpi": 300}
    (proj / "project.json").write_text(json.dumps(data))
    (proj / "art").mkdir()
    for side in ("front", "back", "left", "right", "top", "bottom"):
        boxkit.canvas(data, side, "#c8dcf0").save(proj / "art" / f"{side}.png")
    box_net.main([str(proj)])
    assert preflight.check(proj) == []
    lid, base = box_net.nets(data, None)
    reader = PdfReader(proj / "print" / "box.pdf")
    assert len(reader.pages) == 4
    writer = PdfWriter()
    for n in (0, 2, 3):                 # the base's art page is gone
        writer.add_page(reader.pages[n])
    writer.write(proj / "print" / "box.pdf")
    problems = preflight.check(proj)
    assert any("box.pdf" in p and "4 pages" in p for p in problems)


def test_report_lists_the_checks_that_passed(proj):
    build(proj)
    problems, passed = preflight.report(proj)
    assert problems == [] and passed == [t for k, t in preflight.CHECKS.items() if k not in ("perforation", "buildable")]
    build(proj, magenta=40)
    problems, passed = preflight.report(proj)
    assert problems and preflight.CHECKS["magenta"] not in passed and preflight.CHECKS["sharp"] in passed
    assert problems == preflight.check(proj)


def test_report_passes_nothing_when_a_file_is_missing(proj):
    build(proj)
    (proj / "print" / "instructions.pdf").unlink()
    (proj / "project.json").write_text(json.dumps({"box": {**BOX, "style": "push_tab"}, "print": {"perforation": True}}))
    problems, passed = preflight.report(proj)
    assert len(problems) == 1 and passed == [preflight.CHECKS["perforation"]]


def test_main_publishes_passed_checks(proj):
    build(proj)
    preflight.main([str(proj)])
    shown = json.loads((proj / "studio" / "manifest.json").read_text())["tabs"]["print"]["preflight"]
    assert shown["ok"] and shown["problems"] == [] and shown["passed"] == preflight.report(proj)[1]


def test_one_problem_line_per_file_and_cause(proj):
    w, h = booklet_size(BOX["w"], BOX["h"])
    b = instructions.BLEED
    build(proj, pages=32)
    pdf_of(proj / "print" / "instructions.pdf", [(w + 2 * b, h + 2 * b)] * 32, dpi=150)
    problems = preflight.check(proj)
    assert problems == [p for p in problems if p.startswith("instructions.pdf, pages 1–32: a picture is only 150 dpi")]
    assert len(problems) == 1 and problems == preflight.report(proj)[0]


def test_pages_text_and_grouping():
    assert preflight.pages_text([3]) == "page 3"
    assert preflight.pages_text([1, 2, 3]) == "pages 1–3"
    assert preflight.pages_text([5, 1, 3, 6, 7]) == "pages 1, 3, 5–7"
    assert preflight.grouped(["whole file", ("a.pdf", 2, "x"), ("b.pdf", 1, "x"), ("a.pdf", 1, "x"), ("a.pdf", 4, "y")]) == [
        "whole file", "a.pdf, pages 1–2: x", "b.pdf, page 1: x", "a.pdf, page 4: y"]


def test_image_limit_lets_a_600_dpi_box_page_through():
    """A 600 dpi box net of 514 x 416 mm is one picture of about 12100 x 9800 pixels (over 470 MB as pypdf decodes it,
    4 bytes a pixel): far over pypdf's default limits, so the limit comes from the picture's own size."""
    w, h = round(514 / 25.4 * 600), round(416 / 25.4 * 600)
    limit = preflight.image_limit(w, h)
    assert limit >= w * h * 4 + h and limit < w * h * 4 * 1.5         # room for it, and not much more
    assert preflight.image_limit(100, 100) == preflight.Configuration.image_maximum_buffer_size


def test_picture_sizes_are_read_without_decoding(proj):
    build(proj)
    reader = PdfReader(proj / "print" / "box.pdf")
    page = box_net.layout(BOX)["page"]
    (w, h, components, bits), = preflight.picture_sizes(reader.pages[0])
    assert (w, h) == (round(page[0] / 25.4 * DPI), round(page[1] / 25.4 * DPI)) and (components, bits) == (3, 8)


def test_own_big_pictures_open_without_the_decompression_bomb_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)
    Image.new("RGB", (100, 100)).save(tmp_path / "page.png")           # 10000 pixels: over twice the limit
    with pytest.raises(Image.DecompressionBombError):
        Image.open(tmp_path / "page.png")
    assert open_own(tmp_path / "page.png").size == (100, 100) and Image.MAX_IMAGE_PIXELS == 1000
