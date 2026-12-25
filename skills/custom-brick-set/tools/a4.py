"""Office-printer fallback on A4 (box_net.py --a4 and instructions.py --a4), written to PROJECT/print/a4/.

Box:
- the cut-and-crease template of every piece at 1:1, tiled over A4 sheets that overlap by OVERLAP mm, with numbered
  alignment crosses in the overlaps and a 100 mm check line on every sheet (<piece>_template_A4_1to1.pdf, plus a small
  <piece>_template_A4_tiles.png showing which sheet holds which part of the net);
- the six box sides at 1:1 with bleed and crop marks, packed onto as few A4 sheets as they fit (box_panels_A4.pdf);
  a side larger than A4 is left out and named.
Booklet:
- the spreads two-up on landscape A4, scaled down to fit (booklet_A4_duplex.pdf, and booklet_A4_duplex_back_rotated.pdf
  with every back side turned 180 degrees for printers that flip the other way), and a two-page duplex flip test
  (booklet_A4_flip_test.pdf).

Office printers cannot print the outer few millimetres of a sheet, so everything stays MARGIN mm inside."""
import math
from pathlib import Path

import matplotlib
from matplotlib import pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter

from legoset.images import open_own

matplotlib.use("Agg")
A4 = (210, 297)
MARGIN = 10             # mm no office printer prints into
HEADER, FOOTER = 7, 13  # mm of the printable area kept for the sheet title and the 100 mm check line
OVERLAP = 15            # mm two neighbouring template tiles share
SEAM_MARKS = (0.25, 0.5, 0.75)  # where along a seam its alignment crosses sit (share of the tile)
CHECK = 100             # mm of the check line
DPI = 300
CROP_GAP, CROP_LEN = 1, 4       # crop marks start this far outside the bleed and are this long (mm)
SPACE = 2 * (CROP_GAP + CROP_LEN)
FONTS = Path(__file__).resolve().parent.parent / "fonts"
INK = (40, 40, 40)
CUT, CREASE = "#ff00c8", "#0090b0"


def fmt(v: float) -> str:
    return f"{round(v, 1):g}"


def px(v: float) -> int:
    return round(v * DPI / 25.4)


def font(size_mm: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / "LiberationSans-Regular.ttf"), px(size_mm))


def window(landscape: bool) -> tuple[float, float, float, float]:
    """(x, y, w, h) in mm of the drawing area of an A4 sheet, inside the margins, the header and the footer."""
    w, h = (A4[1], A4[0]) if landscape else A4
    return MARGIN, MARGIN + HEADER, w - 2 * MARGIN, h - 2 * MARGIN - HEADER - FOOTER


def starts(lo: float, length: float, span: float) -> list[float]:
    """Left (or top) edges of the tiles that cover [lo, lo + length] with windows `span` long that overlap by OVERLAP
    mm: as few as possible, spread evenly; a net shorter than one window is centred in it."""
    if length <= span:
        return [lo - (span - length) / 2]
    n = math.ceil((length - OVERLAP) / (span - OVERLAP))
    step = (length - span) / (n - 1)
    return [lo + k * step for k in range(n)]


def tiling(trim: tuple) -> tuple[bool, list, list]:
    """(landscape, column starts, row starts) for a template whose cut lies in trim, with a few mm of air around it:
    the orientation that needs fewer sheets (landscape on a tie)."""
    x0, y0, x1, y1 = trim[0] - 3, trim[1] - 3, trim[2] + 3, trim[3] + 3
    options = []
    for landscape in (True, False):
        _, _, w, h = window(landscape)
        cols, rows = starts(x0, x1 - x0, w), starts(y0, y1 - y0, h)
        options.append((len(cols) * len(rows), not landscape, landscape, cols, rows))
    _, _, landscape, cols, rows = min(options)
    return landscape, cols, rows


