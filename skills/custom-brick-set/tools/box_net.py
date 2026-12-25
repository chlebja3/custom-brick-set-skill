"""Unfolded gift box for the print shop: 1:1 PDF, page 1 artwork with bleed, page 2 cut and crease lines over it.
Every page carries crop marks and a TrimBox (the cut outline's bounding box) and BleedBox (trim + bleed).

    python box_net.py PROJECT [--sheet SRA3|A3+|12x18|13x19|none] [--geometry] [--dimensioned] [--a4]
    python box_net.py PROJECT --draft       only the studio's 3D box, while the art is still being made

Reads PROJECT/art/{front,back,left,right,top,bottom}.png (each upright as seen from outside, box standing on its
bottom) and writes PROJECT/print/box.pdf and box_preview.png. With --sheet, a net that does not fit the sheet is
also written as two pieces of two panels each: PROJECT/print/box_<sheet>_parts.pdf.
Each box PDF is also split into two copy-shop job files named by medium and copies (see job_names), for example
PROJECT/print/A_box_CARD_350g_2pcs.pdf (art) and B_template_PAPER_80g_1pc.pdf (cut and crease lines).
Tuck and dust flaps are painted in box.flap_colour (see flap_fill; default the header band colour).

--dimensioned writes PROJECT/print/dimensioned/*.png, the net with every distance in mm (see box_dimensioned.py);
--a4 writes the office-printer fallback to PROJECT/print/a4/ (template tiled 1:1 over A4, the sides on A4; a4.py).

--geometry also writes, for every box style, what the studio's 3D viewer folds: PROJECT/studio/box/<style>.json (the
hinge tree of every piece, see geometry) and one texture per piece, <style>_<piece>-<hash>.jpg (the piece's page art,
at most 2048 px, named by its content so the open page always loads a redrawn box). The studio runs only on the
user's machine, so the textures show the real art, logo included; the logo-free _preview art is for what is shared.

--draft writes only that studio data (no PDFs, no print jobs), as soon as project.json -> box has the size: a side
without art yet is a plain light panel with its name and "comes later", and art of the wrong size is scaled to fit
with a warning (the normal run stops on both). The Box tab says which sides are still missing (box.missing).

box.style end_flaps (default) and push_tab are the one-piece net below; lid_base is two trays, a lid and a base, each
on its own page (see box_lid_base.py); with --sheet a tray that does not fit the sheet is an error.

The box opens at its two short ends (left/right when W >= H, else top/bottom). The ring of four sides around the
opening axis is the body of the net; the two end sides are tuck lids hinged on the front, the narrow ring sides
get dust flaps, and the first ring panel gets the glue flap of the side seam."""
import argparse
import hashlib
import io
import json
import os
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw
from pypdf import PdfReader, PdfWriter

import a4
import box_dimensioned
import box_lid_base
import boxkit
import print_pdf
import studio_data
from box_lid_base import ALLOWANCE, CALIPER, fold  # noqa: F401  (part of this module's interface)
from legoset.images import open_own
from legoset.project import box_colours, box_style, load, print_dpi

GLUE, TUCK, DUST, MARGIN = 14, 18, 36, 12
BLEED = boxkit.BLEED
SLIM = 0.5              # the last side of every piece is narrower, so that 0.3-0.4 mm board still closes square
LID, TAB = 0.5, 1.5     # lids and tuck flaps are inset by this much on each side
GRIP = 5                # mm of every sheet dimension the press needs for its grippers
CROP = 6                # crop mark length in mm; marks start CROP_FROM mm outside the trim corner
CROP_FROM = BLEED + 2
CROP_LW = 0.25          # crop mark line width in points
PT_PER_MM = print_pdf.PT_PER_MM
CUT_COLOUR, CREASE_COLOUR, LINE_PT = "#ff00c8", "#00e5ff", 1.2
CREASE_DASH, PERF_DASH = (6, 3.6), (1.2, 2.4)       # points (matplotlib's (5, 3) and (1, 2) at 1.2 pt)
PREVIEW_DPI = 80        # box_preview.png
LEGEND = (("cut", CUT_COLOUR, ()), ("crease", CREASE_COLOUR, CREASE_DASH), ("perforation", CUT_COLOUR, PERF_DASH))
PUSH_TAB = 20           # diameter in mm of the perforated half circle that lets a push-tab lid be pressed open
PERF_MARGIN = 2         # mm the push-tab perforation keeps from the lid's side edges and from its hinge crease
PERF_STEP = 2           # longest straight segment in mm of that half circle
SHEETS = {"SRA3": (320, 450), "A3+": (329, 483), "12x18": (304.8, 457.2), "13x19": (330.2, 482.6)}
SIDES = ("front", "back", "left", "right", "top", "bottom")
STYLES = ("end_flaps", "push_tab", "lid_base")
TEXTURE_PX = 2048       # longest side of a viewer texture
TEXTURE_QUALITY = 88
DRAFT_DPI = 150         # a draft is drawn at most this fine: its textures are at most TEXTURE_PX anyway
DRAFT_FILL, DRAFT_INK = "#eceff1", "#8a959c"     # a side that has no art yet
PREVIEW_PX = 2400       # longest side of a page's art in the studio's Print tab (web size; the PDF keeps print dpi)
PREVIEW_QUALITY = 85
PREVIEW_THUMB_PX = 240  # its thumbnail in the Print tab's file list
TEMPLATE_FADE = 0.8     # share of white mixed into the art under the template's lines
BOARD_G, BOX_COPIES = 350, 2  # default card weight and number of box copies in the job file names
LID_LIFT = 20           # mm of air between the lifted lid and the base in the viewer's open state
OUTWARD = {"front": (0, 0, 1), "back": (0, 0, -1)}      # box frame: x right, y up, z towards the front's viewer


