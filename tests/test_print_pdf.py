"""The memory-lean PDF writer of the print files: lossless image, shared between pages, vector lines, page boxes."""
import numpy as np
import pytest
from PIL import Image
from pypdf import PdfReader

import print_pdf

MM_TO_PT = 72 / 25.4


def test_image_is_lossless_and_shared(tmp_path):
    rng = np.random.default_rng(1)
    pixels = rng.integers(0, 256, (print_pdf.BAND_ROWS * 2 + 7, 53, 3), np.uint8)      # several bands, a short last one
    path = tmp_path / "x.pdf"
    pdf = print_pdf.PdfFile(path)
    image = pdf.image(Image.fromarray(pixels))
    for lines in (False, True):
        page = print_pdf.Page((100, 60))
        page.draw_image(image)
        if lines:
            page.stroke([(10, 10), (90, 10), (90, 50)], "#ff00c8", 1.2, (6, 3.6), closed=True)
            page.text((50, 55), "cut (solid)", 6)
            page.text((5, 30), "glue", 8, 90)
        pdf.add_page(page, {"TrimBox": (10, 10, 90, 50), "BleedBox": (7, 7, 93, 53)})
    pdf.close()
    reader = PdfReader(path)
    assert len(reader.pages) == 2
    for page in reader.pages:
        assert np.array_equal(np.asarray(page.images[0].image.convert("RGB")), pixels)
        assert [float(v) / MM_TO_PT for v in page.mediabox] == pytest.approx([0, 0, 100, 60], abs=1e-3)
        assert [float(v) / MM_TO_PT for v in page.trimbox] == pytest.approx([10, 10, 90, 50], abs=1e-3)   # origin bottom-left
        assert [float(v) / MM_TO_PT for v in page.bleedbox] == pytest.approx([7, 7, 93, 53], abs=1e-3)
    first, second = (page["/Resources"]["/XObject"]["/Im0"].indirect_reference for page in reader.pages)
    assert first == second                       # one image under both pages
    assert "glue" in reader.pages[1].extract_text() and "/F1" not in str(reader.pages[0]["/Resources"])


def test_text_must_be_ascii(tmp_path):
    page = print_pdf.Page((10, 10))
    with pytest.raises(ValueError):
        page.text((5, 5), "cut ─ solid", 6)