def crosses(cols: list, rows: list, w: float, h: float) -> list[tuple]:
    """Alignment crosses, per seam: in the middle of the strip two neighbouring tiles share, at SEAM_MARKS places
    along it (a quarter, half and three quarters of the tile), so every pair of neighbours shares all of them."""
    marks = []
    for a, b in zip(cols, cols[1:]):            # left and right neighbours share the strip from b to a + w
        marks += [((b + a + w) / 2, top + h * f) for top in rows for f in SEAM_MARKS]
    for a, b in zip(rows, rows[1:]):
        marks += [(left + w * f, (b + a + h) / 2) for left in cols for f in SEAM_MARKS]
    return list(dict.fromkeys((round(x, 3), round(y, 3)) for x, y in marks))


def check_line(fig: plt.Figure, sheet: tuple, y: float) -> None:
    """A CHECK mm line with cm ticks in figure coordinates of a sheet (w, h) in mm, at y mm from the top."""
    w, h = sheet
    ax = fig.add_axes((0, 0, 1, 1), facecolor="none")
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.axis("off")
    x = MARGIN + 2
    ax.plot((x, x + CHECK), (y, y), color="black", lw=0.8)
    for k in range(11):
        ax.plot((x + 10 * k, x + 10 * k), (y, y - (3 if k % 5 == 0 else 1.5)), color="black", lw=0.6)
    ax.text(x + CHECK + 3, y, "this line must measure exactly 100 mm (print at 100 %, no 'fit to page')", fontsize=7,
            va="center")


def template_tiles(piece: dict, out: Path, title: str) -> tuple[Path, Path, int]:
    """The piece's cut, creases and perforations at 1:1 over A4 tiles; returns (pdf, overview png, sheet count)."""
    landscape, cols, rows = tiling(piece["trim"])
    wx, wy, w, h = window(landscape)
    sheet = (A4[1], A4[0]) if landscape else A4
    marks = crosses(cols, rows, w, h)
    total = len(cols) * len(rows)
    pdf_path = out / f"{piece['name']}_template_A4_1to1.pdf"
    with PdfPages(pdf_path) as pdf:
        for r, top in enumerate(rows):
            for c, left in enumerate(cols):
                number = r * len(cols) + c + 1
                fig = plt.figure(figsize=(sheet[0] / 25.4, sheet[1] / 25.4))
                ax = fig.add_axes((wx / sheet[0], 1 - (wy + h) / sheet[1], w / sheet[0], h / sheet[1]))
                ax.set_xlim(left, left + w)
                ax.set_ylim(top + h, top)
                ax.axis("off")
                draw_template(ax, piece)
                ax.add_patch(plt.Rectangle((left, top), w, h, fill=False, ec="#999", lw=0.6))
                for other in cols:          # where the neighbouring tiles' windows end: lay their edge here
                    for x in (other, other + w):
                        if left + 0.5 < x < left + w - 0.5:
                            ax.plot((x, x), (top, top + h), color="#888", lw=0.5, ls=(0, (2, 2)))
                for other in rows:
                    for y in (other, other + h):
                        if top + 0.5 < y < top + h - 0.5:
                            ax.plot((left, left + w), (y, y), color="#888", lw=0.5, ls=(0, (2, 2)))
                for k, (x, y) in enumerate(marks, 1):
                    if left <= x <= left + w and top <= y <= top + h:
                        ax.plot((x - 4, x + 4), (y, y), color="black", lw=0.6)
                        ax.plot((x, x), (y - 4, y + 4), color="black", lw=0.6)
                        ax.add_patch(plt.Circle((x, y), 2.5, fill=False, ec="black", lw=0.6))
                        ax.text(x + 3.5, y - 3.5, f"X{k}", fontsize=8)
                fig.text(wx / sheet[0], 1 - (MARGIN + 3) / sheet[1],
                         f"{title}: sheet {number} of {total} (row {r + 1}, column {c + 1}), 1:1. Overlap the "
                         f"neighbouring sheets so that the crosses X.. lie exactly on top of each other, tape, then "
                         f"trace or cut through.", fontsize=6.5, va="center")
                check_line(fig, sheet, sheet[1] - MARGIN - 4)
                pdf.savefig(fig)
                plt.close(fig)
    png = out / f"{piece['name']}_template_A4_tiles.png"
    x0, y0, x1, y1 = piece["trim"]
    fig = plt.figure(figsize=((cols[-1] + w - cols[0] + 20) / 25.4 / 2, (rows[-1] + h - rows[0] + 20) / 25.4 / 2))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(cols[0] - 10, cols[-1] + w + 10)
    ax.set_ylim(rows[-1] + h + 10, rows[0] - 10)
    ax.axis("off")
    draw_template(ax, piece, lw=0.6, names=False)
    for r, top in enumerate(rows):
        for c, left in enumerate(cols):
            ax.add_patch(plt.Rectangle((left, top), w, h, fill=False, ec="#2060c0", lw=0.8))
            ax.text(left + 6, top + 8, str(r * len(cols) + c + 1), color="#2060c0", fontsize=10, weight="bold")
    fig.savefig(png, dpi=72)
    plt.close(fig)
    return pdf_path, png, total