def layout(box: dict) -> dict:
    """Panel rectangles (x, y, w, h in mm on the page), their quarter turns, opening ends and page size."""
    w, h, d = box["w"], box["h"], box["d"]
    if w >= h:      # opens left/right: ring front, top, back, bottom, art turned a quarter
        ring, ends, wide, length = ("front", "top", "back", "bottom"), ("left", "right"), h, w
        turns = {"front": -90, "top": -90, "back": 90, "bottom": -90, "left": -90, "right": -90}
    else:           # opens top/bottom: ring front, right, back, left, art as it is
        ring, ends, wide, length = ("front", "right", "back", "left"), ("top", "bottom"), w, h
        turns = {side: 0 for side in SIDES}
    x0, y0 = MARGIN + GLUE, MARGIN + TUCK + d
    widths = {name: wide if n % 2 == 0 else d for n, name in enumerate(ring)}
    x, cursor = {}, x0
    for name in ring:
        x[name] = cursor
        cursor += widths[name]
    y1 = y0 + length
    panels = {name: {"rect": (x[name], y0, widths[name], length), "turn": turns[name]} for name in ring}
    panels[ends[0]] = {"rect": (x0, y0 - d, wide, d), "turn": turns[ends[0]]}
    panels[ends[1]] = {"rect": (x0, y1, wide, d), "turn": turns[ends[1]]}
    return {"ring": ring, "ends": ends, "x": x, "widths": widths, "x0": x0, "y0": y0, "y1": y1, "wide": wide,
            "depth": d, "panels": panels, "page": (cursor + MARGIN, 2 * y0 + length)}


def lid(lay: dict) -> list:
    """End lid with its tuck flap, hinged on the front (the first end above it, the second mirrored below)."""
    x0, y0 = lay["x0"], lay["y0"]
    a, b, y = x0 + LID, x0 + lay["wide"] - LID, y0 - lay["depth"]
    c, e = x0 + TAB, x0 + lay["wide"] - TAB
    return [(x0, y0), (a, y0 - 1), (a, y), (c, y - 1), (c + 2, y - TUCK + 6), (c + 8, y - TUCK), (e - 8, y - TUCK),
            (e - 2, y - TUCK + 6), (e, y - 1), (b, y), (b, y0 - 1), (x0 + lay["wide"], y0)]


def dust(y0: float, x: float, w: float) -> list:
    return [(x, y0), (x + 1, y0 - 1), (x + 2, y0 - DUST + 8), (x + 8, y0 - DUST), (x + w - 8, y0 - DUST),
            (x + w - 2, y0 - DUST + 8), (x + w - 1, y0 - 1), (x + w, y0)]


def outline(lay: dict, pieces: tuple) -> tuple[list, list]:
    """Cut polygon and crease segments of neighbouring ring sides, with a glue flap left of the first one."""
    y0, y1, front, back = lay["y0"], lay["y1"], lay["ring"][0], lay["ring"][2]
    upper, folds = [], []
    for name in pieces:
        x, w = lay["x"][name], lay["widths"][name] - (SLIM if name == pieces[-1] else 0)
        upper += lid(lay) if name == front else [(x, y0), (x + w, y0)] if name == back else dust(y0, x, w)
        folds.append(((x, y0), (x, y1)))
        if name == front:
            d = lay["depth"]
            folds += [((x + LID, y), (x + w - LID, y)) for y in (y0, y1, y0 - d, y1 + d)]
        elif name != back:
            folds += [((x + 1, y), (x + w - 1, y)) for y in (y0, y1)]
    lower = [(x, y0 + y1 - y) for x, y in upper][::-1]
    x = lay["x"][pieces[0]] - GLUE
    return upper + lower + [(x, y1 - 8), (x, y0 + 8)], folds


def extent(lay: dict, pieces: tuple) -> tuple[float, float]:
    """Left and right edge in mm of the page area a piece needs, margins included."""
    last = pieces[-1]
    return lay["x"][pieces[0]] - GLUE - MARGIN, lay["x"][last] + lay["widths"][last] + MARGIN


def fits(page: tuple, sheet: tuple) -> bool:
    return all(a <= b - GRIP for a, b in zip(sorted(page), sorted(sheet)))


def split(lay: dict, sheet: tuple[float, float]) -> list[tuple]:
    """The whole ring when it fits the sheet, else two pieces of two neighbouring panels, each with its own glue flap."""
    ring = lay["ring"]

    def page_of(pieces: tuple) -> tuple:
        left, right = extent(lay, pieces)
        return right - left, lay["page"][1]

    if fits(page_of(ring), sheet):
        return [ring]
    halves = [ring[:2], ring[2:]]
    pages = [sorted(page_of(h)) for h in halves]
    if not all(fits(p, sheet) for p in pages):
        small, large = (max(p[i] for p in pages) + GRIP for i in (0, 1))
        raise SystemExit(f"Even a piece of two panels is too big for this sheet: it needs a sheet of at least "
                         f"{small:.0f} x {large:.0f} mm (including {GRIP} mm grip).")
    return halves


def push_tab_perfs(lay: dict) -> list[list]:
    """One half circle (a polyline) per end lid: centred on the free edge, bulging into the lid."""
    perfs = []
    for end, hinge in zip(lay["ends"], ("bottom", "top")):
        x, y, w, h = lay["panels"][end]["rect"]
        free, sign = (y, 1) if hinge == "bottom" else (y + h, -1)
        r, cx = PUSH_TAB / 2, x + w / 2
        n = math.ceil(math.pi * r / PERF_STEP)
        perfs.append([(cx - r * math.cos(math.pi * i / n), free + sign * r * math.sin(math.pi * i / n))
                      for i in range(n + 1)])
    return perfs


