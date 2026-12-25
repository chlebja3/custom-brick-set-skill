"""A small, memory-lean PDF writer for the print files (box_net.py): every page is a full-page RGB image (embedded
lossless, Flate with the PNG Up predictor, compressed a band of rows at a time straight into the file) with vector
lines and Helvetica text over it. One image can sit under several pages (the art page and the line page of a piece
share it). Coordinates are page millimetres, origin top-left, like the rest of the box tools.

A 600 dpi page of half a square metre is about 400 MB of pixels; nothing here makes a second full-size copy of it."""
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor

PT_PER_MM = 72 / 25.4
BAND_ROWS = 128         # image rows compressed at a time
LEVEL = 6               # zlib level
# Helvetica advance widths (1/1000 em) of the characters the labels use; others count as an average letter
HELVETICA = {" ": 278, "-": 333, ".": 278, ",": 278, ":": 278, "(": 333, ")": 333, "/": 278,
             **dict(zip("abcdefghijklmnopqrstuvwxyz", (556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833,
                                                       556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500))),
             **{c: 556 for c in "0123456789"}}
AVERAGE = 600


def text_width(text: str, size: float) -> float:
    """Width in points of `text` in Helvetica at `size` points."""
    return sum(HELVETICA.get(c, AVERAGE) for c in text) * size / 1000


def _num(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".") if v != int(v) else str(int(v))


def _rgb(colour: str) -> str:
    return " ".join(_num(c / 255) for c in ImageColor.getrgb(colour)[:3])


class Page:
    """The drawing of one page: an image under everything, then strokes and text, in page mm (origin top-left)."""

    def __init__(self, size_mm: tuple[float, float]):
        self.w, self.h = size_mm
        self.ops, self.image, self.font = [], None, False

    def _pt(self, x: float, y: float) -> str:
        return f"{_num(x * PT_PER_MM)} {_num((self.h - y) * PT_PER_MM)}"

    def draw_image(self, image_id: int) -> None:
        """The image (see PdfFile.image) stretched over the whole page."""
        self.image = image_id
        self.ops.append(f"q {_num(self.w * PT_PER_MM)} 0 0 {_num(self.h * PT_PER_MM)} 0 0 cm /Im0 Do Q")

    def stroke(self, points: list, colour: str, width_pt: float, dash: tuple = (), closed: bool = False) -> None:
        """A polyline (closed: a polygon) in `colour`, `width_pt` wide, dash lengths in points, butt ends."""
        path = " ".join(f"{self._pt(x, y)} {'m' if n == 0 else 'l'}" for n, (x, y) in enumerate(points))
        self.ops.append(f"q {_rgb(colour)} RG {_num(width_pt)} w 0 J 0 j [{' '.join(map(_num, dash))}] 0 d "
                        f"{path}{' h' if closed else ''} S Q")

    def text(self, xy: tuple[float, float], text: str, size_pt: float, rotation: int = 0, colour: str = "#000000") -> None:
        """`text` (ASCII) centred on xy, turned `rotation` degrees counter-clockwise (0 or 90)."""
        if not text.isascii() or rotation not in (0, 90):
            raise ValueError(f"text must be ASCII at 0 or 90 degrees, got {text!r} at {rotation}")
        self.font = True
        half, rise = text_width(text, size_pt) / 2, 0.35 * size_pt      # rise: half the height of a lowercase letter
        x, y = xy[0] * PT_PER_MM, (self.h - xy[1]) * PT_PER_MM
        matrix = f"1 0 0 1 {_num(x - half)} {_num(y - rise)}" if rotation == 0 else \
            f"0 1 -1 0 {_num(x + rise)} {_num(y - half)}"
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self.ops.append(f"q {_rgb(colour)} rg BT /F1 {_num(size_pt)} Tf {matrix} Tm ({escaped}) Tj ET Q")