def draw_template(ax: plt.Axes, piece: dict, lw: float = 0.8, names: bool = True) -> None:
    ax.add_patch(plt.Polygon(piece["cut"], fill=False, ec=CUT, lw=lw * 1.3))
    for (xa, ya), (xb, yb) in piece["creases"]:
        ax.plot((xa, xb), (ya, yb), color=CREASE, lw=lw, ls=(0, (5, 3)))
    for line in piece["perfs"]:
        ax.plot(*zip(*line), color=CUT, lw=lw, ls=(0, (1, 2)))
    if not names:
        return
    for panel in piece["panels"]:
        x, y, w, h = panel["rect"]
        name = panel["side"] if panel["side"] != "plain" else "wall"
        ax.text(x + w / 2, y + h / 2, name.upper(), ha="center", va="center", fontsize=14, color="#aaa",
                rotation=90 if h > 1.5 * w else 0)


def crop(d: ImageDraw.ImageDraw, box: tuple, bleed: float) -> None:
    """Crop marks at the four corners of the trim box (x0, y0, x1, y1) in mm, outside the bleed."""
    x0, y0, x1, y1 = box
    near, far = bleed + CROP_GAP, bleed + CROP_GAP + CROP_LEN
    for x, sx in ((x0, -1), (x1, 1)):
        for y, sy in ((y0, -1), (y1, 1)):
            d.line((px(x + sx * near), px(y), px(x + sx * far), px(y)), fill="black", width=max(1, px(0.15)))
            d.line((px(x), px(y + sy * near), px(x), px(y + sy * far)), fill="black", width=max(1, px(0.15)))


def pil_check_line(d: ImageDraw.ImageDraw, y: float) -> None:
    x = MARGIN + 2
    width = max(1, px(0.25))
    d.line((px(x), px(y), px(x + CHECK), px(y)), fill="black", width=width)
    for k in range(11):
        d.line((px(x + 10 * k), px(y), px(x + 10 * k), px(y - (3 if k % 5 == 0 else 1.5))), fill="black", width=width)
    d.text((px(x + CHECK + 3), px(y)), "this line must measure exactly 100 mm (print at 100 %, no 'fit to page')",
           font=font(2.4), fill=INK, anchor="lm")


def sheet_image(landscape: bool, title: str) -> Image.Image:
    w, h = (A4[1], A4[0]) if landscape else A4
    img = Image.new("RGB", (px(w), px(h)), "white")
    d = ImageDraw.Draw(img)
    d.text((px(MARGIN), px(MARGIN + 3)), title, font=font(2.6), fill=INK, anchor="lm")
    pil_check_line(d, h - MARGIN - 4)
    return img


def pack(sizes: dict, area: tuple) -> tuple[list, list]:
    """Shelf packing of rectangles {name: (w, h)} in mm onto sheets of `area` (w, h), each turned a quarter when only
    that fits or it lies flatter that way. Returns ([[(name, x, y, turned)] per sheet], [names that fit no sheet])."""
    aw, ah = area

    def ways(name: str) -> list:
        w, h = sizes[name]
        return [o for o in sorted([(w, h, False), (h, w, True)], key=lambda o: o[1]) if o[0] <= aw and o[1] <= ah]

    too_big = [n for n in sizes if not ways(n)]
    todo = sorted((n for n in sizes if n not in too_big), key=lambda n: -min(sizes[n]))
    sheets = []
    while todo:
        placed, rest = [], []
        x = y = shelf = 0
        for name in todo:
            for pw, ph, turned in ways(name):
                if x + pw <= aw and y + ph <= ah:           # on the current shelf
                    pos = (x, y)
                elif y + shelf + ph <= ah:                  # on a new shelf
                    y, shelf = y + shelf, 0
                    pos = (0, y)
                else:
                    continue
                placed.append((name, *pos, turned))
                x, shelf = pos[0] + pw, max(shelf, ph)
                break
            else:
                rest.append(name)
        sheets.append(placed)
        todo = rest
    return sheets, too_big