def piece_of(lay: dict, ring: tuple, name: str, style: str) -> dict:
    """One printed piece as plain data in its own page millimetres (origin top-left): page size, closed cut polygon,
    crease and perforation segments, panels (side, rect, quarter turn of the art), trim box (bbox of the cut) and
    text labels."""
    left, right = extent(lay, ring)
    polygon, folds = outline(lay, ring)
    cut = [(x - left, y) for x, y in polygon]
    has_lids = lay["ring"][0] in ring
    names = [*ring, *(lay["ends"] if has_lids else ())]
    panels = []
    for side in names:
        x, y, w, h = lay["panels"][side]["rect"]
        panels.append({"side": side, "rect": (x - left, y, w, h), "turn": lay["panels"][side]["turn"]})
    xs, ys = zip(*cut)
    perfs = [[(x - left, y) for x, y in line] for line in push_tab_perfs(lay)] if style == "push_tab" and has_lids else []
    glue = (lay["x"][ring[0]] - GLUE / 2 - left, (lay["y0"] + lay["y1"]) / 2)
    return {"name": name, "page": (right - left, lay["page"][1]), "cut": cut,
            "creases": [((xa - left, ya), (xb - left, yb)) for (xa, ya), (xb, yb) in folds], "perfs": perfs,
            "panels": panels, "trim": (min(xs), min(ys), max(xs), max(ys)), "labels": [(glue, "glue", 90)],
            "folds": hinge_tree(lay, ring, left)}


def hinge_tree(lay: dict, ring: tuple, left: float) -> list[dict]:
    """The piece's panels as a hinge tree (see box_lid_base.fold), parents first: the first ring side is the root,
    each next ring side hangs on the one before, the glue flap on the first; with the front come the end lids (on the
    front), their tuck flaps (on the lid's free edge) and the dust flaps (on the narrow ring sides)."""
    y0, y1, d, wide = lay["y0"], lay["y1"], lay["depth"], lay["wide"]
    length = y1 - y0
    x = {name: lay["x"][name] - left for name in ring}
    tree = [fold(ring[0], "face", (x[ring[0]], y0, lay["widths"][ring[0]], length))]
    for parent, name in zip(ring, ring[1:]):
        rect = (x[name], y0, lay["widths"][name], length)
        tree.append(fold(name, "face", rect, parent, ((x[name], y0), (x[name], y1)), (x[name] + 1, y0 + 1)))
    first = x[ring[0]]
    tree.append(fold("glue", "glue", (first - GLUE, y0, GLUE, length), ring[0], ((first, y0), (first, y1)),
                     (first - 1, y0 + 1)))
    front, back = lay["ring"][0], lay["ring"][2]
    if front not in ring:
        return tree
    x0 = x[front]
    for end, edge, free, out in ((lay["ends"][0], y0, y0 - d, -1), (lay["ends"][1], y1, y1 + d, 1)):
        tree.append(fold(end, "lid", (x0, min(edge, free), wide, d), front, ((x0, edge), (x0 + wide, edge)),
                         (x0 + 1, edge + out)))
        tuck = (x0 + LID, free if out > 0 else free - TUCK, wide - 2 * LID, TUCK)
        tree.append(fold(f"tuck_{end}", "tuck", tuck, end, ((x0 + LID, free), (x0 + wide - LID, free)),
                         (x0 + wide / 2, free + out)))
    for name in ring:
        if name in (front, back):
            continue
        w = lay["widths"][name] - (SLIM if name == ring[-1] else 0)
        for end, edge, out in ((lay["ends"][0], y0, -1), (lay["ends"][1], y1, 1)):
            rect = (x[name], edge if out > 0 else edge - DUST, w, DUST)
            tree.append(fold(f"dust_{name}_{end}", "dust", rect, name, ((x[name] + 1, edge), (x[name] + w - 1, edge)),
                             (x[name] + w / 2, edge + out)))
    return tree


def nets(project: dict, sheet: tuple | None) -> list[dict]:
    """The pieces to print: the whole net, or two pieces when it does not fit the sheet (see split)."""
    style = box_style(project)
    if style == "lid_base":
        return lid_base_pieces(project, sheet)
    lay = layout(project["box"])
    if style == "push_tab":
        need_w, need_d = PUSH_TAB + 2 * PERF_MARGIN, PUSH_TAB / 2 + PERF_MARGIN
        if lay["wide"] < need_w or lay["depth"] < need_d:
            raise SystemExit(f"push_tab needs end lids at least {need_w:g} mm wide and {need_d:g} mm deep (the {PUSH_TAB} mm "
                             f"half circle plus {PERF_MARGIN} mm margin); this box has lids {lay['wide']:g} x "
                             f"{lay['depth']:g} mm. Make the box larger (depth d, shorter side) or use end_flaps.")
    rings = split(lay, sheet) if sheet else [lay["ring"]]
    if len(rings) == 1:
        return [piece_of(lay, rings[0], "net", style)]
    return [piece_of(lay, ring, f"part{n}", style) for n, ring in enumerate(rings, 1)]


def lid_base_pieces(project: dict, sheet: tuple | None) -> list[dict]:
    """Lid and base, each on its own page; with a sheet, a tray that does not fit it stops the build."""
    pieces = box_lid_base.pieces(project["box"], box_lid_base.plain_fill(project), MARGIN)
    for piece in pieces:
        if sheet and not fits(piece["page"], sheet):
            small, large = (v + GRIP for v in sorted(piece["page"]))
            raise SystemExit(f"The {piece['name']} of the lid-and-base box is too big for this sheet: it needs a sheet "
                             f"of at least {small:.0f} x {large:.0f} mm (including {GRIP} mm grip).")
    return pieces


def crop_marks(trim: tuple) -> list[tuple]:
    """Two marks per trim corner, on the lines of the trim edges, outside the bleed and pointing away from the trim."""
    x0, y0, x1, y1 = trim
    near, far = CROP_FROM, CROP_FROM + CROP
    marks = []
    for x, sx in ((x0, -1), (x1, 1)):
        for y, sy in ((y0, -1), (y1, 1)):
            marks += [((x + sx * near, y), (x + sx * far, y)), ((x, y + sy * near), (x, y + sy * far))]
    return marks