class PdfFile:
    """Objects are written as they come; only their offsets stay in memory."""

    def __init__(self, path: Path):
        self.file = open(path, "wb")
        self.file.write(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n")
        self.offsets, self.pages, self.font = {}, [], None
        self.pages_id = self._reserve()

    def _reserve(self) -> int:
        self.offsets[len(self.offsets) + 1] = None
        return len(self.offsets)

    def _object(self, n: int, body: bytes) -> None:
        self.offsets[n] = self.file.tell()
        self.file.write(f"{n} 0 obj\n".encode() + body + b"\nendobj\n")

    def _stream(self, dictionary: str, chunks) -> int:
        """A Flate stream object from byte chunks, compressed as they come; returns its id."""
        n, length = self._reserve(), self._reserve()
        self.offsets[n] = self.file.tell()
        self.file.write(f"{n} 0 obj\n<< {dictionary} /Filter /FlateDecode /Length {length} 0 R >>\nstream\n".encode())
        packer, size = zlib.compressobj(LEVEL), 0
        for chunk in chunks:
            data = packer.compress(chunk)
            size += len(data)
            self.file.write(data)
        data = packer.flush()
        self.file.write(data + b"\nendstream\nendobj\n")
        self._object(length, str(size + len(data)).encode())
        return n

    def image(self, img: Image.Image) -> int:
        """Embed an RGB image losslessly, BAND_ROWS rows at a time; returns its id for Page.draw_image."""
        if img.mode != "RGB":
            raise ValueError(f"print images must be RGB, got {img.mode}")
        w, h = img.size

        def rows():
            above = np.zeros((1, w, 3), np.uint8)
            for top in range(0, h, BAND_ROWS):
                band = np.asarray(img.crop((0, top, w, min(h, top + BAND_ROWS))))
                up = band - np.concatenate([above, band[:-1]])     # PNG "Up": each byte minus the one above it
                above = band[-1:]
                yield np.hstack([np.full((len(up), 1), 2, np.uint8), up.reshape(len(up), -1)]).tobytes()

        return self._stream(f"/Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace /DeviceRGB "
                            f"/BitsPerComponent 8 /DecodeParms << /Predictor 15 /Colors 3 /BitsPerComponent 8 "
                            f"/Columns {w} >>", rows())

    def add_page(self, page: Page, boxes: dict[str, tuple] = None) -> None:
        """Write a page; `boxes` {"TrimBox": (x0, y0, x1, y1) in page mm, origin top-left, ...}."""
        content = self._stream("", ["\n".join(page.ops).encode()])
        resources = []
        if page.image is not None:
            resources.append(f"/XObject << /Im0 {page.image} 0 R >>")
        if page.font:
            if self.font is None:
                self.font = self._reserve()
                self._object(self.font, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                                        b"/Encoding /WinAnsiEncoding >>")
            resources.append(f"/Font << /F1 {self.font} 0 R >>")
        extra = ""
        for name, (x0, y0, x1, y1) in (boxes or {}).items():
            pts = (x0, page.h - y1, x1, page.h - y0)
            extra += f" /{name} [{' '.join(_num(v * PT_PER_MM) for v in pts)}]"
        n = self._reserve()
        self._object(n, (f"<< /Type /Page /Parent {self.pages_id} 0 R /MediaBox [0 0 {_num(page.w * PT_PER_MM)} "
                         f"{_num(page.h * PT_PER_MM)}]{extra} /Resources << {' '.join(resources)} >> "
                         f"/Contents {content} 0 R >>").encode())
        self.pages.append(n)

    def close(self) -> None:
        kids = " ".join(f"{n} 0 R" for n in self.pages)
        self._object(self.pages_id, f"<< /Type /Pages /Kids [{kids}] /Count {len(self.pages)} >>".encode())
        root = self._reserve()
        self._object(root, f"<< /Type /Catalog /Pages {self.pages_id} 0 R >>".encode())
        xref = self.file.tell()
        lines = [f"xref\n0 {len(self.offsets) + 1}\n", "0000000000 65535 f \n"]
        lines += [f"{self.offsets[n]:010d} 00000 n \n" for n in range(1, len(self.offsets) + 1)]
        self.file.write("".join(lines).encode())
        self.file.write(f"trailer\n<< /Size {len(self.offsets) + 1} /Root {root} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
        self.file.close()