def box_panels(sides: dict, sizes: dict, out: Path) -> tuple[Path, list, int]:
    """Every side's art (with its bleed) at 1:1 with crop marks, packed onto landscape A4 sheets inside the margins.
    Each side is labelled with its trimmed size, to measure between the crop marks; a sheet with room left also gets
    the title and the 100 mm check line. sides: {side: image with bleed}, sizes: {side: (w, h) trimmed, mm}.
    Returns (pdf, sides too big for A4, sheet count)."""
    bleed = 3.0
    aw, ah = A4[1] - 2 * MARGIN, A4[0] - 2 * MARGIN
    footprint = {s: (w + 2 * bleed + SPACE, h + 2 * bleed + SPACE) for s, (w, h) in sizes.items()}
    sheets, too_big = pack(footprint, (aw, ah))
    path = out / "box_panels_A4.pdf"
    images = []
    for n, placed in enumerate(sheets, 1):
        used = max(y + (footprint[s][0] if turned else footprint[s][1]) for s, _, y, turned in placed)
        roomy = used <= ah - HEADER - FOOTER
        if roomy:
            img = sheet_image(True, f"Box sides at 1:1, sheet {n} of {len(sheets)}: print single-sided on card at "
                                    "100 %, cut at the crop marks")
        else:
            img = Image.new("RGB", (px(A4[1]), px(A4[0])), "white")
        d = ImageDraw.Draw(img)
        x0, y0 = MARGIN, MARGIN + (HEADER if roomy else 0)
        for side, x, y, turned in placed:
            art = sides[side].rotate(90, expand=True) if turned else sides[side]
            w, h = sizes[side][::-1] if turned else sizes[side]
            art = art.resize((px(w + 2 * bleed), px(h + 2 * bleed)), Image.LANCZOS)
            left, top = x0 + x + SPACE / 2, y0 + y + SPACE / 2
            img.paste(art, (px(left), px(top)))
            crop(d, (left + bleed, top + bleed, left + bleed + w, top + bleed + h), bleed)
            d.text((px(left + bleed + w / 2), px(top + h + 2 * bleed + 1)),
                   f"{side.upper()}{' (turned)' if turned else ''}: {fmt(w)} x {fmt(h)} mm between the crop marks",
                   font=font(2), fill=INK, anchor="mt")
        images.append(img)
    save_pdf(images, path)
    return path, too_big, len(sheets)


def save_pdf(images: list, path: Path) -> None:
    """Images as one PDF at DPI, one page per image."""
    tmp = path.with_name(f".{path.name}.tmp")
    images[0].save(tmp, format="PDF", save_all=True, append_images=images[1:], resolution=DPI, quality=92)
    tmp.replace(path)


def booklet_scale(w: float, h: float, bleed: float) -> float:
    """The largest scale (whole percent, at most 100 %) at which a spread of two w x h pages, its bleed and its crop
    marks fit the drawing area of a landscape A4 sheet."""
    _, _, aw, ah = window(True)
    s = min(1, (aw - SPACE) / (2 * w + 2 * bleed), (ah - SPACE - 4) / (h + 2 * bleed))
    return math.floor(s * 100) / 100