def load_art(project_dir: Path, project: dict) -> dict:
    """Art of every side, bleed included: art/<side>.png (the print art, logo included)."""
    boxkit.set_dpi(print_dpi(project))
    sides = {}
    for side in SIDES:
        path = Path(project_dir) / "art" / f"{side}.png"
        if not path.is_file():
            raise SystemExit(f"Missing {path}: paint every side with boxkit.save_side first.")
        img = open_own(path).convert("RGB")
        expected = side_pixels(project, side)
        if img.size != expected:
            raise SystemExit(f"{path.name} is {img.size[0]}x{img.size[1]} px, expected {expected[0]}x{expected[1]} "
                             f"for a {' x '.join(map(str, boxkit.side_size(project, side)))} mm side with bleed at "
                             f"{boxkit.DPI} dpi.")
        sides[side] = img
    return sides


def side_pixels(project: dict, side: str) -> tuple[int, int]:
    """Pixel size of a side's art with bleed at the dpi boxkit is set to."""
    w, h = boxkit.side_size(project, side)
    return boxkit.mm(w + 2 * BLEED), boxkit.mm(h + 2 * BLEED)


def blank_side(project: dict, side: str) -> Image.Image:
    """A side that has no art yet, for a draft: a plain light panel with the side's name and "comes later"."""
    w, h = boxkit.side_size(project, side)
    img = Image.new("RGB", side_pixels(project, side), DRAFT_FILL)
    draw = ImageDraw.Draw(img)
    pad = min(w, h) * 0.15
    x0, x1, mid = BLEED + pad, BLEED + w - pad, BLEED + h / 2
    size = min(h * 0.12, w * 0.15)
    boxkit.fit_text(draw, (x0, mid - size, x1, mid), side.capitalize(), 700, DRAFT_INK, align="center")
    boxkit.fit_text(draw, (x0, mid + size * 0.2, x1, mid + size * 0.8), "comes later", 400, DRAFT_INK, align="center")
    return img


def draft_art(project_dir: Path, project: dict, dpi: int) -> tuple[dict, list[str]]:
    """Art of every side for a draft at `dpi`, and the sides that have none yet (drawn by blank_side). Art of the wrong
    size is scaled to fit, with a warning."""
    sides, missing = {}, []
    for side in SIDES:
        path = Path(project_dir) / "art" / f"{side}.png"
        boxkit.set_dpi(dpi)
        if not path.is_file():
            missing.append(side)
            sides[side] = blank_side(project, side)
            continue
        img = open_own(path).convert("RGB")
        boxkit.set_dpi(print_dpi(project))
        expected = side_pixels(project, side)
        if img.size != expected:
            print(f"Warning: {path.name} is {img.size[0]}x{img.size[1]} px, expected {expected[0]}x{expected[1]} at "
                  f"{boxkit.DPI} dpi; scaled to fit for the draft (the print files need the right size).")
        boxkit.set_dpi(dpi)
        sides[side] = img.resize(side_pixels(project, side), Image.Resampling.LANCZOS)
    return sides, missing


def flap_fill(project: dict) -> str | None:
    """Colour of the tuck and dust flaps (project.json `box.flap_colour`): a colour such as "#2e8b57", "band" (the
    header band colour, theme.band) or "edge" (None here: each flap gets the dominant colour of the panel edge it
    meets). Default: "band" when theme.band is set, else "edge". Never an average: averaging a detailed edge gives a
    muddy olive that looks like a printing mistake."""
    box_colours(project)
    value = project["box"].get("flap_colour")
    band = project.get("theme", {}).get("band")
    value = value or ("band" if band else "edge")
    if value == "edge":
        return None
    if value == "band":
        if not band:
            raise SystemExit('project.json box.flap_colour is "band", but theme.band is not set: set theme.band or '
                             'give a colour such as "#2e8b57".')
        return band
    return value


def dominant(pixels: np.ndarray) -> tuple:
    """The most common colour of an image strip (16 levels per channel), as the mean of the pixels in that bin."""
    flat = pixels.reshape(-1, 3).astype(int)
    keys = (flat // 16) @ np.array([256, 16, 1])
    return tuple(int(v) for v in flat[keys == np.bincount(keys).argmax()].mean(0))


def artwork(lay: dict, sides: dict, dpi: int, pieces: tuple = None, flap: str | None = None) -> Image.Image:
    """Image of the page area a piece needs (default: the whole ring): exact trim size per panel, bleed from the
    panel's own art, flaps in the colour `flap` (see flap_fill), or when None in the dominant colour of the edge they
    meet. Only the piece's own panels are painted."""
    boxkit.set_dpi(dpi)
    px = boxkit.mm
    pieces = pieces or lay["ring"]
    left, right = extent(lay, pieces)
    y0, y1, bleed, ox = lay["y0"], lay["y1"], px(BLEED), px(left)
    ring, ends = lay["ring"], lay["ends"]
    mine = [*pieces, *(ends if ring[0] in pieces else ())]
    img = Image.new("RGB", (px(right) - ox, px(lay["page"][1])), "white")
    cut = {}
    for name in mine:       # exact millimetres, bleed included
        x, y, w, h = lay["panels"][name]["rect"]
        full = sides[name].rotate(lay["panels"][name]["turn"], expand=True)
        box = (px(x) - ox, px(y), px(x + w) - ox, px(y + h))
        trim = full.crop((bleed, bleed, full.width - bleed, full.height - bleed)).resize((box[2] - box[0], box[3] - box[1]), Image.LANCZOS)
        cut[name] = (trim, box, full)
    for name in (*ends, ring[1], ring[3], ring[0], ring[2]):       # bleed first, then the sides themselves
        if name not in cut:
            continue
        trim, box, full = cut[name]
        big = full.resize((box[2] - box[0] + 2 * bleed, box[3] - box[1] + 2 * bleed), Image.LANCZOS)
        skip = bleed if name == ring[0] else 0      # the lids continue above and below the front
        img.paste(big.crop((0, skip, big.width, big.height - skip)), (box[0] - bleed, box[1] - bleed + skip))
    d = ImageDraw.Draw(img)
    for name in (*ends, ring[1], ring[3]):          # flaps in the colour of the edge they meet
        if name not in cut:
            continue
        trim, box, _ = cut[name]
        strip = min(px(1), trim.height)       # only the edge rows: never a full-size array of the panel
        edges = {"up": (0, strip), "down": (trim.height - strip, trim.height)}
        for way, (top_row, end_row) in edges.items():
            rows = np.asarray(trim.crop((0, top_row, trim.width, end_row)))
            if name in ends and (way == "up") != (name == ends[0]):
                continue
            colour = ImageColor.getrgb(flap) if flap else dominant(rows)
            reach = TUCK + BLEED if name in ends else DUST + BLEED
            top, bottom = (box[1] - px(reach), box[1]) if way == "up" else (box[3], box[3] + px(reach))
            extra = bleed if name in ends else 0
            beyond = bleed if name == pieces[-1] else 0
            d.rectangle((box[0] - extra, top, box[2] + extra + beyond - 1, bottom), fill=colour)
    for trim, box, _ in cut.values():
        img.paste(trim, box[:2])
    x0 = lay["x"][pieces[0]]
    glue = [(x0 - GLUE - 2, y0 - 1), (x0 - BLEED, y0 - 1), (x0 - BLEED, y1 + 1), (x0 - GLUE - 2, y1 + 1)]
    d.polygon([(px(x) - ox, px(y)) for x, y in glue], fill="white")      # glue needs bare paper
    return img


def _legend(page: print_pdf.Page, w: float, h: float) -> None:
    """Below the net: each line kind as a short sample with its name (cut solid, crease dashed, perforation dotted)."""
    y, size, sample, gap = h - MARGIN / 2, 6, 8, 2
    widths = [print_pdf.text_width(name, size) / PT_PER_MM + gap + sample for name, _, _ in LEGEND]
    x = w / 2 - (sum(widths) + 2 * gap * (len(LEGEND) - 1)) / 2
    for (name, colour, dash), width in zip(LEGEND, widths):
        words = print_pdf.text_width(name, size) / PT_PER_MM
        page.text((x + words / 2, y), name, size)
        page.stroke([(x + words + gap, y), (x + words + gap + sample, y)], colour, LINE_PT, dash)
        x += width + 2 * gap


def _draw_lines(page: print_pdf.Page, piece: dict, legend: bool) -> None:
    page.stroke(piece["cut"], CUT_COLOUR, LINE_PT, closed=True)
    for a, b in piece["creases"]:
        page.stroke([a, b], CREASE_COLOUR, LINE_PT, CREASE_DASH)
    for line in piece["perfs"]:
        page.stroke(line, CUT_COLOUR, LINE_PT, PERF_DASH)
    for xy, text, rotation in piece["labels"]:
        page.text(xy, text, 8, rotation)
    if legend:
        _legend(page, *piece["page"])


def write_preview(path: Path, piece: dict, art: Image.Image) -> None:
    """A small PNG of a piece's line page (box_preview.png): the art at PREVIEW_DPI with the cut and crease lines."""
    w, h = piece["page"]
    size = (max(1, round(w / 25.4 * PREVIEW_DPI)), max(1, round(h / 25.4 * PREVIEW_DPI)))
    img = art.resize(size, Image.Resampling.LANCZOS, reducing_gap=3.0).convert("RGB")
    draw = ImageDraw.Draw(img)
    k = PREVIEW_DPI / 25.4
    width = max(1, round(LINE_PT / 72 * PREVIEW_DPI))

    def dashed(points: list, colour: str, dash: tuple) -> None:
        on, off = (v / PT_PER_MM for v in dash)
        for (xa, ya), (xb, yb) in zip(points, points[1:]):
            length = math.hypot(xb - xa, yb - ya)
            t = 0.0
            while t < length:
                end = min(length, t + on)
                draw.line([((xa + (xb - xa) * s / length) * k, (ya + (yb - ya) * s / length) * k) for s in (t, end)],
                          fill=colour, width=width)
                t = end + off

    draw.line([(x * k, y * k) for x, y in [*piece["cut"], piece["cut"][0]]], fill=CUT_COLOUR, width=width)
    for a, b in piece["creases"]:
        dashed([a, b], CREASE_COLOUR, CREASE_DASH)
    for line in piece["perfs"]:
        dashed(line, CUT_COLOUR, PERF_DASH)
    for (xa, ya), (xb, yb) in crop_marks(piece["trim"]):
        draw.line([(xa * k, ya * k), (xb * k, yb * k)], fill="black", width=1)
    img.save(path)


def write_pdf(path: Path, pieces: list[dict], arts: list, preview: Path | None = None, lines_only: bool = False) -> None:
    """Pages: the artwork of every piece, then the same pieces (the same embedded image, not a second copy) with cut,
    crease and perforation lines. lines_only: only the line pages (for a template: pass faded art, see template_art).
    Every page gets crop marks, TrimBox = the piece's trim and BleedBox = trim + BLEED; MediaBox is the page. Written
    with print_pdf, a band of image rows at a time, so a 600 dpi net needs little more memory than its art.
    preview: also a small PNG of the first line page (write_preview)."""
    tmp = path.with_name(path.name + ".tmp")
    pdf = print_pdf.PdfFile(tmp)
    images = [pdf.image(art if art.mode == "RGB" else art.convert("RGB")) for art in arts]
    for lines in (True,) if lines_only else (False, True):
        for piece, image in zip(pieces, images, strict=True):
            page = print_pdf.Page(piece["page"])
            page.draw_image(image)
            if lines:
                _draw_lines(page, piece, legend=True)
            for a, b in crop_marks(piece["trim"]):
                page.stroke([a, b], "#000000", CROP_LW)
            x0, y0, x1, y1 = piece["trim"]
            page_boxes = {"TrimBox": (x0, y0, x1, y1),
                          "BleedBox": (x0 - BLEED, y0 - BLEED, x1 + BLEED, y1 + BLEED)}
            pdf.add_page(page, page_boxes)
    pdf.close()
    tmp.replace(path)
    if preview:
        write_preview(preview, pieces[0], arts[0])


def job_names(project: dict, tag: str = "") -> tuple[str, str]:
    """File names of the two copy-shop jobs in one box PDF, saying the medium and the number of copies, so that
    nothing is mixed up at the counter: the art on card (project.json print.board_g, default 350 g; print.box_copies,
    default 2: one to keep and one spare) and the cut-and-crease template on plain 80 g paper, one copy."""
    settings = project.get("print", {})
    board, copies = settings.get("board_g", BOARD_G), settings.get("box_copies", BOX_COPIES)
    if not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in (board, copies)):
        raise SystemExit(f"project.json print.board_g and print.box_copies must be whole numbers, got {board!r} and "
                         f"{copies!r}.")
    return (f"A_box{tag}_CARD_{board}g_{copies}{'pc' if copies == 1 else 'pcs'}.pdf",
            f"B_template{tag}_PAPER_80g_1pc.pdf")