def booklet(pages: list, pairs: list, w: float, h: float, bleed: float, out: Path) -> tuple[list, float]:
    """The imposed booklet two-up on landscape A4 (pairs: (left, right) page numbers per sheet side, from
    instructions.imposition), scaled by booklet_scale; pages: the page PNGs with bleed in booklet order. Writes
    booklet_A4_duplex.pdf, booklet_A4_duplex_back_rotated.pdf and booklet_A4_flip_test.pdf; returns (files, scale)."""
    s = booklet_scale(w, h, bleed)
    sw, sh = A4[1], A4[0]
    pw, ph, b = w * s, h * s, bleed * s
    x0, y0 = (sw - 2 * pw) / 2, MARGIN + HEADER + (window(True)[3] - ph) / 2
    merged = [PdfWriter(), PdfWriter()]
    for k, (left, right) in enumerate(pairs):
        side = "outside" if k % 2 == 0 else "inside"
        img = sheet_image(True, f"Booklet at {round(s * 100)} %: sheet {k // 2 + 1}, {side}, pages {left} | {right}. "
                                f"Print duplex; trimmed page {fmt(pw)} x {fmt(ph)} mm")
        for n, x in ((left, x0 - b), (right, x0 + pw)):
            page = open_own(pages[n - 1]).convert("RGB").resize((px(pw + 2 * b), px(ph + 2 * b)), Image.LANCZOS)
            cut = px(b)
            page = page.crop((0, 0, page.width - cut, page.height)) if n == left else page.crop((cut, 0, page.width, page.height))
            img.paste(page, (px(x), px(y0 - b)))
        d = ImageDraw.Draw(img)
        crop(d, (x0, y0, x0 + 2 * pw, y0 + ph), b)
        for y, sign in ((y0 - b - CROP_GAP, -1), (y0 + ph + b + CROP_GAP, 1)):       # fold, dashed
            for j in range(3):
                d.line((px(x0 + pw), px(y + sign * 1.5 * j), px(x0 + pw), px(y + sign * (1.5 * j + 0.8))), fill="black",
                       width=max(1, px(0.15)))
        for writer, turn in zip(merged, (False, True)):
            part = out / f".sheet{k:03d}.pdf"
            (img.rotate(180) if turn and k % 2 else img).save(part, format="PDF", resolution=DPI, quality=92)
            writer.append(str(part))
            part.unlink()
        del img
    files = [out / "booklet_A4_duplex.pdf", out / "booklet_A4_duplex_back_rotated.pdf"]
    for writer, path in zip(merged, files):
        writer.write(path)
    test = out / "booklet_A4_flip_test.pdf"
    save_pdf(flip_test((x0, y0, x0 + 2 * pw, y0 + ph)), test)
    return [*files, test], s


def flip_test(trim: tuple) -> list:
    """Front and back of one test sheet: the same frame and centre fold on both sides, FRONT and BACK upright."""
    pages = []
    for name, lines in (("FRONT", ("Print this file duplex with the setting you will use for the booklet.",
                                   "Turn the sheet over like a booklet page, around the dashed centre fold.")),
                        ("BACK", ("BACK upright and the frames on top of each other (hold against the light):",
                                  "print booklet_A4_duplex.pdf with the same setting. BACK upside down:",
                                  "print booklet_A4_duplex_back_rotated.pdf instead (same setting)."))):
        img = sheet_image(True, "Duplex flip test")
        d = ImageDraw.Draw(img)
        x0, y0, x1, y1 = trim
        d.rectangle((px(x0), px(y0), px(x1), px(y1)), outline="black", width=px(0.4))
        mid = (x0 + x1) / 2
        for j in range(int((y1 - y0) / 6)):
            d.line((px(mid), px(y0 + 6 * j), px(mid), px(y0 + 6 * j + 3)), fill="black", width=px(0.3))
        for cx in (x0 + (mid - x0) / 2, mid + (x1 - mid) / 2):
            d.text((px(cx), px(y0 + 30)), name, font=font(14), fill="black", anchor="mm")
            d.polygon([(px(cx), px(y0 + 8)), (px(cx - 5), px(y0 + 16)), (px(cx + 5), px(y0 + 16))], fill="black")
            d.text((px(cx), px(y0 + 20)), "top", font=font(3), fill="black", anchor="mm")
        for k, line in enumerate(lines):
            at = (px(mid), px(y0 + 60 + 6 * k))
            d.rectangle(d.textbbox(at, line, font=font(3.2), anchor="mm"), fill="white")
            d.text(at, line, font=font(3.2), fill=INK, anchor="mm")
        pages.append(img)
    return pages