def template_art(art: Image.Image) -> Image.Image:
    """A small, faded copy of a piece's page art: the template prints cheaply on plain paper and the lines stay clear."""
    small = box_dimensioned.small_art(art).convert("RGB")
    return Image.blend(small, Image.new("RGB", small.size, "white"), TEMPLATE_FADE)


def write_jobs(source: Path, pieces: list[dict], faded: list, project: dict, tag: str = "") -> list[Path]:
    """The two copy-shop jobs of a box PDF as separately named files next to it (see job_names): its art pages, and a
    template of cut, crease and perforation lines over faded art (template_art), both with the same page boxes.
    Older job files of the same kind (other weight or count) are removed."""
    out = source.parent
    for old in [*out.glob(f"A_box{tag}_CARD_*.pdf"), *out.glob(f"B_template{tag}_PAPER_*.pdf")]:
        old.unlink()
    art_name, template_name = job_names(project, tag)
    writer = PdfWriter()
    for page in PdfReader(source).pages[:len(pieces)]:
        writer.add_page(page)
    tmp = out / f".{art_name}.tmp"
    writer.write(tmp)
    tmp.replace(out / art_name)
    write_pdf(out / template_name, pieces, faded, lines_only=True)
    return [out / art_name, out / template_name]


def ring_of(lay: dict, piece: dict) -> tuple:
    """The ring sides a piece holds, in ring order (what artwork paints)."""
    return tuple(p["side"] for p in piece["panels"] if p["side"] in lay["ring"])


def artwork_of(project: dict, piece: dict, sides: dict, dpi: int) -> Image.Image:
    """Page image of one piece of any box style."""
    if box_style(project) == "lid_base":
        return box_lid_base.artwork(piece, sides, dpi)
    lay = layout(project["box"])
    return artwork(lay, sides, dpi, ring_of(lay, piece), flap_fill(project))


def placement(piece: dict, box: dict) -> list[list]:
    """4x4 matrix (row-major) from the piece's net frame to the box frame. Net frame: page mm, x right, y down, z = x
    cross y (into the page, the unprinted side). Box frame: as box_preview.faces_of, origin in the box centre, x right,
    y up, z towards the front's viewer, standing box. The root panel (front or back) lands on its box face, printed side
    outwards and its art upright."""
    root = piece["folds"][0]
    turn = next(p["turn"] for p in piece["panels"] if p["side"] == root["id"])
    t = math.radians(turn)
    up, right = np.array([-math.sin(t), -math.cos(t), 0]), np.array([math.cos(t), -math.sin(t), 0])    # art, on the page
    outward = np.array(OUTWARD[root["id"]], float)
    box_up = np.array([0, 1.0, 0])
    page = np.column_stack([right, up, [0, 0, 1]])
    world = np.column_stack([np.cross(box_up, outward), box_up, -outward])
    r = world @ np.linalg.inv(page)
    x, y, w, h = root["rect"]
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = r, outward * box["d"] / 2 - r @ np.array([x + w / 2, y + h / 2, 0])
    return m.tolist()


def clean(value):
    """Plain JSON numbers rounded to 0.1 µm (no -0.0, ints stay ints) inside nested tuples and lists."""
    if isinstance(value, (tuple, list)):
        return [clean(v) for v in value]
    if isinstance(value, float):
        return round(value, 4) + 0.0
    return value


def geometry(project: dict, style: str) -> dict:
    """What the studio viewer folds, as JSON data. Every piece (texture = its page art; write_geometry adds the
    content hash to the name, see texture_name) has its panels as a hinge
    tree in page mm (see box_lid_base.fold: the root is the main face, every other panel turns about its hinge, ordered
    so +closed_angle folds it inwards) and `placement`, the 4x4 matrix that puts the folded piece into the box frame;
    `cut` is the piece's cut outline and `perfs` its perforation polylines (push_tab), both in page mm.
    Folding every panel by closed_angle gives the closed box. Open: end styles swing the lids and tucks back to 0;
    lid_base lifts the lid piece by assembled.lid_offset (box frame)."""
    project = {**project, "box": {**project["box"], "style": style}}
    box = project["box"]
    pieces = []
    for piece in nets(project, None):
        panels = [{k: clean(p[k]) for k in ("id", "rect", "parent", "hinge", "closed_angle", "kind")} for p in piece["folds"]]
        pieces.append({"name": piece["name"], "texture": f"{style}_{piece['name']}.jpg", "page": clean(piece["page"]),
                       "placement": clean(placement(piece, box)), "panels": panels, "cut": clean(piece["cut"]),
                       "perfs": clean(piece["perfs"])})
    lift = clean([0.0, 0.0, float(box["d"] + LID_LIFT)]) if style == "lid_base" else None
    return {"style": style, "pieces": pieces, "assembled": {"lid_offset": lift}}


def texture_name(style: str, piece: str, data: bytes) -> str:
    """A texture's file name carries a hash of its bytes: a redrawn box gets new names, so the open studio page can
    never show a texture it loaded before (and never half of an old set)."""
    return f"{style}_{piece}-{hashlib.sha1(data).hexdigest()[:12]}.jpg"


def write_geometry(project_dir: Path, project: dict, draft: bool = False) -> tuple[list[str], list[str]]:
    """studio/box/<style>.json and the piece textures (see texture_name) for every style the box can be built in;
    textures no longer named by any of them are removed. The studio runs only on the user's own machine, so it shows
    the real art, logo included (art/<side>.png). Returns the styles and the sides without art (always none unless
    `draft`: see draft_art)."""
    out = Path(project_dir) / "studio" / "box"
    out.mkdir(parents=True, exist_ok=True)
    if draft:
        dpi = min(print_dpi(project), DRAFT_DPI)
        sides, missing = draft_art(project_dir, project, dpi)
    else:
        sides, missing, dpi = load_art(project_dir, project), [], print_dpi(project)
    written, used = [], set()
    for style in STYLES:
        styled = {**project, "box": {**project["box"], "style": style}}
        try:
            pieces = nets(styled, None)
        except SystemExit as reason:        # a style this box cannot be built in has nothing to show
            print(f"studio/box: no {style}: {reason}")
            (out / f"{style}.json").unlink(missing_ok=True)
            continue
        geo = geometry(project, style)
        for piece, entry in zip(pieces, geo["pieces"]):
            art = artwork_of(styled, piece, sides, dpi)
            art.thumbnail((TEXTURE_PX, TEXTURE_PX), Image.Resampling.LANCZOS)
            jpeg = io.BytesIO()
            art.save(jpeg, format="JPEG", quality=TEXTURE_QUALITY)
            entry["texture"] = texture_name(style, piece["name"], jpeg.getvalue())
            used.add(entry["texture"])
            if not (out / entry["texture"]).is_file():
                tmp = out / f".{entry['texture']}.tmp"
                tmp.write_bytes(jpeg.getvalue())
                os.replace(tmp, out / entry["texture"])
        tmp = out / f"{style}.json.tmp"
        tmp.write_text(json.dumps(geo, indent=1) + "\n", encoding="utf-8")
        tmp.replace(out / f"{style}.json")
        written.append(style)
    for old in out.glob("*.jpg"):
        if old.name not in used:
            old.unlink()
    print(f"studio/box: geometry and textures for {', '.join(written)}"
          + (f"; no art yet for {', '.join(missing)}" if missing else ""))
    return written, missing


def publish_geometry(project_dir: Path, project: dict, draft: bool) -> None:
    """Write the studio's 3D box and list it in the Box tab (box.missing: the sides a draft drew blank)."""
    styles, missing = write_geometry(project_dir, project, draft)
    studio_data.try_publish(lambda: studio_data.publish(project_dir, "box", {
        "styles": {style: f"studio/box/{style}.json" for style in styles}, "chosen": box_style(project),
        "size": [project["box"][k] for k in ("w", "h", "d")], "missing": missing, "draft": draft}))


def _save_jpeg(img: Image.Image, path: Path) -> None:
    """Write atomically, so the studio never shows half a picture."""
    tmp = path.with_name(f".{path.name}.tmp")
    img.save(tmp, format="JPEG", quality=PREVIEW_QUALITY, optimize=True)
    os.replace(tmp, path)


def web_arts(project_dir: Path, path: Path, pieces: list[dict], arts: list) -> list[tuple[str, str]]:
    """Web-size JPEG copies of the art pages of one box PDF for the studio's Print tab, in PROJECT/studio/print/ as
    <pdf stem>-<piece>-<hash>.jpg (long side PREVIEW_PX) and ...-thumb.jpg (PREVIEW_THUMB_PX); the hash covers the
    copy's pixels and the size constants, so an unchanged page is not written again. Returns (art, thumb) per piece,
    relative to the project. Old copies of the same PDF are removed, nothing else."""
    root = Path(project_dir).resolve()
    out = Path(project_dir) / "studio" / "print"
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for piece, art in zip(pieces, arts, strict=True):
        scale = min(1, PREVIEW_PX / max(art.size))
        small = art.resize((max(1, round(art.width * scale)), max(1, round(art.height * scale))), Image.LANCZOS,
                           reducing_gap=3.0).convert("RGB")         # resize first: no full-size copy
        sizes = f"{PREVIEW_PX} {PREVIEW_THUMB_PX} {PREVIEW_QUALITY}"
        key = hashlib.sha1(small.tobytes() + sizes.encode()).hexdigest()[:10]
        screen, thumb = out / f"{path.stem}-{piece['name']}-{key}.jpg", out / f"{path.stem}-{piece['name']}-{key}-thumb.jpg"
        if not (screen.is_file() and thumb.is_file()):
            _save_jpeg(small, screen)
            small.thumbnail((PREVIEW_THUMB_PX, PREVIEW_THUMB_PX), Image.LANCZOS)
            _save_jpeg(small, thumb)
        made.append((screen, thumb))
    used = {p for pair in made for p in pair}
    for old in out.glob(f"{path.stem}-*.jpg"):
        if old not in used:
            old.unlink()
    return [tuple(p.resolve().relative_to(root).as_posix() for p in pair) for pair in made]


def print_entry(project_dir: Path, path: Path, pieces: list[dict], arts: list, dpi: int, previews: list[Path]) -> dict:
    """The studio manifest entry of a box PDF (art pages, then line pages), from the same pieces and art images that
    write_pdf put into it. `pieces` lists every piece with its own page and trim (x0, y0, x1, y1) and cut size in mm,
    and what the Print tab draws over the piece's web-size art: the cut outline, creases and perforations in page mm;
    page_mm and trim_mm at the top repeat the first piece. crop_mm: where write_pdf's crop marks start and end, in mm
    from the trim corner along the trim edge lines, and None: they need no gap to the page edge (see instructions.mark)."""
    listed = [{"name": p["name"], "page_mm": list(p["page"]), "trim_mm": list(p["trim"]),
               "cut_mm": [p["trim"][2] - p["trim"][0], p["trim"][3] - p["trim"][1]], "art": art, "thumb": thumb,
               "cut": clean(p["cut"]), "creases": clean(p["creases"]), "perfs": clean(p["perfs"])}
              for p, (art, thumb) in zip(pieces, web_arts(project_dir, path, pieces, arts), strict=True)]
    return {"file": path.relative_to(project_dir).as_posix(), "kind": "box", "pages": 2 * len(pieces),
            "page_mm": listed[0]["page_mm"], "trim_mm": listed[0]["trim_mm"], "pieces": listed, "bleed_mm": BLEED,
            "crop_mm": [CROP_FROM, CROP_FROM + CROP, None], "dpi": dpi, "bytes": path.stat().st_size,
            "mtime": studio_data.file_time(path),
            "previews": [p.relative_to(project_dir).as_posix() for p in previews]}


def write_a4(out: Path, project: dict, pieces: list[dict], sides: dict) -> None:
    """The office-printer fallback (see a4.py): every piece's template tiled 1:1 over A4, and the sides on A4."""
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*_template_A4_*"):
        old.unlink()
    for piece in pieces:
        pdf, _, n = a4.template_tiles(piece, out, f"Box template, {piece['name']}")
        print(f"a4/{pdf.name}: the {piece['name']} template at 1:1 on {n} A4 sheets")
    sizes = {side: boxkit.side_size(project, side) for side in SIDES}
    pdf, too_big, n = a4.box_panels(sides, sizes, out)
    print(f"a4/{pdf.name}: the box sides at 1:1 on {n} A4 sheets"
          + (f"; too big for A4, print from box.pdf at a copy shop: {', '.join(too_big)}" if too_big else ""))


def main(argv: list = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--sheet", default="none", choices=[*SHEETS, "none"], help="print sheet; split the net if it does not fit")
    ap.add_argument("--geometry", action="store_true", help="also write the 3D viewer's data to PROJECT/studio/box/")
    ap.add_argument("--dimensioned", action="store_true",
                    help="also write PNGs of the net with every distance in mm, for cutting without a template")
    ap.add_argument("--a4", action="store_true", help="also write the office-printer fallback on A4 to PROJECT/print/a4/")
    ap.add_argument("--draft", action="store_true",
                    help="only the studio's 3D box, sides without art drawn blank (no print files)")
    args = ap.parse_args(argv)
    project = load(args.project)
    dpi = print_dpi(project)
    flap_fill(project)          # the box colours, checked first for every style and --draft (see box_colours)
    if args.draft:
        if args.sheet != "none" or args.dimensioned or args.a4:
            raise SystemExit("--draft writes only the studio's 3D box; leave out --sheet, --dimensioned and --a4.")
        publish_geometry(args.project, project, draft=True)
        return 0
    sides = load_art(args.project, project)
    out = args.project / "print"
    out.mkdir(exist_ok=True)
    for old in [*out.glob("box_*_parts.pdf"), *out.glob("A_box-parts-*_CARD_*.pdf"),
                *out.glob("B_template-parts-*_PAPER_*.pdf")]:
        old.unlink()            # a split net from an earlier --sheet must not be sent by mistake
    whole = nets(project, None)
    entries = []        # the studio's print.files entries, made while each PDF's art is still in memory
    arts = [artwork_of(project, p, sides, dpi) for p in whole]
    write_pdf(out / "box.pdf", whole, arts, out / "box_preview.png")
    studio_data.try_publish(lambda: entries.append(
        print_entry(args.project, out / "box.pdf", whole, arts, dpi, [out / "box_preview.png"])))
    small = [box_dimensioned.small_art(a) for a in arts] if args.dimensioned else None
    faded = [template_art(a) for a in arts]
    del arts
    for job in write_jobs(out / "box.pdf", whole, faded, project):
        print(f"{job.name}: the {'art (on card)' if job.name.startswith('A_') else 'template (on plain paper)'}")
    if small:
        files = box_dimensioned.write(whole, small, out / "dimensioned")
        print(f"dimensioned/: {len(files)} PNGs with every distance in mm ({', '.join(f.name for f in files)})")
    if args.a4:
        write_a4(out / "a4", project, whole, sides)
    for piece in whole:
        x0, y0, x1, y1 = piece["trim"]
        print(f"box.pdf, {piece['name']}: page {piece['page'][0]:g} x {piece['page'][1]:g} mm at {dpi} dpi, "
              f"cut {np.array((x1 - x0, y1 - y0)).round(1)}")
    if args.sheet != "none":
        pieces = nets(project, SHEETS[args.sheet])
        if box_style(project) == "lid_base":
            print(f"Lid and base each fit {args.sheet}.")
        elif len(pieces) > 1:
            path = out / f"box_{args.sheet}_parts.pdf"
            arts = [artwork_of(project, p, sides, dpi) for p in pieces]
            write_pdf(path, pieces, arts)
            studio_data.try_publish(lambda: entries.append(print_entry(args.project, path, pieces, arts, dpi, [])))
            faded = [template_art(a) for a in arts]
            del arts
            write_jobs(path, pieces, faded, project, f"-parts-{args.sheet}")
            print(f"{path.name}: the net does not fit {args.sheet}, split into {len(pieces)} pieces")
        else:
            print(f"The whole net fits {args.sheet}.")
    del sides           # the full-resolution art: free it before write_geometry loads its own copy
    if entries:
        studio_data.try_publish(lambda: studio_data.publish_items(args.project, "print", "files", entries))
    if args.geometry:
        publish_geometry(args.project, project, draft=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
